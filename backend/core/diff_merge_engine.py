import difflib
import io
import json
import shutil
import sqlite3
import tempfile
import unicodedata
import uuid
import zipfile
from pathlib import Path

from backend.config import EXPORTS_DIR, GENDER_SLOTS, THUVIEN_PATH, assert_safe_write_path
from backend.core.bg3vh_codec import read_bg3vh_bytes, write_bg3vh
from backend.core.loca_codec import (
    read_larian_xml_bytes,
    read_loca_bytes,
    write_larian_xml_bytes,
    write_loca_bytes,
)
from backend.core.lslib_bridge import create_package
from backend.core.lspk_reader import LspkReader, build_mod_meta_lsx, write_lspk_v18
from backend.core.qa_validator import validate_translation
from backend.db.queries import make_batch_id, utc_now


def parse_incoming_translation_file(
    filename: str,
    data: bytes,
    ref_uids: list[str] | set[str],
    edition_hint: str = "vi100",
) -> tuple[str, dict[str, str]]:
    """Parse .xml, .loca, .pak, .bg3vh, .json, or .zip into {handle: text}."""
    lower = filename.lower()
    if lower.endswith(".xml"):
        parsed = read_larian_xml_bytes(data)
        return "xml", {k: v[1] for k, v in parsed.items()}
    if lower.endswith(".loca"):
        parsed = read_loca_bytes(data)
        return "loca", {k: v[1] for k, v in parsed.items()}
    if lower.endswith(".bg3vh"):
        res = read_bg3vh_bytes(data, ref_uids)
        return "bg3vh", res["d50_base"] if edition_hint == "vi50" else res["d100_base"]
    if lower.endswith(".pak"):
        out: dict[str, str] = {}
        with tempfile.NamedTemporaryFile(suffix=".pak", delete=False) as tf:
            tf.write(data)
            tmp_pak = Path(tf.name)
        try:
            with LspkReader(tmp_pak) as r:
                locas = [k for k in r.entries if k.lower().endswith(".loca") and "/gender/" not in k.lower() and "_to_" not in k.lower()]
                if not locas:
                    locas = [k for k in r.entries if k.lower().endswith(".loca")]
                for lk in sorted(locas):
                    for uid, (_ver, txt) in read_loca_bytes(r.read_bytes(lk)).items():
                        out[uid] = txt
                if not out:
                    for xk in sorted(k for k in r.entries if k.lower().endswith(".xml")):
                        for uid, (_ver, txt) in read_larian_xml_bytes(r.read_bytes(xk)).items():
                            out[uid] = txt
        finally:
            tmp_pak.unlink(missing_ok=True)
        return "pak", out
    if lower.endswith(".json"):
        obj = json.loads(data.decode("utf-8-sig"))
        out = {}
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, str):
                    out[k] = unicodedata.normalize("NFC", v)
                elif isinstance(v, dict):
                    txt = v.get(edition_hint) or v.get("target_vi100") or v.get("text") or v.get("vi")
                    if isinstance(txt, str):
                        out[k] = unicodedata.normalize("NFC", txt)
        elif isinstance(obj, list):
            for row in obj:
                if not isinstance(row, dict):
                    continue
                h = str(row.get("handle") or row.get("contentuid") or row.get("uid") or "").strip()
                txt = row.get(edition_hint) or row.get("text") or row.get("target_vi100") or row.get("vi")
                if h and isinstance(txt, str):
                    out[h] = unicodedata.normalize("NFC", txt)
        return "json", out
    if lower.endswith(".zip"):
        out = {}
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            for nm in zf.namelist():
                if nm.lower().endswith(("translations.json", ".xml", ".loca")):
                    _fmt, sub = parse_incoming_translation_file(nm, zf.read(nm), ref_uids, edition_hint)
                    out.update(sub)
        return "zip", out
    raise ValueError(f"Định dạng file không được hỗ trợ: {filename}")


def compute_word_diff(old_text: str, new_text: str) -> list[dict]:
    """Produce inline word-level diff ops: equal | delete | insert."""
    a = old_text.split(" ") if old_text else []
    b = new_text.split(" ") if new_text else []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    ops: list[dict] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            ops.append({"op": "equal", "text": " ".join(a[i1:i2])})
        elif tag == "delete":
            ops.append({"op": "delete", "text": " ".join(a[i1:i2])})
        elif tag == "insert":
            ops.append({"op": "insert", "text": " ".join(b[j1:j2])})
        elif tag == "replace":
            ops.append({"op": "delete", "text": " ".join(a[i1:i2])})
            ops.append({"op": "insert", "text": " ".join(b[j1:j2])})
    return ops


def create_import_diff_batch(
    conn: sqlite3.Connection,
    filename: str,
    data: bytes,
    edition: str = "vi100",
) -> dict:
    col = "target_vi50" if edition == "vi50" else "target_vi100"
    ed = "vi50" if edition == "vi50" else "vi100"
    existing_rows = conn.execute(f"SELECT handle, version, string_type, source_en, {col} AS cur_vi FROM strings").fetchall()
    existing = {r["handle"]: r for r in existing_rows}

    file_fmt, incoming = parse_incoming_translation_file(filename, data, list(existing.keys()), ed)
    batch_id = make_batch_id("import")
    now = utc_now()

    new_cnt = 0
    mod_cnt = 0
    same_cnt = 0
    warn_cnt = 0
    diff_rows = []

    for handle, raw_new in incoming.items():
        cur_row = existing.get(handle)
        if not cur_row:
            continue
        new_vi = unicodedata.normalize("NFC", raw_new or "")
        old_vi = cur_row["cur_vi"] or ""
        if new_vi == old_vi:
            same_cnt += 1
            continue
        diff_status = "new" if not old_vi.strip() else "modified"
        if diff_status == "new":
            new_cnt += 1
        else:
            mod_cnt += 1
        qa = validate_translation(cur_row["source_en"], new_vi, handle, cur_row["string_type"], cur_row["version"])
        tag_ok = 1 if qa["ok"] else 0
        if not tag_ok:
            warn_cnt += 1
        diff_rows.append((batch_id, handle, old_vi, new_vi, diff_status, tag_ok, json.dumps(qa["errors"], ensure_ascii=False), 0))

    conn.execute(
        """
        INSERT INTO import_batches(batch_id, filename, file_format, edition, total_rows, new_count, modified_count, identical_count, warning_count, created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?)
        """,
        (batch_id, filename, file_fmt, ed, len(incoming), new_cnt, mod_cnt, same_cnt, warn_cnt, now),
    )
    if diff_rows:
        conn.executemany(
            """
            INSERT INTO import_diff_items(batch_id, handle, old_vi, new_vi, diff_status, tag_ok, tag_issues_json, merged)
            VALUES(?,?,?,?,?,?,?,?)
            """,
            diff_rows,
        )
    conn.commit()
    return {
        "batch_id": batch_id,
        "filename": filename,
        "file_format": file_fmt,
        "edition": ed,
        "total_rows": len(incoming),
        "new_count": new_cnt,
        "modified_count": mod_cnt,
        "identical_count": same_cnt,
        "warning_count": warn_cnt,
        "diff_total": len(diff_rows),
        "created_at": now,
    }


def merge_import_items(
    conn: sqlite3.Connection,
    batch_id: str,
    handles: list[str] | None = None,
    mode: str = "selected",
    skip_unsafe: bool = True,
    author: str = "Gộp cộng đồng",
    custom_texts: dict[str, str] | None = None,
) -> dict:
    batch = conn.execute("SELECT * FROM import_batches WHERE batch_id = ?", (batch_id,)).fetchone()
    if not batch:
        raise KeyError(f"Không tìm thấy lô import {batch_id}")
    ed = batch["edition"]
    col = "target_vi50" if ed == "vi50" else "target_vi100"
    merge_bid = make_batch_id("merge")
    now = utc_now()
    custom_texts = custom_texts or {}

    where = ["batch_id = ?", "merged = 0"]
    params: list = [batch_id]
    if skip_unsafe:
        where.append("tag_ok = 1")
    if mode == "new_only":
        where.append("diff_status = 'new'")
    elif mode == "modified_only":
        where.append("diff_status = 'modified'")
    elif mode == "selected" and handles is not None:
        if not handles:
            return {"merged": 0, "batch_id": merge_bid}
        where.append(f"handle IN ({','.join('?' * len(handles))})")
        params.extend(handles)

    items = conn.execute(f"SELECT handle, old_vi, new_vi FROM import_diff_items WHERE {' AND '.join(where)}", params).fetchall()
    merged = 0
    for it in items:
        h = it["handle"]
        final_vi = unicodedata.normalize("NFC", custom_texts[h]) if h in custom_texts else it["new_vi"]
        conn.execute(
            "INSERT INTO string_history(handle, edition, old_text, new_text, author, action_type, batch_id, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (h, ed, it["old_vi"], final_vi, author, "import_merge", merge_bid, now),
        )
        conn.execute(
            f"UPDATE strings SET {col} = ?, status = CASE WHEN status='untranslated' AND ? != '' THEN 'translated' ELSE status END, updated_by = ?, updated_at = ? WHERE handle = ?",
            (final_vi, final_vi, author, now, h),
        )
        conn.execute("UPDATE import_diff_items SET merged = 1 WHERE batch_id = ? AND handle = ?", (batch_id, h))
        merged += 1

    conn.commit()
    return {"merged": merged, "undo_batch_id": merge_bid, "edition": ed}


def _copy_export_to_output_dir(meta: dict, output_dir: str) -> dict:
    out_str = (output_dir or "").strip()
    if not out_str:
        return meta
    src_path = Path(meta.get("path") or (EXPORTS_DIR / meta["filename"]))
    dest_dir = Path(out_str)
    dest_file = dest_dir / src_path.name
    assert_safe_write_path(dest_file)
    dest_dir.mkdir(parents=True, exist_ok=True)
    if src_path.resolve() != dest_file.resolve():
        shutil.copy2(src_path, dest_file)
    meta["saved_to_dir"] = str(dest_dir)
    meta["saved_path"] = str(dest_file)
    return meta


def export_project(
    conn: sqlite3.Connection,
    mode: str,
    edition: str = "vi100",
    mod_name: str = "BG3VietHoaCommunity",
    mod_author: str = "BG3 Viet Hoa Community",
    fallback_to_en: bool = True,
    output_dir: str = "",
) -> dict:
    """Export translations in non-destructive format into data/exports/ (and optionally copy to output_dir)."""
    if (output_dir or "").strip():
        # Pre-check guardrail before doing heavy packing
        assert_safe_write_path(Path(output_dir.strip()) / "_export_check.tmp")
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = make_batch_id("exp").replace("exp_", "")
    rows = conn.execute(
        "SELECT handle, version, source_en, target_vi100, target_vi50, gender_variants_json, status, translator_note FROM strings ORDER BY handle"
    ).fetchall()

    if mode == "bg3vh":
        d100_base: dict[str, str] = {}
        d50_base: dict[str, str] = {}
        d100_gender: dict[str, dict[int, str]] = {}
        d50_gender: dict[str, dict[int, str]] = {}
        for r in rows:
            h = r["handle"]
            en = r["source_en"]
            v100 = r["target_vi100"] if r["target_vi100"] else (en if fallback_to_en else "")
            v50 = r["target_vi50"] if r["target_vi50"] else v100
            d100_base[h] = v100
            d50_base[h] = v50
            gv = json.loads(r["gender_variants_json"] or "{}")
            if isinstance(gv.get("vi100"), dict):
                g1 = {int(k): v for k, v in gv["vi100"].items() if v}
                if g1:
                    d100_gender[h] = g1
            if isinstance(gv.get("vi50"), dict):
                g5 = {int(k): v for k, v in gv["vi50"].items() if v}
                if g5:
                    d50_gender[h] = g5
        out_path = EXPORTS_DIR / "bg3_viethoa.bg3vh"
        meta = write_bg3vh(out_path, d100_base, d50_base, d100_gender, d50_gender)
        meta["filename"] = out_path.name
        meta["mode"] = "bg3vh"
        return _copy_export_to_output_dir(meta, output_dir)

    ed_col = "target_vi50" if edition == "vi50" else "target_vi100"
    ed_key = "vi50" if edition == "vi50" else "vi100"
    entries: dict[str, tuple[int, str]] = {}
    gender_entries: list[dict[str, tuple[int, str]]] = [{} for _ in range(8)]
    for r in rows:
        h = r["handle"]
        ver = max(1, int(r["version"]))
        txt = r[ed_col]
        if not txt:
            if fallback_to_en:
                txt = r["target_vi100"] or r["source_en"]
            else:
                continue
        entries[h] = (ver, txt)
        gv = json.loads(r["gender_variants_json"] or "{}")
        if isinstance(gv.get(ed_key), dict):
            for k, v in gv[ed_key].items():
                si = int(k)
                if 0 <= si < 8 and v:
                    gender_entries[si][h] = (ver, v)

    if mode == "xml":
        out_path = EXPORTS_DIR / f"BG3_VietHoa_{ed_key}_{ts}.xml"
        raw = write_larian_xml_bytes(entries)
        out_path.write_bytes(raw)
        return _copy_export_to_output_dir(
            {"mode": "xml", "filename": out_path.name, "path": str(out_path), "file_size": len(raw), "entry_count": len(entries)},
            output_dir,
        )

    if mode == "loca":
        out_path = EXPORTS_DIR / f"english_{ed_key}_{ts}.loca"
        raw = write_loca_bytes(entries)
        out_path.write_bytes(raw)
        return _copy_export_to_output_dir(
            {"mode": "loca", "filename": out_path.name, "path": str(out_path), "file_size": len(raw), "entry_count": len(entries)},
            output_dir,
        )

    if mode == "pak":
        safe_folder = "".join(c for c in mod_name if c.isalnum() or c in "_-") or "BG3VietHoaCommunity"
        mod_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"bg3.viethoa.community.{safe_folder}"))
        meta_xml = build_mod_meta_lsx(safe_folder, f"{mod_name} ({ed_key})", mod_uuid, author=mod_author).encode("utf-8")
        out_pak = EXPORTS_DIR / f"{safe_folder}_{ed_key}_{ts}.pak"

        pak_files: dict[str, bytes] = {
            f"Mods/{safe_folder}/meta.lsx": meta_xml,
            "Localization/English/english.loca": write_loca_bytes(entries),
        }
        for slot_idx, _lbl, _vi_rel, en_rel in GENDER_SLOTS:
            if gender_entries[slot_idx]:
                pak_files[f"Localization/English/{en_rel.replace(chr(92), '/')}"] = write_loca_bytes(gender_entries[slot_idx])

        # Prefer Divine.exe create-package for 100% LSLib canonical header, fallback to pure-Python LSPK v18
        used_tool = "divine"
        try:
            with tempfile.TemporaryDirectory() as td:
                td_path = Path(td)
                for rel, blob in pak_files.items():
                    fp = td_path / rel
                    fp.parent.mkdir(parents=True, exist_ok=True)
                    fp.write_bytes(blob)
                create_package(td_path, out_pak, compression="lz4")
        except Exception:
            used_tool = "python_lspk18"
            write_lspk_v18(pak_files, out_pak, compress=True)

        return _copy_export_to_output_dir({
            "mode": "pak",
            "builder": used_tool,
            "filename": out_pak.name,
            "path": str(out_pak),
            "file_size": out_pak.stat().st_size,
            "entry_count": len(entries),
            "gender_files": sum(1 for g in gender_entries if g),
            "mod_uuid": mod_uuid,
        }, output_dir)

    if mode == "project_zip":
        out_zip = EXPORTS_DIR / f"BG3_VietHoa_Project_{ts}.bg3proj.zip"
        delta = {}
        for r in rows:
            if r["target_vi100"] or r["target_vi50"] or r["translator_note"]:
                delta[r["handle"]] = {
                    "vi100": r["target_vi100"],
                    "vi50": r["target_vi50"],
                    "status": r["status"],
                    "note": r["translator_note"],
                }
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("translations.json", json.dumps(delta, ensure_ascii=False))
            if THUVIEN_PATH.is_file():
                zf.write(THUVIEN_PATH, arcname="thuvien.json")
        return _copy_export_to_output_dir(
            {"mode": "project_zip", "filename": out_zip.name, "path": str(out_zip), "file_size": out_zip.stat().st_size, "entry_count": len(delta)},
            output_dir,
        )

    raise ValueError(f"Unsupported export mode: {mode}")

"""Two-way sync & folder inspection between BG3 Việt Hóa Studio and any Việt hóa release folder."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

from backend.config import (
    BUNDLED_VIETHOA_DIR,
    PROTECTED_LOADSCREEN_DDS,
    THUVIEN_PATH,
    assert_safe_write_path,
    is_protected_readonly_path,
    resolve_viethoa_paths,
)
from backend.core.bg3vh_codec import inspect_bg3vh_bytes, read_bg3vh, write_bg3vh
from backend.core.glossary_engine import export_thuvien_json, import_glossary_json_file
from backend.db.queries import set_meta, utc_now
from backend.db.schema import CREATE_FTS_TRIGGERS_SQL, DROP_FTS_TRIGGERS_SQL, rebuild_fts


def _same_dir(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))
    except Exception:
        return os.path.normcase(str(a)) == os.path.normcase(str(b))


def _resolve_push_targets(target_folder: str | Path, copy_runtime_shell: bool) -> tuple[Path, Path, Path, str]:
    """Determine (canonical_root, bg3vh_out, glossary_out, layout_kind) for saving from Studio."""
    raw = Path(str(target_folder).strip())
    if (raw / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa").is_dir() or (raw / "Thư mục Việt Hóa").is_dir():
        return (
            raw,
            raw / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh",
            raw / "Hướng dẫn" / "BG3_Glossary_ThuVienChuan.json",
            "release_root",
        )
    if (raw / "bin" / "BG3VietHoa").is_dir() or raw.name.lower() == "thư mục việt hóa":
        return (
            raw,
            raw / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh",
            (raw.parent / "Hướng dẫn" / "BG3_Glossary_ThuVienChuan.json")
            if (raw.parent / "Hướng dẫn").is_dir()
            else (raw / "thuvien.json"),
            "mod_root",
        )
    if raw.name.lower() == "bg3viethoa" or (raw / "bg3_viethoa.bg3vh").is_file():
        return (
            raw,
            raw / "bg3_viethoa.bg3vh",
            raw / "thuvien.json",
            "bg3vh_dir",
        )
    if copy_runtime_shell:
        return (
            raw,
            raw / "Thư mục Việt Hóa" / "bin" / "BG3VietHoa" / "bg3_viethoa.bg3vh",
            raw / "Hướng dẫn" / "BG3_Glossary_ThuVienChuan.json",
            "release_root",
        )
    return (
        raw,
        raw / "bg3_viethoa.bg3vh",
        raw / "thuvien.json",
        "bare_dir",
    )


def inspect_viethoa_dir(folder: str) -> dict[str, Any]:
    raw_str = (folder or "").strip()
    if not raw_str:
        return {
            "path": "",
            "resolved_root": "",
            "exists": False,
            "is_bundled": False,
            "writable": False,
            "readonly_reason": "Chưa chọn thư mục bản Việt hóa.",
            "has_bg3vh": False,
            "bg3vh_path": "",
            "bg3vh_size": 0,
            "has_glossary": False,
            "glossary_path": "",
            "has_version_dll": False,
            "has_voice": False,
        }
    info = resolve_viethoa_paths(raw_str)
    root: Path = info["root_dir"]
    bg3vh: Path = info["bg3vh_path"]
    check_target = bg3vh if info["has_bg3vh"] else (Path(raw_str) / "bg3_viethoa.bg3vh")
    blocked, reason = is_protected_readonly_path(check_target)
    return {
        "path": raw_str,
        "resolved_root": str(root),
        "exists": info["exists"],
        "is_bundled": BUNDLED_VIETHOA_DIR.is_dir() and _same_dir(root, BUNDLED_VIETHOA_DIR),
        "writable": not blocked,
        "readonly_reason": reason,
        "has_bg3vh": info["has_bg3vh"],
        "bg3vh_path": str(bg3vh) if info["has_bg3vh"] else "",
        "bg3vh_size": bg3vh.stat().st_size if info["has_bg3vh"] else 0,
        "has_glossary": info["has_glossary"],
        "glossary_path": str(info["glossary_json_path"]) if info["has_glossary"] else "",
        "has_version_dll": info["has_version_dll"],
        "has_voice": info["has_voice"],
    }


def pull_viethoa_to_studio(
    conn: sqlite3.Connection,
    folder: str,
    overwrite_existing: bool = True,
    sync_glossary: bool = True,
) -> dict[str, Any]:
    """Load bg3_viethoa.bg3vh (+ optional glossary JSON) from a Việt hóa folder into studio.sqlite."""
    raw_str = (folder or "").strip()
    if not raw_str:
        raise ValueError("Vui lòng chọn hoặc nhập đường dẫn thư mục bản Việt hóa.")
    info = resolve_viethoa_paths(raw_str)
    if not info["exists"]:
        raise FileNotFoundError(f"Không tìm thấy thư mục: {raw_str}")
    if not info["has_bg3vh"]:
        raise FileNotFoundError(
            f"Không tìm thấy tệp bg3_viethoa.bg3vh trong: {raw_str} "
            "(cần thư mục gốc có Thư mục Việt Hóa\\bin\\BG3VietHoa\\bg3_viethoa.bg3vh hoặc chứa trực tiếp tệp .bg3vh)."
        )

    bg3vh_path: Path = info["bg3vh_path"]
    raw_bytes = bg3vh_path.read_bytes()
    hdr = inspect_bg3vh_bytes(raw_bytes)
    if not hdr.get("crc_valid"):
        raise ValueError(f"Tệp {bg3vh_path} bị lỗi CRC32 (có thể hỏng hoặc chưa chép xong).")

    cur_rows = conn.execute(
        "SELECT handle, target_vi100, target_vi50, gender_variants_json, status FROM strings"
    ).fetchall()
    cur_map = {r["handle"]: r for r in cur_rows}
    vh = read_bg3vh(bg3vh_path, list(cur_map.keys()))

    d100 = vh["d100_base"]
    d50 = vh["d50_base"]
    g100 = vh["d100_gender"]
    g50 = vh["d50_gender"]

    now = utc_now()
    updates: list[tuple[str, str, str, str, str, str, str]] = []
    upd_100 = 0
    upd_50 = 0
    upd_gender = 0

    for h, cur in cur_map.items():
        old_100 = cur["target_vi100"] or ""
        old_50 = cur["target_vi50"] or ""
        old_gv_json = cur["gender_variants_json"] or "{}"

        inc_100 = unicodedata.normalize("NFC", d100.get(h, "")) if h in d100 else ""
        inc_50 = unicodedata.normalize("NFC", d50.get(h, "")) if h in d50 else ""

        new_100 = old_100
        if inc_100 and (not old_100.strip() or (overwrite_existing and inc_100 != old_100)):
            new_100 = inc_100
            upd_100 += 1

        new_50 = old_50
        if inc_50 and (not old_50.strip() or (overwrite_existing and inc_50 != old_50)):
            new_50 = inc_50
            upd_50 += 1

        new_gv_json = old_gv_json
        if h in g100 or h in g50:
            try:
                cur_gv = json.loads(old_gv_json) if old_gv_json else {}
                if not isinstance(cur_gv, dict):
                    cur_gv = {}
            except Exception:
                cur_gv = {}
            gv_changed = False
            for ed_key, inc_g in (("vi100", g100.get(h)), ("vi50", g50.get(h))):
                if not inc_g:
                    continue
                slots = dict(cur_gv.get(ed_key) or {})
                for k, v in inc_g.items():
                    sk = str(k)
                    nv = unicodedata.normalize("NFC", v)
                    if nv and (not slots.get(sk) or (overwrite_existing and slots.get(sk) != nv)):
                        slots[sk] = nv
                        gv_changed = True
                if slots:
                    cur_gv[ed_key] = slots
            if gv_changed:
                new_gv_json = json.dumps(cur_gv, ensure_ascii=False)
                upd_gender += 1

        if new_100 != old_100 or new_50 != old_50 or new_gv_json != old_gv_json:
            new_status = cur["status"]
            if new_status == "untranslated" and (new_100.strip() or new_50.strip()):
                new_status = "translated"
            updates.append((new_100, new_50, new_gv_json, new_status, "Đồng bộ Việt hóa", now, h))

    if updates:
        if len(updates) >= 200:
            conn.executescript(DROP_FTS_TRIGGERS_SQL)
        conn.executemany(
            """
            UPDATE strings
            SET target_vi100 = ?, target_vi50 = ?, gender_variants_json = ?,
                status = ?, updated_by = ?, updated_at = ?
            WHERE handle = ?
            """,
            updates,
        )
        conn.execute(
            """
            UPDATE dialogs
            SET translated_count = (
                SELECT COUNT(*) FROM strings s
                WHERE s.primary_dialog_uuid = dialogs.dialog_uuid AND s.target_vi100 != ''
            )
            WHERE EXISTS (SELECT 1 FROM strings s WHERE s.primary_dialog_uuid = dialogs.dialog_uuid)
            """
        )
        if len(updates) >= 200:
            rebuild_fts(conn)
            conn.executescript(CREATE_FTS_TRIGGERS_SQL)

    glossary_count = 0
    if sync_glossary and info["has_glossary"]:
        glossary_count = import_glossary_json_file(conn, info["glossary_json_path"], write_thuvien=True)

    resolved_root = str(info["root_dir"])
    set_meta(conn, "release_dir", resolved_root)
    set_meta(conn, "viethoa_synced_at", now)
    conn.commit()

    return {
        "direction": "pull",
        "release_dir": resolved_root,
        "bg3vh_path": str(bg3vh_path),
        "crc32": f"0x{hdr['crc32_stored']:08X}",
        "entry_count": hdr["entry_count"],
        "updated_vi100": upd_100,
        "updated_vi50": upd_50,
        "updated_gender": upd_gender,
        "updated_total": len(updates),
        "glossary_count": glossary_count,
        "synced_at": now,
    }


def _copy_lightweight_runtime_shell(dest_root: Path) -> int:
    """Copy bundled lightweight Việt hóa runtime (without vfs_voice) into a new destination folder."""
    if not BUNDLED_VIETHOA_DIR.is_dir():
        return 0
    if _same_dir(dest_root, BUNDLED_VIETHOA_DIR):
        return 0
    copied = 0
    for top_name in ("Thư mục Việt Hóa", "Hướng dẫn"):
        src_sub = BUNDLED_VIETHOA_DIR / top_name
        if not src_sub.is_dir():
            continue
        for cur_root, dirs, files in os.walk(src_sub):
            rp = Path(cur_root)
            dirs[:] = [d for d in dirs if d.lower() != "vfs_voice"]
            rel = rp.relative_to(BUNDLED_VIETHOA_DIR)
            dst_dir = dest_root / rel
            dst_dir.mkdir(parents=True, exist_ok=True)
            for fn in files:
                low = fn.lower()
                if Path(fn).suffix.lower() in (".wem", ".bnk"):
                    continue
                if low == "bg3_viethoa.bg3vh":
                    # Will be freshly packed from Studio SQLite immediately after
                    continue
                sf = rp / fn
                df = dst_dir / fn
                # Never overwrite existing protected LoadingScreen DDS or user's existing runtime files
                if df.exists() and (low in PROTECTED_LOADSCREEN_DDS or low == "config.ini"):
                    continue
                if not df.exists():
                    shutil.copy2(sf, df)
                    copied += 1
    return copied


def push_studio_to_viethoa(
    conn: sqlite3.Connection,
    target_folder: str,
    sync_glossary: bool = True,
    copy_runtime_shell: bool = True,
    set_as_active: bool = False,
) -> dict[str, Any]:
    """Pack current Studio SQLite translations into bg3_viethoa.bg3vh (+ optional glossary & lightweight runtime shell)."""
    raw_str = (target_folder or "").strip()
    if not raw_str:
        raise ValueError("Vui lòng chọn hoặc nhập thư mục đích để lưu bản Việt hóa.")

    root, bg3vh_out, glossary_out, layout = _resolve_push_targets(raw_str, copy_runtime_shell=copy_runtime_shell)
    assert_safe_write_path(bg3vh_out)
    if sync_glossary:
        assert_safe_write_path(glossary_out)

    copied_shell = 0
    if copy_runtime_shell and layout == "release_root":
        dll_check = root / "Thư mục Việt Hóa" / "bin" / "version.dll"
        if not dll_check.is_file():
            copied_shell = _copy_lightweight_runtime_shell(root)

    rows = conn.execute(
        "SELECT handle, source_en, target_vi100, target_vi50, gender_variants_json FROM strings ORDER BY handle"
    ).fetchall()
    d100_base: dict[str, str] = {}
    d50_base: dict[str, str] = {}
    d100_gender: dict[str, dict[int, str]] = {}
    d50_gender: dict[str, dict[int, str]] = {}
    for r in rows:
        h = r["handle"]
        en = r["source_en"]
        v100 = r["target_vi100"] if r["target_vi100"] else en
        v50 = r["target_vi50"] if r["target_vi50"] else v100
        d100_base[h] = v100
        d50_base[h] = v50
        gv_raw = r["gender_variants_json"]
        if gv_raw and gv_raw != "{}":
            gv = json.loads(gv_raw)
            if isinstance(gv.get("vi100"), dict):
                g1 = {int(k): v for k, v in gv["vi100"].items() if v}
                if g1:
                    d100_gender[h] = g1
            if isinstance(gv.get("vi50"), dict):
                g5 = {int(k): v for k, v in gv["vi50"].items() if v}
                if g5:
                    d50_gender[h] = g5

    bg3vh_out.parent.mkdir(parents=True, exist_ok=True)
    meta = write_bg3vh(bg3vh_out, d100_base, d50_base, d100_gender, d50_gender)

    saved_glossary = ""
    if sync_glossary:
        glossary_out.parent.mkdir(parents=True, exist_ok=True)
        export_thuvien_json(conn, glossary_out)
        export_thuvien_json(conn, THUVIEN_PATH)
        saved_glossary = str(glossary_out)

    now = utc_now()
    if set_as_active:
        set_meta(conn, "release_dir", str(root))
        set_meta(conn, "viethoa_synced_at", now)
        conn.commit()
    elif _same_dir(root, BUNDLED_VIETHOA_DIR):
        set_meta(conn, "viethoa_synced_at", now)
        conn.commit()

    return {
        "direction": "push",
        "layout": layout,
        "target_root": str(root),
        "saved_bg3vh_path": str(bg3vh_out),
        "file_size": meta["file_size"],
        "entry_count": meta["entry_count"],
        "gender_entry_count": meta.get("gender_entry_count", 0),
        "crc32_payload": meta["crc32_payload"],
        "saved_glossary_path": saved_glossary,
        "copied_shell_files": copied_shell,
        "synced_at": now,
    }


def pick_folder_native(title: str = "Chọn thư mục", initial_dir: str = "") -> dict[str, Any]:
    """Open a native Windows folder browser dialog (WinForms FolderBrowserDialog, fallback to tkinter)."""
    init = (initial_dir or "").strip()
    if init and not Path(init).is_dir():
        parent = Path(init).parent
        init = str(parent) if parent.is_dir() else str(BUNDLED_VIETHOA_DIR.parent)
    if not init:
        init = str(BUNDLED_VIETHOA_DIR.parent)

    if os.name == "nt":
        ps_script = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "Add-Type -AssemblyName System.Windows.Forms; "
            "[System.Windows.Forms.Application]::EnableVisualStyles(); "
            "$owner = New-Object System.Windows.Forms.Form; "
            "$owner.TopMost = $true; $owner.StartPosition = 'CenterScreen'; $owner.Width = 1; $owner.Height = 1; "
            "$owner.ShowInTaskbar = $false; $owner.Opacity = 0; $owner.Show(); $owner.Activate(); "
            "$dlg = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$dlg.Description = $env:BG3_PICK_TITLE; "
            "$dlg.UseDescriptionForTitle = $true; "
            "$dlg.ShowNewFolderButton = $true; "
            "if ($env:BG3_PICK_INIT -and (Test-Path -LiteralPath $env:BG3_PICK_INIT)) { $dlg.SelectedPath = $env:BG3_PICK_INIT }; "
            "$res = $dlg.ShowDialog($owner); "
            "$owner.Close(); $owner.Dispose(); "
            "if ($res -eq [System.Windows.Forms.DialogResult]::OK) { [Console]::Out.Write($dlg.SelectedPath) }"
        )
        env = dict(os.environ)
        env["BG3_PICK_TITLE"] = title
        env["BG3_PICK_INIT"] = init
        try:
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-STA", "-Command", ps_script],
                capture_output=True,
                timeout=180,
                check=False,
                env=env,
            )
            if proc.returncode == 0:
                sel = proc.stdout.decode("utf-8", errors="replace").strip()
                if not sel:
                    return {"cancelled": True, "path": "", "error": ""}
                return {"cancelled": False, "path": os.path.normpath(sel), "error": ""}
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            return {"cancelled": True, "path": "", "error": f"Không mở được hộp thoại chọn thư mục Windows: {err or 'lỗi WinForms'}."}
        except subprocess.TimeoutExpired:
            return {"cancelled": True, "path": "", "error": "Hết thời gian chờ chọn thư mục."}
        except Exception as exc:
            return {"cancelled": True, "path": "", "error": f"Không mở được hộp thoại chọn thư mục: {exc}"}

    code = (
        "import json, sys, tkinter as tk\n"
        "from tkinter import filedialog\n"
        "root = tk.Tk()\n"
        "root.withdraw()\n"
        "root.attributes('-topmost', True)\n"
        "title = sys.argv[1]\n"
        "initial = sys.argv[2] or None\n"
        "sel = filedialog.askdirectory(title=title, initialdir=initial, mustexist=False)\n"
        "root.destroy()\n"
        "sys.stdout.buffer.write(json.dumps({'path': sel or ''}, ensure_ascii=False).encode('utf-8'))\n"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", code, title, init],
            capture_output=True,
            timeout=120,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            return {"cancelled": True, "path": "", "error": f"Không mở được hộp thoại chọn thư mục: {err or 'lỗi tkinter'}."}
        payload = json.loads(proc.stdout.decode("utf-8") or "{}")
        sel = str(payload.get("path") or "").strip()
        if not sel:
            return {"cancelled": True, "path": "", "error": ""}
        return {"cancelled": False, "path": os.path.normpath(sel), "error": ""}
    except subprocess.TimeoutExpired:
        return {"cancelled": True, "path": "", "error": "Hết thời gian chờ chọn thư mục."}
    except Exception as exc:
        return {"cancelled": True, "path": "", "error": f"Không mở được hộp thoại chọn thư mục: {exc}"}

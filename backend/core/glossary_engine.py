import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from backend.config import THUVIEN_PATH
from backend.core.qa_validator import validate_translation
from backend.db.queries import make_batch_id, utc_now


class GlossaryMatcher:
    """Fast longest-match-first case-insensitive term highlighter & validator."""

    def __init__(self) -> None:
        self._regex: re.Pattern | None = None
        self._lookup: dict[str, dict] = {}
        self._terms: list[dict] = []

    def reload_from_db(self, conn: sqlite3.Connection) -> int:
        rows = conn.execute("SELECT * FROM glossary_terms ORDER BY LENGTH(term_en) DESC").fetchall()
        terms: list[dict] = []
        lookup: dict[str, dict] = {}
        patterns: list[str] = []
        for r in rows:
            t = dict(r)
            t["aliases_en"] = json.loads(t.pop("aliases_en_json") or "[]")
            t["deprecated_vi"] = json.loads(t.pop("deprecated_vi_json") or "[]")
            terms.append(t)
            candidates = [t["term_en"]] + [a for a in t["aliases_en"] if isinstance(a, str) and a.strip()]
            for c in candidates:
                cs = c.strip()
                if len(cs) < 2:
                    continue
                key = cs.lower()
                if key not in lookup:
                    lookup[key] = t
                    patterns.append(cs)
        patterns.sort(key=len, reverse=True)
        # Keep matcher snappy across 8,300+ terms
        if patterns:
            escaped = "|".join(re.escape(p) for p in patterns)
            self._regex = re.compile(rf"(?<![A-Za-z0-9_])(?:{escaped})(?![A-Za-z0-9_])", re.IGNORECASE)
        else:
            self._regex = None
        self._lookup = lookup
        self._terms = terms
        return len(terms)

    def recognize(self, source_en: str, target_vi: str = "") -> list[dict]:
        if not self._regex or not source_en:
            return []
        matches: list[dict] = []
        seen_spans: list[tuple[int, int]] = []
        vi_lower = (target_vi or "").lower()
        # Strip inline tag internals from matching spans
        tag_ranges = [(m.start(), m.end()) for m in re.finditer(r"<[^>]+>|\[[^\]]+\]", source_en)]
        for m in self._regex.finditer(source_en):
            s, e = m.start(), m.end()
            if any(ts <= s < te or ts < e <= te for ts, te in tag_ranges):
                continue
            if any(not (e <= ps or s >= pe) for ps, pe in seen_spans):
                continue
            term = self._lookup.get(m.group(0).lower())
            if not term:
                continue
            seen_spans.append((s, e))
            dep_hit = None
            if vi_lower and term["deprecated_vi"]:
                for dep in term["deprecated_vi"]:
                    ds = str(dep).strip()
                    if len(ds) >= 3 and ds.lower() in vi_lower:
                        dep_hit = ds
                        break
            matches.append({
                "start": s,
                "end": e,
                "matched_text": m.group(0),
                "term_id": term["id"],
                "term_en": term["term_en"],
                "translation_vi": term["translation_vi"],
                "translation_vi50": term["translation_vi50"],
                "friendly_vi": term["friendly_vi"],
                "hostile_vi": term["hostile_vi"],
                "indifferent_vi": term["indifferent_vi"],
                "category": term["category"],
                "pronoun_rule": term["pronoun_rule"],
                "description": term["description"],
                "priority": term["priority"],
                "deprecated_found_in_vi": dep_hit,
            })
        return matches

    def autocomplete(self, prefix: str, limit: int = 12) -> list[dict]:
        p = prefix.strip().lower()
        if len(p) < 2:
            return []
        out = []
        for t in self._terms:
            if p in t["term_en"].lower() or p in t["translation_vi"].lower():
                out.append({
                    "id": t["id"],
                    "term_en": t["term_en"],
                    "translation_vi": t["translation_vi"],
                    "category": t["category"],
                    "friendly_vi": t["friendly_vi"],
                    "hostile_vi": t["hostile_vi"],
                    "description": t["description"][:180],
                })
                if len(out) >= limit:
                    break
        return out


GLOBAL_MATCHER = GlossaryMatcher()


def _extract_pronoun_hint(desc: str) -> str:
    if not desc:
        return ""
    m = re.search(r"Xưng\s+[^.]+\.?", desc, re.I)
    return m.group(0).strip() if m else ""


def import_glossary_json_file(conn: sqlite3.Connection, json_path: Path | str, write_thuvien: bool = True) -> int:
    """Import BG3_Glossary_ThuVienChuan.json or thuvien.json array into glossary_terms."""
    with open(json_path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, dict) and "terms" in data:
        data = data["terms"]
    if not isinstance(data, list):
        raise ValueError("thuvien.json must be a JSON array of term objects")

    rows_to_insert = []
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            continue
        term_en = str(item.get("termEnZh") or item.get("term_en") or "").strip()
        trans_vi = str(item.get("translationVi") or item.get("translation_vi") or "").strip()
        if not term_en or not trans_vi:
            continue
        tid = str(item.get("id") or f"tv-{idx+1}")
        aliases = item.get("aliasesEn") or item.get("aliases_en") or []
        deps = item.get("deprecatedVi") or item.get("deprecated_vi") or []
        desc = str(item.get("description") or "").strip()
        pronoun = str(item.get("pronounRule") or item.get("pronoun_rule") or _extract_pronoun_hint(desc))
        rows_to_insert.append((
            tid,
            unicodedata.normalize("NFC", term_en),
            json.dumps([str(a) for a in aliases if str(a).strip()], ensure_ascii=False),
            unicodedata.normalize("NFC", trans_vi),
            unicodedata.normalize("NFC", str(item.get("translationVi50") or item.get("translation_vi50") or "")),
            unicodedata.normalize("NFC", str(item.get("friendlyVi") or item.get("friendly_vi") or "")),
            unicodedata.normalize("NFC", str(item.get("hostileVi") or item.get("hostile_vi") or "")),
            unicodedata.normalize("NFC", str(item.get("indifferentVi") or item.get("indifferent_vi") or "")),
            str(item.get("category") or "").strip(),
            pronoun,
            unicodedata.normalize("NFC", desc),
            json.dumps([str(d) for d in deps if str(d).strip()], ensure_ascii=False),
            str(item.get("priority") or "standard"),
            1 if item.get("uiFixed") or item.get("ui_fixed") else 0,
            str(item.get("updatedAt") or item.get("updated_at") or utc_now()),
        ))

    conn.executemany(
        """
        INSERT INTO glossary_terms(
            id, term_en, aliases_en_json, translation_vi, translation_vi50,
            friendly_vi, hostile_vi, indifferent_vi, category, pronoun_rule,
            description, deprecated_vi_json, priority, ui_fixed, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET
            term_en=excluded.term_en,
            aliases_en_json=excluded.aliases_en_json,
            translation_vi=excluded.translation_vi,
            translation_vi50=excluded.translation_vi50,
            friendly_vi=excluded.friendly_vi,
            hostile_vi=excluded.hostile_vi,
            indifferent_vi=excluded.indifferent_vi,
            category=excluded.category,
            pronoun_rule=excluded.pronoun_rule,
            description=excluded.description,
            deprecated_vi_json=excluded.deprecated_vi_json,
            priority=excluded.priority,
            ui_fixed=excluded.ui_fixed,
            updated_at=excluded.updated_at
        """,
        rows_to_insert,
    )
    conn.commit()
    if write_thuvien:
        export_thuvien_json(conn, THUVIEN_PATH)
    GLOBAL_MATCHER.reload_from_db(conn)
    return len(rows_to_insert)


def export_thuvien_json(conn: sqlite3.Connection, out_path: Path | str | None = None) -> Path:
    target = Path(out_path) if out_path else THUVIEN_PATH
    rows = conn.execute("SELECT * FROM glossary_terms ORDER BY id").fetchall()
    payload = []
    for r in rows:
        item = {
            "id": r["id"],
            "termEnZh": r["term_en"],
            "translationVi": r["translation_vi"],
            "friendlyVi": r["friendly_vi"],
            "hostileVi": r["hostile_vi"],
            "indifferentVi": r["indifferent_vi"],
            "category": r["category"],
            "description": r["description"],
            "priority": r["priority"],
            "uiFixed": bool(r["ui_fixed"]),
            "updatedAt": r["updated_at"],
        }
        aliases = json.loads(r["aliases_en_json"] or "[]")
        if aliases:
            item["aliasesEn"] = aliases
        deps = json.loads(r["deprecated_vi_json"] or "[]")
        if deps:
            item["deprecatedVi"] = deps
        if r["translation_vi50"]:
            item["translationVi50"] = r["translation_vi50"]
        if r["pronoun_rule"]:
            item["pronounRule"] = r["pronoun_rule"]
        payload.append(item)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return target


def batch_replace_preview(
    conn: sqlite3.Connection,
    find_text: str,
    replace_text: str,
    edition: str = "vi100",
    speaker_uuid: str = "",
    act: str = "",
    map_key: str = "",
    status: str = "",
    category: str = "",
    whole_word: bool = False,
    case_sensitive: bool = False,
    use_regex: bool = False,
    max_preview: int = 300,
) -> dict:
    if not find_text:
        return {"total_matches": 0, "unsafe_count": 0, "items": []}
    flags = 0 if case_sensitive else re.IGNORECASE
    if use_regex:
        pat = re.compile(find_text, flags)
    else:
        esc = re.escape(find_text)
        pat = re.compile(rf"\b{esc}\b", flags) if whole_word else re.compile(esc, flags)

    col = "target_vi50" if edition == "vi50" else "target_vi100"
    where = [f"{col} != ''"]
    params: list = []
    if not use_regex:
        where.append(f"{col} LIKE ?")
        params.append(f"%{find_text}%")
    if speaker_uuid:
        where.append("primary_speaker_uuid = ?")
        params.append(speaker_uuid)
    if act:
        where.append("act = ?")
        params.append(act)
    if map_key:
        where.append("map_key = ?")
        params.append(map_key)
    if status:
        where.append("status = ?")
        params.append(status)
    if category:
        where.append("category_bucket = ?")
        params.append(category)

    where_sql = " AND ".join(where)
    rows = conn.execute(
        f"SELECT handle, version, string_type, source_en, {col} AS cur_text, speaker_name, act, map_key FROM strings WHERE {where_sql}",
        params,
    ).fetchall()

    items: list[dict] = []
    total_matches = 0
    unsafe_count = 0
    norm_repl = unicodedata.normalize("NFC", replace_text)

    for r in rows:
        cur = r["cur_text"]
        if not pat.search(cur):
            continue
        new_text = pat.sub(norm_repl, cur)
        if new_text == cur:
            continue
        total_matches += 1
        qa = validate_translation(r["source_en"], new_text, r["handle"], r["string_type"], r["version"])
        if not qa["ok"]:
            unsafe_count += 1
        if len(items) < max_preview:
            items.append({
                "handle": r["handle"],
                "speaker_name": r["speaker_name"],
                "act": r["act"],
                "map_key": r["map_key"],
                "source_en": r["source_en"],
                "before": cur,
                "after": new_text,
                "tag_ok": qa["ok"],
                "errors": qa["errors"],
            })

    return {"total_matches": total_matches, "unsafe_count": unsafe_count, "items": items}


def batch_replace_apply(
    conn: sqlite3.Connection,
    edition: str,
    replacements: list[dict],
    author: str = "Trưởng nhóm",
    skip_unsafe: bool = True,
) -> dict:
    col = "target_vi50" if edition == "vi50" else "target_vi100"
    ed_tag = "vi50" if edition == "vi50" else "vi100"
    batch_id = make_batch_id("batch_replace")
    now = utc_now()
    applied = 0
    skipped = 0

    for item in replacements:
        handle = item.get("handle", "")
        new_text = unicodedata.normalize("NFC", str(item.get("after", "")))
        row = conn.execute(
            f"SELECT version, string_type, source_en, {col} AS cur_text FROM strings WHERE handle = ?",
            (handle,),
        ).fetchone()
        if not row or row["cur_text"] == new_text:
            skipped += 1
            continue
        if skip_unsafe:
            qa = validate_translation(row["source_en"], new_text, handle, row["string_type"], row["version"])
            if not qa["ok"]:
                skipped += 1
                continue
        conn.execute(
            "INSERT INTO string_history(handle, edition, old_text, new_text, author, action_type, batch_id, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (handle, ed_tag, row["cur_text"], new_text, author, "batch_replace", batch_id, now),
        )
        conn.execute(
            f"UPDATE strings SET {col} = ?, updated_by = ?, updated_at = ? WHERE handle = ?",
            (new_text, author, now, handle),
        )
        applied += 1

    conn.commit()
    return {"batch_id": batch_id, "applied": applied, "skipped": skipped, "edition": ed_tag}


def undo_batch(conn: sqlite3.Connection, batch_id: str) -> dict:
    rows = conn.execute(
        "SELECT handle, edition, old_text FROM string_history WHERE batch_id = ? ORDER BY id DESC",
        (batch_id,),
    ).fetchall()
    reverted = 0
    now = utc_now()
    for r in rows:
        col = "target_vi50" if r["edition"] == "vi50" else "target_vi100"
        conn.execute(f"UPDATE strings SET {col} = ?, updated_at = ? WHERE handle = ?", (r["old_text"] or "", now, r["handle"]))
        reverted += 1
    conn.execute("DELETE FROM string_history WHERE batch_id = ?", (batch_id,))
    conn.commit()
    return {"batch_id": batch_id, "reverted": reverted}

import json
import re
import sqlite3
import unicodedata
import uuid
from datetime import datetime, timezone

from backend.core.qa_validator import validate_translation


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_meta(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM project_meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO project_meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def get_project_stats(conn: sqlite3.Connection) -> dict:
    total = conn.execute("SELECT COUNT(*) FROM strings").fetchone()[0]
    vi100_done = conn.execute("SELECT COUNT(*) FROM strings WHERE target_vi100 != ''").fetchone()[0]
    vi50_done = conn.execute("SELECT COUNT(*) FROM strings WHERE target_vi50 != ''").fetchone()[0]
    reviewed = conn.execute("SELECT COUNT(*) FROM strings WHERE status IN ('reviewed', 'locked') OR review_state = 'human_reviewed'").fetchone()[0]
    ai_pending = conn.execute(
        "SELECT COUNT(*) FROM strings WHERE review_state = 'ai_pending' OR ai_suggest_vi100 != '' OR ai_suggest_vi50 != ''"
    ).fetchone()[0]
    dialogs = conn.execute("SELECT COUNT(*) FROM dialogs").fetchone()[0]
    nodes = conn.execute("SELECT COUNT(*) FROM dialog_nodes").fetchone()[0]
    chars = conn.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
    glossary = conn.execute("SELECT COUNT(*) FROM glossary_terms").fetchone()[0]
    maps = conn.execute("SELECT COUNT(*) FROM maps_2d").fetchone()[0]
    encounters = conn.execute("SELECT COUNT(*) FROM map_encounters").fetchone()[0]
    flags = conn.execute("SELECT COUNT(*) FROM flags_catalog").fetchone()[0]
    reactions = conn.execute("SELECT COUNT(*) FROM approval_reactions").fetchone()[0]
    dcs = conn.execute("SELECT COUNT(*) FROM difficulty_classes").fetchone()[0]
    fs_count = conn.execute("SELECT COUNT(*) FROM strings WHERE string_type = 'TranslatedFSString'").fetchone()[0]
    by_act = [
        dict(r)
        for r in conn.execute(
            """
            SELECT COALESCE(NULLIF(act, ''), 'System/Global') AS act,
                   COUNT(*) AS total,
                   SUM(CASE WHEN target_vi100 != '' THEN 1 ELSE 0 END) AS translated_vi100
            FROM strings
            GROUP BY COALESCE(NULLIF(act, ''), 'System/Global')
            ORDER BY total DESC
            """
        ).fetchall()
    ]
    return {
        "total_strings": total,
        "vi100_translated": vi100_done,
        "vi50_translated": vi50_done,
        "reviewed": reviewed,
        "ai_pending_count": ai_pending,
        "human_reviewed_count": reviewed,
        "fs_string_count": fs_count,
        "dialogs": dialogs,
        "dialog_nodes": nodes,
        "characters": chars,
        "glossary_terms": glossary,
        "maps": maps,
        "encounters": encounters,
        "flags": flags,
        "approval_reactions": reactions,
        "difficulty_classes": dcs,
        "by_act": by_act,
        "game_data_dir": get_meta(conn, "game_data_dir"),
        "release_dir": get_meta(conn, "release_dir"),
        "viethoa_synced_at": get_meta(conn, "viethoa_synced_at"),
        "extracted_at": get_meta(conn, "extracted_at"),
    }


def _sanitize_fts_query(q: str) -> str:
    tokens = re.findall(r'[\w\u00C0-\u024F\u1E00-\u1EFF]+', q.strip())
    if not tokens:
        return ""
    return " ".join(f'"{t}"*' for t in tokens[:10])


def search_strings(
    conn: sqlite3.Connection,
    q: str = "",
    act: str = "",
    map_key: str = "",
    speaker_uuid: str = "",
    status: str = "",
    review_state: str = "",
    category: str = "",
    has_approval: bool | None = None,
    has_roll: bool | None = None,
    string_type: str = "",
    untranslated_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    limit = max(1, min(200, int(limit)))
    offset = max(0, int(offset))
    where: list[str] = []
    params: list = []
    from_sql = "strings s"

    q_clean = q.strip()
    if q_clean:
        if re.fullmatch(r"h[0-9a-fg]{8,40}", q_clean, re.I):
            where.append("s.handle LIKE ?")
            params.append(f"{q_clean}%")
        else:
            fts_q = _sanitize_fts_query(q_clean)
            if fts_q:
                from_sql = "strings_fts f JOIN strings s ON s.rowid = f.rowid"
                where.append("strings_fts MATCH ?")
                params.append(fts_q)
            else:
                where.append("(s.source_en LIKE ? OR s.target_vi100 LIKE ?)")
                params.extend([f"%{q_clean}%", f"%{q_clean}%"])

    if act:
        where.append("s.act = ?")
        params.append(act)
    if map_key:
        where.append("s.map_key = ?")
        params.append(map_key)
    if speaker_uuid:
        where.append("s.primary_speaker_uuid = ?")
        params.append(speaker_uuid)
    if status:
        if status == "ai_pending":
            where.append("(s.review_state = 'ai_pending' OR s.ai_suggest_vi100 != '' OR s.ai_suggest_vi50 != '')")
        elif status == "human_reviewed":
            where.append("(s.review_state = 'human_reviewed' OR s.status = 'reviewed')")
        else:
            where.append("s.status = ?")
            params.append(status)
    if review_state:
        if review_state == "ai_pending":
            where.append("(s.review_state = 'ai_pending' OR s.ai_suggest_vi100 != '' OR s.ai_suggest_vi50 != '')")
        else:
            where.append("s.review_state = ?")
            params.append(review_state)
    if category:
        where.append("s.category_bucket = ?")
        params.append(category)
    if has_approval is True:
        where.append("s.has_approval = 1")
    if has_roll is True:
        where.append("s.has_roll = 1")
    if string_type:
        where.append("s.string_type = ?")
        params.append(string_type)
    if untranslated_only:
        where.append("s.target_vi100 = ''")

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    total = conn.execute(f"SELECT COUNT(*) FROM {from_sql} {where_sql}", params).fetchone()[0]
    order_sql = "ORDER BY bm25(strings_fts), s.handle" if (q_clean and "strings_fts" in from_sql) else "ORDER BY s.handle"
    rows = conn.execute(
        f"""
        SELECT s.handle, s.version, s.string_type, s.fs_args_json, s.source_en,
               s.target_vi100, s.target_vi50, s.gender_variants_json, s.status,
               s.category_bucket, s.primary_dialog_uuid, s.primary_node_uuid,
               s.primary_speaker_uuid, s.speaker_name, s.act, s.map_key, s.area_name,
               s.has_approval, s.max_approval_abs, s.has_roll, s.translator_note,
               s.updated_by, s.updated_at,
               s.ai_suggest_vi100, s.ai_suggest_vi50, s.ai_suggest_model, s.ai_suggest_at, s.review_state
        FROM {from_sql}
        {where_sql}
        {order_sql}
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        d["fs_args"] = json.loads(d.pop("fs_args_json") or "[]")
        d["gender_variants"] = json.loads(d.pop("gender_variants_json") or "{}")
        items.append(d)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


def get_string_detail(conn: sqlite3.Connection, handle: str) -> dict | None:
    r = conn.execute("SELECT * FROM strings WHERE handle = ?", (handle,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["fs_args"] = json.loads(d.pop("fs_args_json") or "[]")
    d["gender_variants"] = json.loads(d.pop("gender_variants_json") or "{}")
    hist = [
        dict(h)
        for h in conn.execute(
            "SELECT id, edition, old_text, new_text, author, action_type, batch_id, created_at FROM string_history WHERE handle = ? ORDER BY id DESC LIMIT 25",
            (handle,),
        ).fetchall()
    ]
    d["history"] = hist
    d["qa_vi100"] = validate_translation(d["source_en"], d["target_vi100"], handle, d["string_type"], d["version"])
    d["qa_vi50"] = validate_translation(d["source_en"], d["target_vi50"], handle, d["string_type"], d["version"])
    d["qa_ai_vi100"] = (
        validate_translation(d["source_en"], d.get("ai_suggest_vi100", ""), handle, d["string_type"], d["version"])
        if d.get("ai_suggest_vi100")
        else None
    )
    d["qa_ai_vi50"] = (
        validate_translation(d["source_en"], d.get("ai_suggest_vi50", ""), handle, d["string_type"], d["version"])
        if d.get("ai_suggest_vi50")
        else None
    )
    return d


def update_string_translation(
    conn: sqlite3.Connection,
    handle: str,
    target_vi100: str | None = None,
    target_vi50: str | None = None,
    gender_variants: dict | None = None,
    status: str | None = None,
    review_state: str | None = None,
    clear_ai_suggest_edition: str | None = None,
    translator_note: str | None = None,
    author: str = "Người dịch",
    action_type: str = "edit",
    batch_id: str = "",
) -> dict | None:
    cur = conn.execute("SELECT * FROM strings WHERE handle = ?", (handle,)).fetchone()
    if not cur:
        return None
    now = utc_now()
    new_v100 = unicodedata.normalize("NFC", target_vi100) if target_vi100 is not None else cur["target_vi100"]
    new_v50 = unicodedata.normalize("NFC", target_vi50) if target_vi50 is not None else cur["target_vi50"]
    if gender_variants is not None:
        # Normalize nested NFC strings
        norm_gv = {}
        for ed, slots in gender_variants.items():
            if isinstance(slots, dict):
                norm_gv[ed] = {str(k): unicodedata.normalize("NFC", str(v)) for k, v in slots.items() if str(v) != ""}
        new_gv_json = json.dumps(norm_gv, ensure_ascii=False)
    else:
        new_gv_json = cur["gender_variants_json"]

    new_status = status if status is not None else cur["status"]
    new_review = review_state if review_state is not None else cur["review_state"]
    if action_type == "edit":
        if new_v100.strip() or new_v50.strip():
            if review_state is None:
                new_review = "human_reviewed"
            if status is None:
                new_status = "reviewed"
        elif status is None and not new_v100.strip() and not new_v50.strip():
            new_status = "untranslated"
            if review_state is None:
                new_review = "none"
    elif action_type == "ai_apply_draft":
        if review_state is None:
            new_review = "ai_pending"
        if status is None and (new_v100.strip() or new_v50.strip()):
            new_status = "translated"
    else:
        if status is None and new_v100.strip() and cur["status"] == "untranslated":
            new_status = "translated"
        elif status is None and not new_v100.strip():
            new_status = "untranslated"

    new_ai_100 = cur["ai_suggest_vi100"]
    new_ai_50 = cur["ai_suggest_vi50"]
    if clear_ai_suggest_edition == "vi100":
        new_ai_100 = ""
    elif clear_ai_suggest_edition == "vi50":
        new_ai_50 = ""
    elif clear_ai_suggest_edition == "both":
        new_ai_100 = ""
        new_ai_50 = ""

    new_note = unicodedata.normalize("NFC", translator_note) if translator_note is not None else cur["translator_note"]

    if new_v100 != cur["target_vi100"]:
        conn.execute(
            "INSERT INTO string_history(handle, edition, old_text, new_text, author, action_type, batch_id, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (handle, "vi100", cur["target_vi100"], new_v100, author, action_type, batch_id, now),
        )
    if new_v50 != cur["target_vi50"]:
        conn.execute(
            "INSERT INTO string_history(handle, edition, old_text, new_text, author, action_type, batch_id, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (handle, "vi50", cur["target_vi50"], new_v50, author, action_type, batch_id, now),
        )

    conn.execute(
        """
        UPDATE strings
        SET target_vi100 = ?, target_vi50 = ?, gender_variants_json = ?,
            status = ?, review_state = ?, ai_suggest_vi100 = ?, ai_suggest_vi50 = ?,
            translator_note = ?, updated_by = ?, updated_at = ?
        WHERE handle = ?
        """,
        (new_v100, new_v50, new_gv_json, new_status, new_review, new_ai_100, new_ai_50, new_note, author, now, handle),
    )

    # Refresh translated_count on primary dialog if present
    if cur["primary_dialog_uuid"] and (bool(new_v100.strip()) != bool(cur["target_vi100"].strip())):
        delta = 1 if new_v100.strip() else -1
        conn.execute(
            "UPDATE dialogs SET translated_count = MAX(0, MIN(line_count, translated_count + ?)) WHERE dialog_uuid = ?",
            (delta, cur["primary_dialog_uuid"]),
        )

    return get_string_detail(conn, handle)


def list_dialogs(
    conn: sqlite3.Connection,
    q: str = "",
    act: str = "",
    map_key: str = "",
    speaker: str = "",
    companion_approval: str = "",
    has_approval: bool = False,
    has_roll: bool = False,
    progress: str = "",
    include_automated: bool = False,
    limit: int = 80,
    offset: int = 0,
) -> dict:
    limit = max(1, min(300, int(limit)))
    offset = max(0, int(offset))
    where: list[str] = ["line_count > 0"]
    params: list = []

    if not include_automated and not q:
        where.append("automated = 0")
    if q.strip():
        like = f"%{q.strip()}%"
        where.append("(name LIKE ? OR synopsis LIKE ? OR synopsis_vi LIKE ? OR area_name_vi LIKE ? OR speakers_json LIKE ?)")
        params.extend([like, like, like, like, like])
    if act:
        where.append("act = ?")
        params.append(act)
    if map_key:
        where.append("map_key = ?")
        params.append(map_key)
    if speaker:
        where.append("speakers_json LIKE ?")
        params.append(f"%{speaker}%")
    if companion_approval:
        where.append("approval_summary_json LIKE ?")
        params.append(f"%{companion_approval}%")
    if has_approval:
        where.append("has_approval = 1")
    if has_roll:
        where.append("has_roll = 1")
    if progress == "untranslated":
        where.append("translated_count = 0")
    elif progress == "in_progress":
        where.append("translated_count > 0 AND translated_count < line_count")
    elif progress == "done":
        where.append("translated_count >= line_count AND line_count > 0")

    where_sql = "WHERE " + " AND ".join(where)
    total = conn.execute(f"SELECT COUNT(*) FROM dialogs {where_sql}", params).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT dialog_uuid, name, act, map_key, area_name_vi, category, automated,
               synopsis, how_to_trigger, synopsis_vi, how_to_trigger_vi,
               context_ai_model, context_ai_at, speakers_json, node_count, line_count,
               translated_count, has_approval, approval_summary_json, has_roll
        FROM dialogs
        {where_sql}
        ORDER BY (CASE WHEN synopsis != '' THEN 0 ELSE 1 END), has_approval DESC, has_roll DESC, line_count DESC
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        d["speakers"] = json.loads(d.pop("speakers_json") or "[]")
        d["approval_summary"] = json.loads(d.pop("approval_summary_json") or "[]")
        d["progress_pct"] = round(100.0 * d["translated_count"] / d["line_count"], 1) if d["line_count"] else 100.0
        items.append(d)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


def get_dialog_tree(conn: sqlite3.Connection, dialog_uuid: str) -> dict | None:
    dlg_row = conn.execute("SELECT * FROM dialogs WHERE dialog_uuid = ?", (dialog_uuid,)).fetchone()
    if not dlg_row:
        return None
    dlg = dict(dlg_row)
    dlg["speakers"] = json.loads(dlg.pop("speakers_json") or "[]")
    dlg["root_nodes"] = json.loads(dlg.pop("root_nodes_json") or "[]")
    dlg["approval_summary"] = json.loads(dlg.pop("approval_summary_json") or "[]")
    dlg["progress_pct"] = round(100.0 * dlg["translated_count"] / dlg["line_count"], 1) if dlg["line_count"] else 100.0

    node_rows = conn.execute(
        "SELECT * FROM dialog_nodes WHERE dialog_uuid = ? ORDER BY ord_index",
        (dialog_uuid,),
    ).fetchall()
    edge_rows = conn.execute(
        "SELECT parent_uuid, child_uuid, ord FROM dialog_edges WHERE dialog_uuid = ? ORDER BY parent_uuid, ord",
        (dialog_uuid,),
    ).fetchall()

    children_map: dict[str, list[str]] = {}
    parents_map: dict[str, list[str]] = {}
    for e in edge_rows:
        children_map.setdefault(e["parent_uuid"], []).append(e["child_uuid"])
        parents_map.setdefault(e["child_uuid"], []).append(e["parent_uuid"])

    handles_needed: set[str] = set()
    parsed_nodes: dict[str, dict] = {}
    for nr in node_rows:
        nd = dict(nr)
        tts = json.loads(nd.pop("tagged_texts_json") or "[]")
        for tt in tts:
            h = tt.get("handle")
            if h:
                handles_needed.add(h)
        nd["tagged_texts"] = tts
        nd["approval_deltas"] = json.loads(nd.pop("approval_deltas_json") or "[]")
        nd["check_flags"] = json.loads(nd.pop("check_flags_json") or "[]")
        nd["set_flags"] = json.loads(nd.pop("set_flags_json") or "[]")
        nd["consequences"] = json.loads(nd.pop("consequences_json") or "[]")
        nd["children"] = children_map.get(nd["node_uuid"], [])
        nd["parents"] = parents_map.get(nd["node_uuid"], [])
        parsed_nodes[nd["node_uuid"]] = nd

    strings_map: dict[str, dict] = {}
    if handles_needed:
        hlist = list(handles_needed)
        for i in range(0, len(hlist), 400):
            chunk = hlist[i : i + 400]
            ph = ",".join("?" * len(chunk))
            for sr in conn.execute(
                f"""
                SELECT handle, version, string_type, fs_args_json, source_en,
                       target_vi100, target_vi50, gender_variants_json, status, translator_note,
                       ai_suggest_vi100, ai_suggest_vi50, ai_suggest_model, ai_suggest_at, review_state
                FROM strings WHERE handle IN ({ph})
                """,
                chunk,
            ).fetchall():
                sd = dict(sr)
                sd["fs_args"] = json.loads(sd.pop("fs_args_json") or "[]")
                sd["gender_variants"] = json.loads(sd.pop("gender_variants_json") or "{}")
                strings_map[sd["handle"]] = sd

    return {
        "dialog": dlg,
        "nodes": parsed_nodes,
        "edges": [{"from": e["parent_uuid"], "to": e["child_uuid"], "ord": e["ord"]} for e in edge_rows],
        "strings": strings_map,
    }


def make_batch_id(prefix: str = "batch") -> str:
    return f"{prefix}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

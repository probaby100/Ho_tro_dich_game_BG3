import json
import tempfile
import unicodedata
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.config import THUVIEN_PATH
from backend.core.glossary_engine import (
    GLOBAL_MATCHER,
    batch_replace_apply,
    batch_replace_preview,
    export_thuvien_json,
    import_glossary_json_file,
    undo_batch,
)
from backend.db.queries import utc_now
from backend.db.schema import get_connection

router = APIRouter(prefix="/api/glossary", tags=["glossary"])


class GlossaryTermUpsert(BaseModel):
    id: str = ""
    term_en: str
    aliases_en: list[str] = []
    translation_vi: str
    translation_vi50: str = ""
    friendly_vi: str = ""
    hostile_vi: str = ""
    indifferent_vi: str = ""
    category: str = "Chung"
    pronoun_rule: str = ""
    description: str = ""
    deprecated_vi: list[str] = []
    priority: str = "standard"
    ui_fixed: bool = False


class RecognizeRequest(BaseModel):
    source_en: str
    target_vi: str = ""


class BatchPreviewRequest(BaseModel):
    find_text: str
    replace_text: str
    edition: str = "vi100"
    speaker_uuid: str = ""
    act: str = ""
    map_key: str = ""
    status: str = ""
    category: str = ""
    whole_word: bool = False
    case_sensitive: bool = False
    use_regex: bool = False
    max_preview: int = 300


class BatchApplyRequest(BaseModel):
    edition: str = "vi100"
    replacements: list[dict]
    author: str = "Trưởng nhóm"
    skip_unsafe: bool = True


@router.get("")
def list_glossary(
    q: str = "",
    category: str = "",
    priority: str = "",
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    conn = get_connection()
    try:
        where = []
        params = []
        if q.strip():
            like = f"%{q.strip()}%"
            where.append("(term_en LIKE ? OR translation_vi LIKE ? OR aliases_en_json LIKE ? OR description LIKE ?)")
            params.extend([like, like, like, like])
        if category:
            where.append("category = ?")
            params.append(category)
        if priority:
            where.append("priority = ?")
            params.append(priority)
        wsql = ("WHERE " + " AND ".join(where)) if where else ""
        total = conn.execute(f"SELECT COUNT(*) FROM glossary_terms {wsql}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM glossary_terms {wsql} ORDER BY priority = 'core' DESC, term_en COLLATE NOCASE LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        cats = [
            dict(c)
            for c in conn.execute("SELECT category, COUNT(*) AS count FROM glossary_terms GROUP BY category ORDER BY count DESC").fetchall()
        ]
    finally:
        conn.close()
    items = []
    for r in rows:
        d = dict(r)
        d["aliases_en"] = json.loads(d.pop("aliases_en_json") or "[]")
        d["deprecated_vi"] = json.loads(d.pop("deprecated_vi_json") or "[]")
        items.append(d)
    return {"total": total, "items": items, "categories": cats}


@router.post("/term")
def upsert_term(req: GlossaryTermUpsert):
    tid = req.id.strip() or f"tv-{uuid.uuid4().hex[:8]}"
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO glossary_terms(
                id, term_en, aliases_en_json, translation_vi, translation_vi50,
                friendly_vi, hostile_vi, indifferent_vi, category, pronoun_rule,
                description, deprecated_vi_json, priority, ui_fixed, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                term_en=excluded.term_en, aliases_en_json=excluded.aliases_en_json,
                translation_vi=excluded.translation_vi, translation_vi50=excluded.translation_vi50,
                friendly_vi=excluded.friendly_vi, hostile_vi=excluded.hostile_vi,
                indifferent_vi=excluded.indifferent_vi, category=excluded.category,
                pronoun_rule=excluded.pronoun_rule, description=excluded.description,
                deprecated_vi_json=excluded.deprecated_vi_json, priority=excluded.priority,
                ui_fixed=excluded.ui_fixed, updated_at=excluded.updated_at
            """,
            (
                tid,
                unicodedata.normalize("NFC", req.term_en.strip()),
                json.dumps(req.aliases_en, ensure_ascii=False),
                unicodedata.normalize("NFC", req.translation_vi.strip()),
                unicodedata.normalize("NFC", req.translation_vi50.strip()),
                unicodedata.normalize("NFC", req.friendly_vi.strip()),
                unicodedata.normalize("NFC", req.hostile_vi.strip()),
                unicodedata.normalize("NFC", req.indifferent_vi.strip()),
                req.category.strip(),
                unicodedata.normalize("NFC", req.pronoun_rule.strip()),
                unicodedata.normalize("NFC", req.description.strip()),
                json.dumps(req.deprecated_vi, ensure_ascii=False),
                req.priority,
                1 if req.ui_fixed else 0,
                utc_now(),
            ),
        )
        conn.commit()
        export_thuvien_json(conn, THUVIEN_PATH)
        GLOBAL_MATCHER.reload_from_db(conn)
    finally:
        conn.close()
    return {"id": tid, "saved": True}


@router.delete("/term/{term_id}")
def delete_term(term_id: str):
    conn = get_connection()
    try:
        cur = conn.execute("DELETE FROM glossary_terms WHERE id = ?", (term_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy thuật ngữ")
        export_thuvien_json(conn, THUVIEN_PATH)
        GLOBAL_MATCHER.reload_from_db(conn)
    finally:
        conn.close()
    return {"deleted": True, "id": term_id}


@router.post("/recognize")
def recognize_terms(req: RecognizeRequest):
    return {"matches": GLOBAL_MATCHER.recognize(req.source_en, req.target_vi)}


@router.get("/autocomplete")
def autocomplete_terms(q: str = "", limit: int = 12):
    return {"items": GLOBAL_MATCHER.autocomplete(q, limit=limit)}


@router.post("/import")
async def import_thuvien(file: UploadFile = File(...)):
    raw = await file.read()
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        tf.write(raw)
        tmp = Path(tf.name)
    conn = get_connection()
    try:
        count = import_glossary_json_file(conn, tmp, write_thuvien=True)
    finally:
        conn.close()
        tmp.unlink(missing_ok=True)
    return {"imported": count, "filename": file.filename}


@router.get("/download")
def download_thuvien():
    conn = get_connection()
    try:
        out = export_thuvien_json(conn, THUVIEN_PATH)
    finally:
        conn.close()
    return FileResponse(out, media_type="application/json", filename="thuvien.json")


@router.post("/batch-preview")
def batch_preview_api(req: BatchPreviewRequest):
    conn = get_connection()
    try:
        return batch_replace_preview(
            conn,
            find_text=req.find_text,
            replace_text=req.replace_text,
            edition=req.edition,
            speaker_uuid=req.speaker_uuid,
            act=req.act,
            map_key=req.map_key,
            status=req.status,
            category=req.category,
            whole_word=req.whole_word,
            case_sensitive=req.case_sensitive,
            use_regex=req.use_regex,
            max_preview=req.max_preview,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@router.post("/batch-apply")
def batch_apply_api(req: BatchApplyRequest):
    conn = get_connection()
    try:
        return batch_replace_apply(conn, req.edition, req.replacements, req.author, req.skip_unsafe)
    finally:
        conn.close()


@router.post("/batch-undo/{batch_id}")
def batch_undo_api(batch_id: str):
    conn = get_connection()
    try:
        return undo_batch(conn, batch_id)
    finally:
        conn.close()

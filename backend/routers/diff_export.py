import json
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.config import EXPORTS_DIR
from backend.core.diff_merge_engine import (
    compute_word_diff,
    create_import_diff_batch,
    export_project,
    merge_import_items,
)
from backend.core.glossary_engine import undo_batch
from backend.db.schema import get_connection

import_router = APIRouter(prefix="/api/import", tags=["import"])
export_router = APIRouter(prefix="/api/export", tags=["export"])


class MergeRequest(BaseModel):
    handles: list[str] | None = None
    mode: str = "selected"  # selected | all | new_only | modified_only
    skip_unsafe: bool = True
    author: str = "Gộp cộng đồng"
    custom_texts: dict[str, str] = {}


class ExportRequest(BaseModel):
    mode: str  # bg3vh | pak | xml | loca | project_zip
    edition: str = "vi100"
    mod_name: str = "BG3VietHoaCommunity"
    mod_author: str = "BG3 Viet Hoa Community"
    fallback_to_en: bool = True
    output_dir: str = ""


@import_router.post("/upload")
async def upload_translation_file(file: UploadFile = File(...), edition: str = Form("vi100")):
    raw = await file.read()
    conn = get_connection()
    try:
        return create_import_diff_batch(conn, file.filename or "upload.json", raw, edition=edition)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@import_router.get("/batches")
def list_import_batches():
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM import_batches ORDER BY created_at DESC LIMIT 30").fetchall()
    finally:
        conn.close()
    return {"items": [dict(r) for r in rows]}


@import_router.get("/batches/{batch_id}/items")
def get_import_batch_items(
    batch_id: str,
    diff_status: str = "",  # new | modified | warning
    q: str = "",
    only_pending: bool = True,
    limit: int = Query(60, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    conn = get_connection()
    try:
        where = ["d.batch_id = ?"]
        params: list = [batch_id]
        if only_pending:
            where.append("d.merged = 0")
        if diff_status == "new":
            where.append("d.diff_status = 'new'")
        elif diff_status == "modified":
            where.append("d.diff_status = 'modified'")
        elif diff_status == "warning":
            where.append("d.tag_ok = 0")
        if q.strip():
            like = f"%{q.strip()}%"
            where.append("(d.handle LIKE ? OR s.source_en LIKE ? OR d.old_vi LIKE ? OR d.new_vi LIKE ?)")
            params.extend([like, like, like, like])
        wsql = "WHERE " + " AND ".join(where)
        total = conn.execute(
            f"SELECT COUNT(*) FROM import_diff_items d JOIN strings s ON s.handle = d.handle {wsql}",
            params,
        ).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT d.handle, d.old_vi, d.new_vi, d.diff_status, d.tag_ok, d.tag_issues_json, d.merged,
                   s.source_en, s.speaker_name, s.act, s.version, s.string_type
            FROM import_diff_items d
            JOIN strings s ON s.handle = d.handle
            {wsql}
            ORDER BY d.tag_ok ASC, d.handle ASC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    finally:
        conn.close()

    items = []
    for r in rows:
        it = dict(r)
        it["tag_issues"] = json.loads(it.pop("tag_issues_json") or "[]")
        it["word_diff"] = compute_word_diff(it["old_vi"], it["new_vi"])
        items.append(it)
    return {"total": total, "items": items}


@import_router.post("/batches/{batch_id}/merge")
def merge_batch_api(batch_id: str, req: MergeRequest):
    conn = get_connection()
    try:
        return merge_import_items(
            conn,
            batch_id=batch_id,
            handles=req.handles,
            mode=req.mode,
            skip_unsafe=req.skip_unsafe,
            author=req.author,
            custom_texts=req.custom_texts,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    finally:
        conn.close()


@import_router.post("/undo/{undo_batch_id}")
def undo_merge_api(undo_batch_id: str):
    conn = get_connection()
    try:
        return undo_batch(conn, undo_batch_id)
    finally:
        conn.close()


@export_router.post("/build")
def build_export_api(req: ExportRequest):
    conn = get_connection()
    try:
        res = export_project(
            conn,
            mode=req.mode,
            edition=req.edition,
            mod_name=req.mod_name,
            mod_author=req.mod_author,
            fallback_to_en=req.fallback_to_en,
            output_dir=req.output_dir,
        )
        res["download_url"] = f"/api/export/download/{res['filename']}"
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@export_router.get("/files")
def list_export_files():
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for p in sorted(EXPORTS_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.is_file():
            items.append({
                "filename": p.name,
                "file_size": p.stat().st_size,
                "download_url": f"/api/export/download/{p.name}",
            })
    return {"items": items[:30]}


@export_router.get("/download/{filename}")
def download_export_file(filename: str):
    safe = Path(filename).name
    fp = EXPORTS_DIR / safe
    if not fp.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy file xuất")
    return FileResponse(fp, filename=safe, media_type="application/octet-stream")

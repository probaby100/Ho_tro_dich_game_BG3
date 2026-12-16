from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.core.glossary_engine import GLOBAL_MATCHER
from backend.core.qa_validator import validate_translation
from backend.db.queries import get_string_detail, search_strings, update_string_translation
from backend.db.schema import get_connection

router = APIRouter(prefix="/api/strings", tags=["strings"])


class StringUpdateRequest(BaseModel):
    target_vi100: str | None = None
    target_vi50: str | None = None
    gender_variants: dict | None = None
    status: str | None = None
    review_state: str | None = None
    clear_ai_suggest_edition: str | None = None
    translator_note: str | None = None
    author: str = "Người dịch"
    action_type: str = "edit"


class ValidateRequest(BaseModel):
    handle: str = ""
    source_en: str
    target_vi: str
    string_type: str = "TranslatedString"
    version: int = 1


@router.get("")
def list_strings_api(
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
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    conn = get_connection()
    try:
        return search_strings(
            conn,
            q=q,
            act=act,
            map_key=map_key,
            speaker_uuid=speaker_uuid,
            status=status,
            review_state=review_state,
            category=category,
            has_approval=has_approval,
            has_roll=has_roll,
            string_type=string_type,
            untranslated_only=untranslated_only,
            limit=limit,
            offset=offset,
        )
    finally:
        conn.close()


@router.get("/{handle}")
def get_string_api(handle: str):
    conn = get_connection()
    try:
        item = get_string_detail(conn, handle)
    finally:
        conn.close()
    if not item:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy handle {handle}")
    item["recognized_terms"] = GLOBAL_MATCHER.recognize(item["source_en"], item["target_vi100"])
    return item


@router.put("/{handle}")
def update_string_api(handle: str, req: StringUpdateRequest):
    conn = get_connection()
    try:
        updated = update_string_translation(
            conn,
            handle=handle,
            target_vi100=req.target_vi100,
            target_vi50=req.target_vi50,
            gender_variants=req.gender_variants,
            status=req.status,
            review_state=req.review_state,
            clear_ai_suggest_edition=req.clear_ai_suggest_edition,
            translator_note=req.translator_note,
            author=req.author,
            action_type=req.action_type,
        )
        if not updated:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy handle {handle}")
        conn.commit()
    finally:
        conn.close()
    updated["recognized_terms"] = GLOBAL_MATCHER.recognize(updated["source_en"], updated["target_vi100"])
    return updated


@router.post("/validate")
def validate_string_api(req: ValidateRequest):
    qa = validate_translation(req.source_en, req.target_vi, req.handle, req.string_type, req.version)
    terms = GLOBAL_MATCHER.recognize(req.source_en, req.target_vi)
    return {"qa": qa, "recognized_terms": terms}

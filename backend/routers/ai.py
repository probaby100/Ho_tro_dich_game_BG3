from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.core.ai_settings import (
    DEFAULT_SYSTEM_PROMPT,
    delete_ai_profile,
    load_ai_settings,
    resolve_credentials,
    save_ai_settings_meta,
    upsert_ai_profile,
)
from backend.core.ai_translator import (
    apply_batch_job_suggestions,
    cancel_batch_job,
    fetch_remote_models,
    get_batch_job_detail,
    get_context_translation_stats,
    get_token_stats,
    list_batch_jobs,
    pause_batch_job,
    query_batch_targets,
    reset_session_tokens,
    resume_batch_job,
    start_batch_job,
    suggest_dialog_branch,
    suggest_single_handle,
    test_ai_connection,
    translate_context_batch,
    translate_dialog_context,
)
from backend.core.glossary_engine import GLOBAL_MATCHER
from backend.db.queries import get_string_detail, update_string_translation
from backend.db.schema import get_connection

router = APIRouter(prefix="/api/ai", tags=["ai"])


class SettingsMetaRequest(BaseModel):
    active_profile_id: str | None = None
    system_prompt: str | None = None


class ProfileUpsertRequest(BaseModel):
    id: str = ""
    name: str = ""
    preset: str = "vilao"
    base_url: str | None = None
    api_key: str | None = None
    clear_api_key: bool = False
    model: str | None = None
    temperature: float = 0.3
    max_tokens: int = 1024
    timeout_sec: float = 60.0
    concurrency_default: int = 4
    set_active: bool = False


class ConnectionProbeRequest(BaseModel):
    profile_id: str = ""
    base_url: str = ""
    api_key: str | None = None
    model: str = ""


class SuggestRequest(BaseModel):
    handle: str
    edition: str = "vi100"
    dialog_uuid: str | None = None
    node_uuid: str | None = None
    history_node_ids: list[str] | None = None
    profile_id: str = ""


class SuggestBranchRequest(BaseModel):
    dialog_uuid: str
    active_node_uuid: str
    node_uuids: list[str] | None = None
    history_node_ids: list[str] | None = None
    edition: str = "vi100"
    max_nodes: int = 12
    profile_id: str = ""


class ApplySuggestionRequest(BaseModel):
    handle: str
    edition: str = "vi100"
    text: str | None = None
    approve_as_human: bool = False
    author: str = "Người dịch"


class DismissSuggestionRequest(BaseModel):
    handle: str
    edition: str = "vi100"


class BatchPreviewRequest(BaseModel):
    scope: str = "untranslated"  # untranslated | no_ai_suggest | filtered
    edition: str = "vi100"
    act: str = ""
    map_key: str = ""
    speaker_uuid: str = ""
    speaker_name: str = ""
    category: str = ""
    dialog_query: str = ""
    q: str = ""
    handles: list[str] | None = None
    limit: int = 100


class BatchStartRequest(BatchPreviewRequest):
    concurrency: int = 4
    apply_to_empty: bool = False
    profile_id: str = ""


class BatchResumeRequest(BaseModel):
    concurrency: int | None = None
    retry_errors: bool = True
    profile_id: str = ""


class BatchApplyRequest(BaseModel):
    handles: list[str] | None = None
    overwrite_existing: bool = False


class TranslateContextRequest(BaseModel):
    dialog_uuid: str
    active_node_uuid: str | None = None
    include_nodes: bool = True
    node_only: bool = False
    max_nodes: int = 20
    force: bool = False
    profile_id: str = ""


class TranslateContextBatchRequest(BaseModel):
    act: str = ""
    map_key: str = ""
    q: str = ""
    limit: int = 20
    concurrency: int = 3
    include_nodes: bool = False
    force: bool = False
    profile_id: str = ""


@router.get("/settings")
def api_get_ai_settings():
    data = load_ai_settings(include_secrets=False)
    data["tokens"] = get_token_stats()
    return data


@router.put("/settings")
def api_update_ai_settings(req: SettingsMetaRequest):
    data = save_ai_settings_meta(active_profile_id=req.active_profile_id, system_prompt=req.system_prompt)
    data["tokens"] = get_token_stats()
    return data


@router.post("/settings/reset-prompt")
def api_reset_prompt():
    data = save_ai_settings_meta(system_prompt=DEFAULT_SYSTEM_PROMPT)
    data["tokens"] = get_token_stats()
    return data


@router.post("/profiles")
def api_upsert_profile(req: ProfileUpsertRequest):
    res = upsert_ai_profile(req.model_dump())
    res["settings"]["tokens"] = get_token_stats()
    return res


@router.delete("/profiles/{profile_id}")
def api_delete_profile(profile_id: str):
    try:
        data = delete_ai_profile(profile_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    data["tokens"] = get_token_stats()
    return data


@router.post("/models")
async def api_fetch_models(req: ConnectionProbeRequest):
    creds = resolve_credentials(profile_id=req.profile_id, base_url=req.base_url, api_key=req.api_key)
    return await fetch_remote_models(creds["base_url"], creds["api_key"], timeout_sec=min(30.0, creds["timeout_sec"]))


@router.post("/test")
async def api_test_connection(req: ConnectionProbeRequest):
    creds = resolve_credentials(profile_id=req.profile_id, base_url=req.base_url, api_key=req.api_key, model=req.model)
    return await test_ai_connection(creds["base_url"], creds["api_key"], creds["model"], timeout_sec=min(40.0, creds["timeout_sec"]))


@router.get("/tokens")
def api_get_tokens():
    return get_token_stats()


@router.post("/tokens/reset-session")
def api_reset_tokens():
    return reset_session_tokens()


@router.post("/suggest")
async def api_suggest_single(req: SuggestRequest):
    try:
        res = await suggest_single_handle(
            handle=req.handle,
            edition=req.edition,
            dialog_uuid=req.dialog_uuid,
            node_uuid=req.node_uuid,
            history_node_ids=req.history_node_ids,
            profile_id=req.profile_id,
        )
        if res.get("string_item"):
            res["string_item"]["recognized_terms"] = GLOBAL_MATCHER.recognize(
                res["string_item"]["source_en"], res["string_item"]["target_vi100"]
            )
        return res
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Lỗi gọi API AI: {exc}")


@router.post("/suggest-branch")
async def api_suggest_branch(req: SuggestBranchRequest):
    try:
        return await suggest_dialog_branch(
            dialog_uuid=req.dialog_uuid,
            active_node_uuid=req.active_node_uuid,
            node_uuids=req.node_uuids,
            history_node_ids=req.history_node_ids,
            edition=req.edition,
            max_nodes=req.max_nodes,
            profile_id=req.profile_id,
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Lỗi gọi API AI cho cụm nhánh: {exc}")


@router.post("/apply")
def api_apply_suggestion(req: ApplySuggestionRequest):
    ed = "vi50" if req.edition == "vi50" else "vi100"
    conn = get_connection(read_only=False)
    try:
        cur = get_string_detail(conn, req.handle)
        if not cur:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy handle {req.handle}")
        ai_col = "ai_suggest_vi50" if ed == "vi50" else "ai_suggest_vi100"
        final_text = req.text if req.text is not None else cur.get(ai_col, "")
        if not str(final_text).strip():
            raise HTTPException(status_code=400, detail="Không có nội dung gợi ý AI để áp dụng.")

        kwargs = {
            "target_vi50": final_text,
        } if ed == "vi50" else {
            "target_vi100": final_text,
        }
        updated = update_string_translation(
            conn,
            handle=req.handle,
            status="reviewed" if req.approve_as_human else "translated",
            review_state="human_reviewed" if req.approve_as_human else "ai_pending",
            clear_ai_suggest_edition=ed if req.approve_as_human else None,
            author=req.author or "Người dịch",
            action_type="ai_approved_by_human" if req.approve_as_human else "ai_apply_draft",
            **kwargs,
        )
        conn.commit()
    finally:
        conn.close()
    assert updated is not None
    updated["recognized_terms"] = GLOBAL_MATCHER.recognize(updated["source_en"], updated["target_vi100"])
    return updated


@router.post("/dismiss")
def api_dismiss_suggestion(req: DismissSuggestionRequest):
    ed = "vi50" if req.edition == "vi50" else "vi100"
    ai_col = "ai_suggest_vi50" if ed == "vi50" else "ai_suggest_vi100"
    other_col = "ai_suggest_vi100" if ed == "vi50" else "ai_suggest_vi50"
    conn = get_connection(read_only=False)
    try:
        cur = conn.execute(f"SELECT {other_col} AS other_ai, review_state FROM strings WHERE handle = ?", (req.handle,)).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy handle {req.handle}")
        new_rs = cur["review_state"]
        if new_rs == "ai_pending" and not (cur["other_ai"] or "").strip():
            new_rs = "none"
        conn.execute(f"UPDATE strings SET {ai_col} = '', review_state = ? WHERE handle = ?", (new_rs, req.handle))
        conn.commit()
        updated = get_string_detail(conn, req.handle)
    finally:
        conn.close()
    assert updated is not None
    updated["recognized_terms"] = GLOBAL_MATCHER.recognize(updated["source_en"], updated["target_vi100"])
    return updated


@router.post("/batch/preview-count")
def api_batch_preview(req: BatchPreviewRequest):
    conn = get_connection(read_only=True)
    try:
        total, sample = query_batch_targets(conn, req.model_dump(), limit=30)
        return {"total_matched": total, "planned_count": min(total, max(1, min(10000, req.limit))), "sample": sample}
    finally:
        conn.close()


@router.post("/batch/start")
async def api_batch_start(req: BatchStartRequest):
    try:
        return await start_batch_job(
            filters=req.model_dump(exclude={"concurrency", "apply_to_empty", "profile_id"}),
            edition=req.edition,
            concurrency=req.concurrency,
            apply_to_empty=req.apply_to_empty,
            limit=req.limit,
            profile_id=req.profile_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/batch/jobs")
def api_batch_jobs(limit: int = Query(25, ge=1, le=100)):
    return {"items": list_batch_jobs(limit=limit)}


@router.get("/batch/{job_id}")
def api_batch_detail(job_id: str, item_status: str = "", limit: int = Query(80, ge=1, le=300)):
    try:
        return get_batch_job_detail(job_id, item_status=item_status, limit=limit)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))



@router.post("/batch/{job_id}/pause")
def api_batch_pause(job_id: str):
    try:
        return pause_batch_job(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))



@router.post("/batch/{job_id}/resume")
async def api_batch_resume(job_id: str, req: BatchResumeRequest | None = None):
    body = req or BatchResumeRequest()
    try:
        return await resume_batch_job(job_id, concurrency=body.concurrency, retry_errors=body.retry_errors, profile_id=body.profile_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/batch/{job_id}/cancel")
def api_batch_cancel(job_id: str):
    try:
        return cancel_batch_job(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))



@router.post("/batch/{job_id}/apply-all")
def api_batch_apply_all(job_id: str, req: BatchApplyRequest | None = None):
    body = req or BatchApplyRequest()
    try:
        return apply_batch_job_suggestions(job_id, handles=body.handles, overwrite_existing=body.overwrite_existing)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/context-stats")
def api_get_context_stats():
    return get_context_translation_stats()


@router.post("/translate-context")
async def api_translate_context(req: TranslateContextRequest):
    try:
        return await translate_dialog_context(
            dialog_uuid=req.dialog_uuid,
            active_node_uuid=req.active_node_uuid,
            include_nodes=req.include_nodes,
            node_only=req.node_only,
            max_nodes=req.max_nodes,
            force=req.force,
            profile_id=req.profile_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Lỗi gọi API AI dịch ngữ cảnh: {exc}")


@router.post("/translate-context-batch")
async def api_translate_context_batch(req: TranslateContextBatchRequest):
    try:
        return await translate_context_batch(
            act=req.act,
            map_key=req.map_key,
            q=req.q,
            limit=req.limit,
            concurrency=req.concurrency,
            include_nodes=req.include_nodes,
            force=req.force,
            profile_id=req.profile_id,
        )
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Lỗi dịch lô ngữ cảnh AI: {exc}")


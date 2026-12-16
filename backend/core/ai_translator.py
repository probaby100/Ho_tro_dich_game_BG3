import asyncio
import json
import re
import sqlite3
import threading
import time
import unicodedata
from typing import Any

import httpx

from backend.core.ai_settings import (
    DEFAULT_SYSTEM_PROMPT,
    normalize_base_url,
    resolve_credentials,
)
from backend.core.glossary_engine import GLOBAL_MATCHER
from backend.core.qa_validator import _extract_placeholders, _extract_tags, validate_translation
from backend.db.queries import get_meta, get_string_detail, make_batch_id, set_meta, utc_now
from backend.db.schema import get_connection

_USER_AGENT = "BG3VietHoaStudio/1.1"
_THINK_RE = re.compile(r"<think>[\s\S]*?</think>", re.I)
_CODE_FENCE_RE = re.compile(r"^```(?:[a-zA-Z0-9_-]+)?\s*\n([\s\S]*?)\n?```\s*$")

# Optional custom transport hook for offline deterministic testing
_CUSTOM_TRANSPORT: httpx.AsyncBaseTransport | None = None


def set_custom_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    global _CUSTOM_TRANSPORT
    _CUSTOM_TRANSPORT = transport


def _make_async_client(timeout_sec: float = 60.0) -> httpx.AsyncClient:
    kwargs: dict[str, Any] = {
        "timeout": httpx.Timeout(timeout_sec, connect=min(15.0, timeout_sec)),
        "follow_redirects": True,
    }
    if _CUSTOM_TRANSPORT is not None:
        kwargs["transport"] = _CUSTOM_TRANSPORT
    return httpx.AsyncClient(**kwargs)


def _build_headers(api_key: str) -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": _USER_AGENT,
    }
    if (api_key or "").strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    return headers


def _friendly_http_error(status_code: int, body_text: str) -> str:
    detail = ""
    try:
        obj = json.loads(body_text)
        if isinstance(obj, dict):
            err = obj.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("code") or "")
            elif err:
                detail = str(err)
            elif obj.get("message"):
                detail = str(obj["message"])
    except Exception:
        detail = body_text[:240].strip()
    suffix = f" ({detail[:220]})" if detail else ""
    if status_code == 401:
        return f"HTTP 401 — API Key không hợp lệ hoặc đã hết hạn{suffix}."
    if status_code == 403:
        return f"HTTP 403 — Bị từ chối truy cập (kiểm tra API Key / quyền model / tường lửa gateway){suffix}."
    if status_code == 404:
        return f"HTTP 404 — Không tìm thấy endpoint hoặc model trên gateway{suffix}."
    if status_code == 429:
        return f"HTTP 429 — Vượt giới hạn tốc độ (rate limit) hoặc hết hạn mức/số dư{suffix}."
    if status_code >= 500:
        return f"HTTP {status_code} — Lỗi máy chủ phía cổng API{suffix}."
    return f"HTTP {status_code}{suffix}."


# ── Session & Cumulative Token Ledger ──────────────────────────────────────────

_TOKEN_LOCK = threading.Lock()
_TOKEN_SESSION: dict[str, Any] = {
    "session_started_at": utc_now(),
    "request_count": 0,
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0,
    "by_model": {},
}


def _normalize_usage(usage: dict | None) -> dict[str, int]:
    u = usage if isinstance(usage, dict) else {}
    pt = int(u.get("prompt_tokens") or u.get("input_tokens") or 0)
    ct = int(u.get("completion_tokens") or u.get("output_tokens") or 0)
    tt = int(u.get("total_tokens") or (pt + ct))
    return {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": tt}


def record_token_usage(model_name: str, usage: dict | None, conn: sqlite3.Connection | None = None, persist: bool = True) -> dict[str, int]:
    u = _normalize_usage(usage)
    mkey = (model_name or "unknown").strip() or "unknown"
    with _TOKEN_LOCK:
        _TOKEN_SESSION["request_count"] += 1
        _TOKEN_SESSION["prompt_tokens"] += u["prompt_tokens"]
        _TOKEN_SESSION["completion_tokens"] += u["completion_tokens"]
        _TOKEN_SESSION["total_tokens"] += u["total_tokens"]
        bm = _TOKEN_SESSION["by_model"].setdefault(
            mkey, {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        )
        bm["requests"] += 1
        bm["prompt_tokens"] += u["prompt_tokens"]
        bm["completion_tokens"] += u["completion_tokens"]
        bm["total_tokens"] += u["total_tokens"]

    if persist:
        own_conn = conn is None
        c = get_connection() if own_conn else conn
        try:
            assert c is not None
            for mk, delta in (
                ("ai_cum_requests", 1),
                ("ai_cum_prompt_tokens", u["prompt_tokens"]),
                ("ai_cum_completion_tokens", u["completion_tokens"]),
                ("ai_cum_total_tokens", u["total_tokens"]),
            ):
                prev = int(get_meta(c, mk, "0") or "0")
                set_meta(c, mk, str(prev + delta))
            if own_conn:
                c.commit()
        finally:
            if own_conn and c is not None:
                c.close()
    return u


def get_token_stats(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    with _TOKEN_LOCK:
        sess = {
            "session_started_at": _TOKEN_SESSION["session_started_at"],
            "request_count": _TOKEN_SESSION["request_count"],
            "prompt_tokens": _TOKEN_SESSION["prompt_tokens"],
            "completion_tokens": _TOKEN_SESSION["completion_tokens"],
            "total_tokens": _TOKEN_SESSION["total_tokens"],
            "by_model": [
                {"model": k, **v}
                for k, v in sorted(_TOKEN_SESSION["by_model"].items(), key=lambda x: -x[1]["total_tokens"])
            ],
        }
    own_conn = conn is None
    c = get_connection(read_only=True) if own_conn else conn
    try:
        assert c is not None
        cum = {
            "request_count": int(get_meta(c, "ai_cum_requests", "0") or "0"),
            "prompt_tokens": int(get_meta(c, "ai_cum_prompt_tokens", "0") or "0"),
            "completion_tokens": int(get_meta(c, "ai_cum_completion_tokens", "0") or "0"),
            "total_tokens": int(get_meta(c, "ai_cum_total_tokens", "0") or "0"),
        }
    except Exception:
        cum = {"request_count": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    finally:
        if own_conn and c is not None:
            c.close()
    return {"session": sess, "cumulative": cum}


def reset_session_tokens() -> dict[str, Any]:
    with _TOKEN_LOCK:
        _TOKEN_SESSION.update({
            "session_started_at": utc_now(),
            "request_count": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "by_model": {},
        })
    return get_token_stats()


# ── OpenAI-Compatible Endpoint Calls ───────────────────────────────────────────

def clean_ai_translation_output(raw: str, source_en: str) -> str:
    txt = _THINK_RE.sub("", raw or "").strip()
    fm = _CODE_FENCE_RE.match(txt)
    if fm:
        txt = fm.group(1).strip()
    src_s = (source_en or "").strip()
    if len(txt) >= 2 and txt[0] == '"' and txt[-1] == '"' and not (src_s.startswith('"') and src_s.endswith('"')):
        txt = txt[1:-1].strip()
    txt = re.sub(r"^(?:Bản dịch|Dịch|Tiếng Việt)\s*:\s*", "", txt, flags=re.I).strip()
    return unicodedata.normalize("NFC", txt)


async def fetch_remote_models(base_url: str, api_key: str, timeout_sec: float = 20.0) -> dict[str, Any]:
    nb = normalize_base_url(base_url)
    if not nb:
        return {"ok": False, "models": [], "count": 0, "error": "Chưa nhập Base URL của cổng API."}
    url = f"{nb}/models"
    try:
        async with _make_async_client(timeout_sec) as client:
            resp = await client.get(url, headers=_build_headers(api_key))
        if resp.status_code >= 400:
            return {"ok": False, "models": [], "count": 0, "error": _friendly_http_error(resp.status_code, resp.text)}
        data = resp.json()
        raw_list: list = []
        if isinstance(data, dict):
            if isinstance(data.get("data"), list):
                raw_list = data["data"]
            elif isinstance(data.get("models"), list):
                raw_list = data["models"]
        elif isinstance(data, list):
            raw_list = data
        models: list[str] = []
        for item in raw_list:
            if isinstance(item, str) and item.strip():
                models.append(item.strip())
            elif isinstance(item, dict):
                mid = str(item.get("id") or item.get("name") or item.get("model") or "").strip()
                if mid:
                    models.append(mid)
        models = sorted(set(models))
        return {"ok": True, "models": models, "count": len(models), "error": ""}
    except httpx.TimeoutException:
        return {"ok": False, "models": [], "count": 0, "error": f"Hết thời gian chờ khi gọi GET {url}."}
    except Exception as exc:
        return {"ok": False, "models": [], "count": 0, "error": f"Không thể kết nối tới {url}: {exc}"}


async def call_chat_completions(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float = 0.3,
    max_tokens: int = 1024,
    timeout_sec: float = 60.0,
) -> dict[str, Any]:
    nb = normalize_base_url(base_url)
    if not nb:
        raise ValueError("Chưa cấu hình Base URL trong Cài đặt AI.")
    if not (model or "").strip():
        raise ValueError("Chưa chọn hoặc nhập tên Model trong Cài đặt AI.")
    url = f"{nb}/chat/completions"
    payload = {
        "model": model.strip(),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    t0 = time.perf_counter()
    async with _make_async_client(timeout_sec) as client:
        resp = await client.post(url, headers=_build_headers(api_key), json=payload)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    if resp.status_code >= 400:
        raise RuntimeError(_friendly_http_error(resp.status_code, resp.text))
    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("API trả về thành công nhưng không có trường choices[0].message.content.")
    msg = choices[0].get("message") or {}
    content = str(msg.get("content") or choices[0].get("text") or "")
    usage = _normalize_usage(data.get("usage"))
    model_ret = str(data.get("model") or model).strip()
    return {"content": content, "usage": usage, "model": model_ret, "latency_ms": latency_ms}


async def test_ai_connection(base_url: str, api_key: str, model: str, timeout_sec: float = 30.0) -> dict[str, Any]:
    try:
        res = await call_chat_completions(
            base_url=base_url,
            api_key=api_key,
            model=model,
            messages=[
                {"role": "system", "content": "Bạn là trợ lý dịch game Baldur's Gate 3. Chỉ trả lời bản dịch ngắn gọn."},
                {"role": "user", "content": "Dịch sang tiếng Việt tự nhiên: Praise the Absolute!"},
            ],
            temperature=0.2,
            max_tokens=64,
            timeout_sec=timeout_sec,
        )
        record_token_usage(res["model"], res["usage"], persist=True)
        reply = clean_ai_translation_output(res["content"], "Praise the Absolute!")
        return {
            "ok": True,
            "latency_ms": res["latency_ms"],
            "model_returned": res["model"],
            "sample_reply": reply,
            "usage": res["usage"],
            "error": "",
        }
    except Exception as exc:
        return {
            "ok": False,
            "latency_ms": 0,
            "model_returned": model,
            "sample_reply": "",
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "error": str(exc),
        }


# ── Context Extraction & Prompt Assembly (Sync SQLite, Closed Before Await) ───

def _ensure_glossary_loaded(conn: sqlite3.Connection) -> None:
    if not GLOBAL_MATCHER._terms:
        GLOBAL_MATCHER.reload_from_db(conn)


def _gender_vi(g: str) -> str:
    gl = (g or "").lower()
    if gl == "male":
        return "Nam"
    if gl == "female":
        return "Nữ"
    return "Trung tính / Không rõ"


def _resolve_node_speaker(speakers_by_uuid: dict[str, dict], speakers_by_slot: dict[int, dict], uuid_val: str | None, slot: int) -> dict:
    if slot == -666 or uuid_val == "narrator":
        return {"name": "Người Dẫn Truyện (Narrator)", "name_en": "Narrator", "gender": "Female", "race": "Dẫn chuyện"}
    if uuid_val == "player":
        return {"name": "Người chơi (Bạn)", "name_en": "Player", "gender": "Neutral", "race": "Tav / Origin"}
    sp = (uuid_val and speakers_by_uuid.get(uuid_val)) or speakers_by_slot.get(slot)
    if sp:
        return {
            "name": sp.get("name_vi") or sp.get("name_en") or f"Nhân vật #{slot}",
            "name_en": sp.get("name_en") or "",
            "gender": sp.get("gender") or "Neutral",
            "race": sp.get("race") or "",
        }
    return {"name": f"Nhân vật #{slot}" if slot >= 0 else "Hệ thống", "name_en": "", "gender": "Neutral", "race": ""}


def build_translation_payload_sync(
    conn: sqlite3.Connection,
    handle: str,
    edition: str = "vi100",
    dialog_uuid: str | None = None,
    node_uuid: str | None = None,
    history_node_ids: list[str] | None = None,
    custom_system_prompt: str = "",
) -> dict[str, Any]:
    """Read full dialog context + thuvien.json glossary matches synchronously from SQLite."""
    _ensure_glossary_loaded(conn)
    srow = conn.execute("SELECT * FROM strings WHERE handle = ?", (handle,)).fetchone()
    if not srow:
        raise KeyError(f"Không tìm thấy handle {handle}")

    ed = "vi50" if edition == "vi50" else "vi100"
    source_en = srow["source_en"] or ""
    dlg_id = (dialog_uuid or "").strip() or (srow["primary_dialog_uuid"] or "")
    nd_id = (node_uuid or "").strip() or (srow["primary_node_uuid"] or "")

    speaker_info = {"name": srow["speaker_name"] or "Hệ thống / UI", "name_en": srow["speaker_name"] or "", "gender": "Neutral", "race": ""}
    listener_info = {"name": "Người chơi (Bạn)", "name_en": "Player", "gender": "Neutral", "race": ""}
    scene_meta = {
        "dialog_name": "",
        "act": srow["act"] or "System/Global",
        "area_name": srow["area_name"] or "",
        "synopsis": "",
        "how_to_trigger": "",
        "constructor": "",
        "emotion": "",
        "attitude": "",
        "node_context": "",
        "approvals": [],
        "flags_hint": [],
    }
    prev_lines: list[dict[str, str]] = []
    next_lines: list[dict[str, str]] = []

    if dlg_id:
        drow = conn.execute("SELECT * FROM dialogs WHERE dialog_uuid = ?", (dlg_id,)).fetchone()
        if drow:
            scene_meta["dialog_name"] = drow["name"]
            scene_meta["act"] = drow["act"] or scene_meta["act"]
            scene_meta["area_name"] = drow["area_name_vi"] or scene_meta["area_name"]
            scene_meta["synopsis"] = (drow["synopsis"] or "")[:700]
            scene_meta["how_to_trigger"] = (drow["how_to_trigger"] or "")[:300]

            spks = json.loads(drow["speakers_json"] or "[]")
            spk_by_uuid = {s.get("uuid"): s for s in spks if s.get("uuid")}
            spk_by_slot = {int(s.get("slot", -999)): s for s in spks}

            nrows = conn.execute(
                """
                SELECT node_uuid, constructor, speaker_slot, speaker_uuid, listener_uuid,
                       emotion, attitude, node_context, jump_target_uuid, source_node_uuid,
                       approval_deltas_json, check_flags_json, set_flags_json, tagged_texts_json
                FROM dialog_nodes WHERE dialog_uuid = ?
                """,
                (dlg_id,),
            ).fetchall()
            nodes = {r["node_uuid"]: r for r in nrows}
            if nd_id not in nodes:
                # Find first node referencing this handle
                for r in nrows:
                    if handle in (r["tagged_texts_json"] or ""):
                        nd_id = r["node_uuid"]
                        break

            erows = conn.execute(
                "SELECT parent_uuid, child_uuid FROM dialog_edges WHERE dialog_uuid = ? ORDER BY parent_uuid, ord",
                (dlg_id,),
            ).fetchall()
            parents_map: dict[str, list[str]] = {}
            children_map: dict[str, list[str]] = {}
            for e in erows:
                parents_map.setdefault(e["child_uuid"], []).append(e["parent_uuid"])
                children_map.setdefault(e["parent_uuid"], []).append(e["child_uuid"])

            def _resolve_node_handle(nid: str) -> tuple[sqlite3.Row | None, str]:
                nr = nodes.get(nid)
                if not nr:
                    return None, ""
                if nr["constructor"] == "Alias" and nr["source_node_uuid"] in nodes:
                    nr = nodes[nr["source_node_uuid"]]
                elif nr["constructor"] == "Jump" and nr["jump_target_uuid"] in nodes:
                    nr = nodes[nr["jump_target_uuid"]]
                tts = json.loads(nr["tagged_texts_json"] or "[]")
                return nr, (tts[0].get("handle", "") if tts else "")

            cur_nr = nodes.get(nd_id)
            if cur_nr:
                speaker_info = _resolve_node_speaker(spk_by_uuid, spk_by_slot, cur_nr["speaker_uuid"], int(cur_nr["speaker_slot"]))
                listener_info = _resolve_node_speaker(spk_by_uuid, spk_by_slot, cur_nr["listener_uuid"], -1)
                scene_meta["constructor"] = cur_nr["constructor"]
                scene_meta["emotion"] = cur_nr["emotion"] or ""
                scene_meta["attitude"] = cur_nr["attitude"] or ""
                scene_meta["node_context"] = (cur_nr["node_context"] or "")[:400]
                scene_meta["approvals"] = [
                    f"{a['companion']} {a['delta']:+d}" for a in json.loads(cur_nr["approval_deltas_json"] or "[]")
                ]
                cf = [f.get("name", "") for f in json.loads(cur_nr["check_flags_json"] or "[]")[:3] if f.get("name")]
                sf = [f.get("name", "") for f in json.loads(cur_nr["set_flags_json"] or "[]")[:3] if f.get("name")]
                scene_meta["flags_hint"] = cf + [f"SET:{x}" for x in sf]

            # Gather up to 3 preceding nodes
            prev_nids: list[str] = []
            if history_node_ids:
                cleaned_hist = [x for x in history_node_ids if x != nd_id and x in nodes]
                for nid in reversed(cleaned_hist):
                    if nid not in prev_nids:
                        _, h_tmp = _resolve_node_handle(nid)
                        if h_tmp:
                            prev_nids.append(nid)
                    if len(prev_nids) >= 3:
                        break
                prev_nids.reverse()
            if not prev_nids and nd_id:
                queue = list(parents_map.get(nd_id, []))
                visited = {nd_id}
                while queue and len(prev_nids) < 3 and len(visited) < 20:
                    pid = queue.pop(0)
                    if pid in visited:
                        continue
                    visited.add(pid)
                    _, h_tmp = _resolve_node_handle(pid)
                    if h_tmp:
                        prev_nids.append(pid)
                    queue.extend(parents_map.get(pid, []))
                prev_nids.reverse()

            # Gather up to 3 following nodes
            next_nids: list[str] = []
            if nd_id:
                queue = list(children_map.get(nd_id, []))
                visited = {nd_id}
                while queue and len(next_nids) < 3 and len(visited) < 20:
                    cid = queue.pop(0)
                    if cid in visited:
                        continue
                    visited.add(cid)
                    nr_res, h_tmp = _resolve_node_handle(cid)
                    if h_tmp and h_tmp != handle:
                        next_nids.append(cid)
                    elif nr_res and nr_res["node_uuid"] not in visited:
                        queue.extend(children_map.get(nr_res["node_uuid"], []))
                    queue.extend(children_map.get(cid, []))

            # Batch-fetch strings for neighboring nodes
            nbr_handles: set[str] = set()
            for nid in prev_nids + next_nids:
                _, h_tmp = _resolve_node_handle(nid)
                if h_tmp:
                    nbr_handles.add(h_tmp)
            nbr_map: dict[str, sqlite3.Row] = {}
            if nbr_handles:
                hl = list(nbr_handles)
                for sr in conn.execute(
                    f"SELECT handle, source_en, target_vi100, target_vi50 FROM strings WHERE handle IN ({','.join('?' * len(hl))})",
                    hl,
                ).fetchall():
                    nbr_map[sr["handle"]] = sr

            vi_col = "target_vi50" if ed == "vi50" else "target_vi100"
            for nid in prev_nids:
                nr_res, h_tmp = _resolve_node_handle(nid)
                sr = nbr_map.get(h_tmp)
                if nr_res and sr:
                    sp = _resolve_node_speaker(spk_by_uuid, spk_by_slot, nr_res["speaker_uuid"], int(nr_res["speaker_slot"]))
                    prev_lines.append({"speaker": sp["name"], "en": sr["source_en"], "vi": sr[vi_col] or sr["target_vi100"] or ""})
            for nid in next_nids:
                nr_res, h_tmp = _resolve_node_handle(nid)
                sr = nbr_map.get(h_tmp)
                if nr_res and sr:
                    sp = _resolve_node_speaker(spk_by_uuid, spk_by_slot, nr_res["speaker_uuid"], int(nr_res["speaker_slot"]))
                    next_lines.append({"speaker": sp["name"], "en": sr["source_en"], "vi": sr[vi_col] or sr["target_vi100"] or ""})

    # Mandatory thuvien.json glossary scan (source text + speaker/listener names)
    matched_raw = GLOBAL_MATCHER.recognize(source_en)
    seen_terms: set[str] = set()
    glossary_entries: list[dict[str, Any]] = []
    for m in matched_raw:
        k = m["term_en"].lower()
        if k in seen_terms:
            continue
        seen_terms.add(k)
        glossary_entries.append(m)

    for nm in (speaker_info.get("name_en", ""), listener_info.get("name_en", "")):
        if nm and nm.lower() not in ("player", "narrator", ""):
            t = GLOBAL_MATCHER._lookup.get(nm.lower())
            if t and t["term_en"].lower() not in seen_terms:
                seen_terms.add(t["term_en"].lower())
                glossary_entries.append({
                    "term_en": t["term_en"],
                    "translation_vi": t["translation_vi"],
                    "translation_vi50": t["translation_vi50"],
                    "pronoun_rule": t["pronoun_rule"],
                    "friendly_vi": t["friendly_vi"],
                    "hostile_vi": t["hostile_vi"],
                    "category": t["category"],
                    "deprecated_vi": t.get("deprecated_vi", []),
                })

    # Enrich deprecated_vi from matcher lookup if missing
    glossary_lines: list[str] = []
    for g in glossary_entries[:25]:
        full_t = GLOBAL_MATCHER._lookup.get(g["term_en"].lower(), {})
        deps = full_t.get("deprecated_vi") or g.get("deprecated_vi") or []
        if ed == "vi50":
            target_label = g.get("translation_vi50") or f"(giữ tiếng Anh '{g['term_en']}' nếu là danh từ riêng/thuật ngữ D&D)"
        else:
            target_label = g["translation_vi"]
        extras = []
        if g.get("pronoun_rule"):
            extras.append(f"Xưng hô: {g['pronoun_rule']}")
        if g.get("friendly_vi"):
            extras.append(f"Thân thiện: {g['friendly_vi']}")
        if g.get("hostile_vi"):
            extras.append(f"Thù địch: {g['hostile_vi']}")
        if deps:
            extras.append(f"TRÁNH dùng: {', '.join(str(x) for x in deps[:4])}")
        ex_str = f" [{'; '.join(extras)}]" if extras else ""
        glossary_lines.append(f'- "{g["term_en"]}" => "{target_label}"{ex_str}')

    # Enumerate exact tags & placeholders required in output
    req_tags = list(_extract_tags(source_en).elements())
    req_phs = list(_extract_placeholders(source_en).elements())
    newline_cnt = source_en.count("\n")

    edition_rule = (
        "CHẾ ĐỘ BẢN 100 (Việt hóa 100%): Dịch toàn bộ sang tiếng Việt theo bảng thuật ngữ bên dưới; KHÔNG chèn chú thích tiếng Anh trong ngoặc đơn (Term) trừ trường hợp chơi chữ có chủ ý."
        if ed == "vi100"
        else "CHẾ ĐỘ BẢN 50 (Giữ thuật ngữ gốc): Giữ nguyên tiếng Anh cho tên riêng, địa danh, vật phẩm, phép thuật, lớp nhân vật và thuật ngữ cơ chế D&D (KHÔNG lặp song ngữ như 'Đá Netherstone' hay 'Tháp Moonrise Towers'); dịch tự nhiên toàn bộ lời thoại đời thường sang tiếng Việt."
    )

    sys_parts = [
        (custom_system_prompt or DEFAULT_SYSTEM_PROMPT).strip(),
        "",
        "RÀNG BUỘC KỸ THUẬT BẮT BUỘC (KHÔNG ĐƯỢC VI PHẠM):",
        f"- {edition_rule}",
        "- GIỮ NGUYÊN 100% từng ký tự mọi thẻ định dạng BG3 (<LSTag ...>, </LSTag>, <br>, <i>, <b>), mọi biến chèn ([1], [2], [GEN_...], %s, {0}) và ký tự xuống dòng.",
        "- TUYỆT ĐỐI KHÔNG tự thêm/bớt/dịch tên thẻ hay thuộc tính bên trong <LSTag ...>.",
        "- CHỈ trả về duy nhất câu tiếng Việt đã dịch. KHÔNG giải thích, KHÔNG ghi tiền tố 'Bản dịch:', KHÔNG bọc trong markdown.",
    ]
    if glossary_lines:
        sys_parts.append("")
        sys_parts.append("BẢNG THUẬT NGỮ BẮT BUỘC TỪ THUVIEN.JSON (phải tuân thủ nhất quán 100%):")
        sys_parts.extend(glossary_lines)

    user_parts = ["=== NGỮ CẢNH CÂU THOẠI BG3 ==="]
    if scene_meta["dialog_name"]:
        user_parts.append(f"- Cảnh hội thoại: {scene_meta['dialog_name']} ({scene_meta['act']} — {scene_meta['area_name']})")
    else:
        user_parts.append(f"- Nhóm dữ liệu: {srow['category_bucket']} ({scene_meta['act']})")
    user_parts.append(
        f"- Người nói (Speaker): {speaker_info['name']} | Giới tính: {_gender_vi(speaker_info['gender'])}"
        + (f" | Chủng tộc: {speaker_info['race']}" if speaker_info.get("race") else "")
    )
    user_parts.append(
        f"- Người nghe (Listener): {listener_info['name']} | Giới tính: {_gender_vi(listener_info['gender'])}"
        + (f" | Chủng tộc: {listener_info['race']}" if listener_info.get("race") else "")
    )
    if scene_meta["constructor"]:
        user_parts.append(f"- Loại nút (Node): {scene_meta['constructor']}")
    if scene_meta["emotion"] and scene_meta["emotion"] != "Default":
        user_parts.append(f"- Cảm xúc (Emotion): {scene_meta['emotion']}")
    if scene_meta["attitude"] and scene_meta["attitude"] != "Default":
        user_parts.append(f"- Thái độ (Attitude): {scene_meta['attitude']}")
    if scene_meta["synopsis"]:
        user_parts.append(f"- Tóm tắt cảnh (Synopsis): {scene_meta['synopsis']}")
    if scene_meta["node_context"]:
        user_parts.append(f"- Chỉ dẫn đạo diễn Larian: {scene_meta['node_context']}")
    if scene_meta["approvals"]:
        user_parts.append(f"- Biến động tình cảm (Approval): {', '.join(scene_meta['approvals'])}")

    if prev_lines:
        user_parts.append("")
        user_parts.append("=== CÁC CÂU THOẠI LIỀN TRƯỚC (Giữ nhất quán xưng hô!) ===")
        for i, pl in enumerate(prev_lines, 1):
            vi_note = f' | VI: "{pl["vi"]}"' if pl["vi"] else ""
            user_parts.append(f'{i}. [{pl["speaker"]}] EN: "{pl["en"]}"{vi_note}')

    if next_lines:
        user_parts.append("")
        user_parts.append("=== CÁC CÂU THOẠI / PHẢN HỒI LIỀN SAU ===")
        for i, nl in enumerate(next_lines, 1):
            user_parts.append(f'{i}. [{nl["speaker"]}] EN: "{nl["en"]}"')

    if req_tags or req_phs or newline_cnt > 0:
        user_parts.append("")
        user_parts.append("=== THẺ & BIẾN PHẢI GIỮ NGUYÊN TRONG KẾT QUẢ ===")
        if req_tags:
            user_parts.append(f"- Thẻ XML/HTML: {', '.join(repr(t) for t in req_tags)}")
        if req_phs:
            user_parts.append(f"- Biến chèn: {', '.join(repr(p) for p in req_phs)}")
        if newline_cnt > 0:
            user_parts.append(f"- Số lần xuống dòng (\\n): {newline_cnt}")

    user_parts.extend([
        "",
        f"=== CÂU GỐC TIẾNG ANH CẦN DỊCH (Handle: {handle}) ===",
        source_en,
    ])

    messages = [
        {"role": "system", "content": "\n".join(sys_parts)},
        {"role": "user", "content": "\n".join(user_parts)},
    ]
    return {
        "handle": handle,
        "edition": ed,
        "source_en": source_en,
        "string_type": srow["string_type"],
        "version": int(srow["version"]),
        "messages": messages,
        "matched_terms": [
            {"term_en": g["term_en"], "translation_vi": g["translation_vi"], "pronoun_rule": g.get("pronoun_rule", "")}
            for g in glossary_entries[:25]
        ],
        "context_preview": {
            "speaker": speaker_info,
            "listener": listener_info,
            "dialog_name": scene_meta["dialog_name"],
            "emotion": scene_meta["emotion"],
            "synopsis": scene_meta["synopsis"][:200],
            "prev_count": len(prev_lines),
            "next_count": len(next_lines),
            "glossary_count": len(glossary_entries[:25]),
            "required_tags": req_tags,
            "required_placeholders": req_phs,
        },
    }


def _persist_suggestion_sync(
    conn: sqlite3.Connection,
    handle: str,
    edition: str,
    suggested_text: str,
    model_name: str,
    apply_to_empty: bool = False,
) -> tuple[bool, dict | None]:
    """Save AI suggestion non-destructively into ai_suggest_*; optionally fill ONLY empty target_vi* if apply_to_empty=True."""
    cur = conn.execute(
        "SELECT target_vi100, target_vi50, status, review_state, primary_dialog_uuid FROM strings WHERE handle = ?",
        (handle,),
    ).fetchone()
    if not cur:
        return False, None
    now = utc_now()
    ed = "vi50" if edition == "vi50" else "vi100"
    ai_col = "ai_suggest_vi50" if ed == "vi50" else "ai_suggest_vi100"
    tgt_col = "target_vi50" if ed == "vi50" else "target_vi100"
    norm_txt = unicodedata.normalize("NFC", suggested_text)

    applied_empty = False
    if apply_to_empty and not (cur[tgt_col] or "").strip() and norm_txt.strip():
        conn.execute(
            "INSERT INTO string_history(handle, edition, old_text, new_text, author, action_type, batch_id, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (handle, ed, "", norm_txt, f"AI ({model_name})", "ai_batch_draft", "", now),
        )
        new_status = "translated" if (ed == "vi100" or cur["status"] == "untranslated") else cur["status"]
        conn.execute(
            f"""
            UPDATE strings
            SET {tgt_col} = ?, {ai_col} = ?, ai_suggest_model = ?, ai_suggest_at = ?,
                review_state = 'ai_pending', status = ?, updated_by = ?, updated_at = ?
            WHERE handle = ?
            """,
            (norm_txt, norm_txt, model_name, now, new_status, f"AI ({model_name})", now, handle),
        )
        if ed == "vi100" and cur["primary_dialog_uuid"]:
            conn.execute(
                "UPDATE dialogs SET translated_count = MAX(0, MIN(line_count, translated_count + 1)) WHERE dialog_uuid = ?",
                (cur["primary_dialog_uuid"],),
            )
        applied_empty = True
    else:
        conn.execute(
            f"""
            UPDATE strings
            SET {ai_col} = ?, ai_suggest_model = ?, ai_suggest_at = ?,
                review_state = CASE WHEN review_state = 'none' THEN 'ai_pending' ELSE review_state END
            WHERE handle = ?
            """,
            (norm_txt, model_name, now, handle),
        )
    return applied_empty, get_string_detail(conn, handle)


async def suggest_single_handle(
    handle: str,
    edition: str = "vi100",
    dialog_uuid: str | None = None,
    node_uuid: str | None = None,
    history_node_ids: list[str] | None = None,
    profile_id: str = "",
) -> dict[str, Any]:
    creds = resolve_credentials(profile_id=profile_id)
    if not creds["base_url"]:
        raise ValueError("Chưa cấu hình Base URL trong Cài đặt AI.")
    if not creds["model"]:
        raise ValueError("Chưa chọn Model trong Cài đặt AI.")

    # Step 1: Read context & close DB BEFORE awaiting network
    conn = get_connection(read_only=False)
    try:
        ctx = build_translation_payload_sync(
            conn,
            handle=handle,
            edition=edition,
            dialog_uuid=dialog_uuid,
            node_uuid=node_uuid,
            history_node_ids=history_node_ids,
            custom_system_prompt=creds["system_prompt"],
        )
    finally:
        conn.close()

    # Step 2: Async OpenAI-compatible HTTP call
    res = await call_chat_completions(
        base_url=creds["base_url"],
        api_key=creds["api_key"],
        model=creds["model"],
        messages=ctx["messages"],
        temperature=creds["temperature"],
        max_tokens=creds["max_tokens"],
        timeout_sec=creds["timeout_sec"],
    )
    suggested = clean_ai_translation_output(res["content"], ctx["source_en"])
    qa = validate_translation(ctx["source_en"], suggested, handle, ctx["string_type"], ctx["version"])

    # Step 3: Brief DB commit (NEVER overwrites target_vi100/target_vi50)
    conn = get_connection(read_only=False)
    try:
        _, updated_item = _persist_suggestion_sync(conn, handle, edition, suggested, res["model"], apply_to_empty=False)
        usage = record_token_usage(res["model"], res["usage"], conn=conn, persist=True)
        conn.commit()
    finally:
        conn.close()

    return {
        "handle": handle,
        "edition": ctx["edition"],
        "suggested_text": suggested,
        "qa": qa,
        "matched_terms": ctx["matched_terms"],
        "context_preview": ctx["context_preview"],
        "model": res["model"],
        "latency_ms": res["latency_ms"],
        "usage": usage,
        "string_item": updated_item,
    }


async def suggest_dialog_branch(
    dialog_uuid: str,
    active_node_uuid: str,
    node_uuids: list[str] | None = None,
    history_node_ids: list[str] | None = None,
    edition: str = "vi100",
    max_nodes: int = 12,
    profile_id: str = "",
) -> dict[str, Any]:
    creds = resolve_credentials(profile_id=profile_id)
    max_n = max(1, min(20, int(max_nodes)))

    # Resolve unique (handle, node_uuid) pairs synchronously
    conn = get_connection(read_only=False)
    try:
        nrows = {
            r["node_uuid"]: r
            for r in conn.execute(
                "SELECT node_uuid, constructor, source_node_uuid, jump_target_uuid, tagged_texts_json FROM dialog_nodes WHERE dialog_uuid = ?",
                (dialog_uuid,),
            ).fetchall()
        }
        erows = conn.execute(
            "SELECT parent_uuid, child_uuid FROM dialog_edges WHERE dialog_uuid = ? ORDER BY parent_uuid, ord",
            (dialog_uuid,),
        ).fetchall()
        children_map: dict[str, list[str]] = {}
        for e in erows:
            children_map.setdefault(e["parent_uuid"], []).append(e["child_uuid"])

        target_nids: list[str] = [active_node_uuid]
        if node_uuids:
            target_nids.extend(node_uuids)
        else:
            target_nids.extend(children_map.get(active_node_uuid, []))

        seen_h: set[str] = set()
        work: list[tuple[str, str]] = []
        for nid in target_nids:
            nr = nrows.get(nid)
            if not nr:
                continue
            if nr["constructor"] == "Alias" and nr["source_node_uuid"] in nrows:
                nr = nrows[nr["source_node_uuid"]]
            elif nr["constructor"] == "Jump" and nr["jump_target_uuid"] in nrows:
                nr = nrows[nr["jump_target_uuid"]]
            tts = json.loads(nr["tagged_texts_json"] or "[]")
            if not tts:
                continue
            h = tts[0].get("handle", "")
            if h and h not in seen_h:
                seen_h.add(h)
                work.append((h, nid))
            if len(work) >= max_n:
                break

        payloads = [
            build_translation_payload_sync(
                conn,
                handle=h,
                edition=edition,
                dialog_uuid=dialog_uuid,
                node_uuid=nid,
                history_node_ids=history_node_ids,
                custom_system_prompt=creds["system_prompt"],
            )
            for h, nid in work
        ]
    finally:
        conn.close()

    if not payloads:
        return {"total": 0, "succeeded": 0, "items": [], "usage_sum": _normalize_usage(None), "updated_strings": {}}

    sem = asyncio.Semaphore(max(1, min(6, int(creds.get("concurrency_default", 4)))))
    db_lock = asyncio.Lock()
    results: list[dict[str, Any]] = []
    updated_strings: dict[str, dict] = {}
    usage_sum = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    succeeded = 0

    async def _run_one(ctx: dict[str, Any]) -> None:
        nonlocal succeeded
        h = ctx["handle"]
        async with sem:
            try:
                res = await call_chat_completions(
                    base_url=creds["base_url"],
                    api_key=creds["api_key"],
                    model=creds["model"],
                    messages=ctx["messages"],
                    temperature=creds["temperature"],
                    max_tokens=creds["max_tokens"],
                    timeout_sec=creds["timeout_sec"],
                )
                suggested = clean_ai_translation_output(res["content"], ctx["source_en"])
                qa = validate_translation(ctx["source_en"], suggested, h, ctx["string_type"], ctx["version"])
                async with db_lock:
                    c = get_connection(read_only=False)
                    try:
                        _, item = _persist_suggestion_sync(c, h, edition, suggested, res["model"], apply_to_empty=False)
                        u = record_token_usage(res["model"], res["usage"], conn=c, persist=True)
                        c.commit()
                    finally:
                        c.close()
                if item:
                    updated_strings[h] = item
                usage_sum["prompt_tokens"] += u["prompt_tokens"]
                usage_sum["completion_tokens"] += u["completion_tokens"]
                usage_sum["total_tokens"] += u["total_tokens"]
                succeeded += 1
                results.append({"handle": h, "ok": True, "suggested_text": suggested, "qa": qa, "usage": u, "error": ""})
            except Exception as exc:
                results.append({"handle": h, "ok": False, "suggested_text": "", "qa": None, "usage": _normalize_usage(None), "error": str(exc)})

    await asyncio.gather(*(_run_one(p) for p in payloads))
    return {
        "total": len(payloads),
        "succeeded": succeeded,
        "items": results,
        "usage_sum": usage_sum,
        "updated_strings": updated_strings,
    }


# ── Background Resumable Batch Suggest Worker ─────────────────────────────────

class _BatchControl:
    def __init__(self) -> None:
        self.stop_event = asyncio.Event()
        self.mode: str = ""  # "pause" | "cancel"
        self.task: asyncio.Task | None = None


_ACTIVE_BATCHES: dict[str, _BatchControl] = {}
_BATCH_DB_WRITE_LOCK = threading.Lock()


def mark_interrupted_jobs_paused() -> None:
    """On server startup, convert any lingering 'running' batch jobs to 'paused' so they can resume from SQLite checkpoint."""
    conn = get_connection(read_only=False)
    try:
        conn.execute("UPDATE ai_batch_jobs SET status = 'paused', updated_at = ? WHERE status = 'running'", (utc_now(),))
        conn.commit()
    except Exception:
        pass
    finally:
        conn.close()


def query_batch_targets(conn: sqlite3.Connection, filters: dict[str, Any], limit: int = 100) -> tuple[int, list[dict[str, Any]]]:
    explicit_handles = filters.get("handles") or []
    ed = "vi50" if filters.get("edition") == "vi50" else "vi100"
    tgt_col = "target_vi50" if ed == "vi50" else "target_vi100"
    ai_col = "ai_suggest_vi50" if ed == "vi50" else "ai_suggest_vi100"
    lim = max(1, min(10000, int(limit or 100)))

    if explicit_handles:
        uniq = list(dict.fromkeys(str(h).strip() for h in explicit_handles if str(h).strip()))[:lim]
        rows = []
        for i in range(0, len(uniq), 400):
            ch = uniq[i : i + 400]
            rows.extend(
                conn.execute(
                    f"""
                    SELECT s.handle, s.source_en, s.{tgt_col} AS cur_vi, s.{ai_col} AS ai_vi,
                           s.speaker_name, s.act, s.map_key, s.category_bucket, s.review_state
                    FROM strings s WHERE s.handle IN ({','.join('?' * len(ch))})
                    """,
                    ch,
                ).fetchall()
            )
        by_h = {r["handle"]: dict(r) for r in rows}
        ordered = [by_h[h] for h in uniq if h in by_h]
        return len(ordered), ordered

    where = ["s.source_en != ''"]
    params: list[Any] = []
    joins = ""

    scope = str(filters.get("scope") or "untranslated")
    if scope == "untranslated":
        where.append(f"TRIM(s.{tgt_col}) = ''")
    elif scope == "no_ai_suggest":
        where.append(f"TRIM(s.{ai_col}) = ''")

    if filters.get("act"):
        where.append("s.act = ?")
        params.append(filters["act"])
    if filters.get("map_key"):
        where.append("s.map_key = ?")
        params.append(filters["map_key"])
    if filters.get("speaker_uuid"):
        where.append("s.primary_speaker_uuid = ?")
        params.append(filters["speaker_uuid"])
    if filters.get("speaker_name"):
        where.append("s.speaker_name LIKE ?")
        params.append(f"%{str(filters['speaker_name']).strip()}%")
    if filters.get("category"):
        where.append("s.category_bucket = ?")
        params.append(filters["category"])
    if filters.get("dialog_query"):
        joins = " LEFT JOIN dialogs d ON d.dialog_uuid = s.primary_dialog_uuid "
        dq = f"%{str(filters['dialog_query']).strip()}%"
        where.append("(d.name LIKE ? OR d.internal_path LIKE ?)")
        params.extend([dq, dq])
    if filters.get("q"):
        ql = f"%{str(filters['q']).strip()}%"
        where.append("(s.source_en LIKE ? OR s.handle LIKE ?)")
        params.extend([ql, ql])

    wsql = "WHERE " + " AND ".join(where)
    total = conn.execute(f"SELECT COUNT(*) FROM strings s {joins} {wsql}", params).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT s.handle, s.source_en, s.{tgt_col} AS cur_vi, s.{ai_col} AS ai_vi,
               s.speaker_name, s.act, s.map_key, s.category_bucket, s.review_state
        FROM strings s {joins}
        {wsql}
        ORDER BY s.primary_dialog_uuid IS NULL ASC, s.primary_dialog_uuid, s.handle
        LIMIT ?
        """,
        [*params, lim],
    ).fetchall()
    return int(total), [dict(r) for r in rows]


async def _run_batch_worker(job_id: str, creds: dict[str, Any], edition: str, concurrency: int, apply_to_empty: bool, ctrl: _BatchControl) -> None:
    conn = get_connection(read_only=False)
    try:
        pending = [
            r["handle"]
            for r in conn.execute(
                "SELECT handle FROM ai_batch_items WHERE job_id = ? AND item_status = 'pending' ORDER BY ord",
                (job_id,),
            ).fetchall()
        ]
    finally:
        conn.close()

    queue: asyncio.Queue[str] = asyncio.Queue()
    for h in pending:
        queue.put_nowait(h)

    async def _worker() -> None:
        while not ctrl.stop_event.is_set():
            try:
                handle = queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            try:
                # 1. Read context synchronously, then close DB before await
                c_rd = get_connection(read_only=False)
                try:
                    ctx = build_translation_payload_sync(
                        c_rd,
                        handle=handle,
                        edition=edition,
                        custom_system_prompt=creds["system_prompt"],
                    )
                finally:
                    c_rd.close()

                # 2. Async API request (no DB connection held!)
                res = await call_chat_completions(
                    base_url=creds["base_url"],
                    api_key=creds["api_key"],
                    model=creds["model"],
                    messages=ctx["messages"],
                    temperature=creds["temperature"],
                    max_tokens=creds["max_tokens"],
                    timeout_sec=creds["timeout_sec"],
                )
                suggested = clean_ai_translation_output(res["content"], ctx["source_en"])
                qa = validate_translation(ctx["source_en"], suggested, handle, ctx["string_type"], ctx["version"])
                tag_ok = 1 if qa["ok"] else 0
                st_label = "done" if tag_ok else "warning"

                # 3. Atomic SQLite checkpoint write
                with _BATCH_DB_WRITE_LOCK:
                    c_wr = get_connection(read_only=False)
                    try:
                        applied_empty, _ = _persist_suggestion_sync(
                            c_wr, handle, edition, suggested, res["model"], apply_to_empty=apply_to_empty and bool(tag_ok)
                        )
                        u = record_token_usage(res["model"], res["usage"], conn=c_wr, persist=True)
                        now = utc_now()
                        c_wr.execute(
                            """
                            UPDATE ai_batch_items
                            SET item_status = ?, suggested_text = ?, applied_to_empty = ?,
                                tag_ok = ?, tag_issues_json = ?, prompt_tokens = ?, completion_tokens = ?,
                                error_msg = '', updated_at = ?
                            WHERE job_id = ? AND handle = ?
                            """,
                            (
                                st_label,
                                suggested,
                                1 if applied_empty else 0,
                                tag_ok,
                                json.dumps(qa["errors"], ensure_ascii=False),
                                u["prompt_tokens"],
                                u["completion_tokens"],
                                now,
                                job_id,
                                handle,
                            ),
                        )
                        c_wr.execute(
                            """
                            UPDATE ai_batch_jobs
                            SET completed_items = completed_items + 1,
                                succeeded_items = succeeded_items + ?,
                                tag_warning_items = tag_warning_items + ?,
                                prompt_tokens = prompt_tokens + ?,
                                completion_tokens = completion_tokens + ?,
                                total_tokens = total_tokens + ?,
                                updated_at = ?
                            WHERE job_id = ?
                            """,
                            (
                                1 if tag_ok else 0,
                                0 if tag_ok else 1,
                                u["prompt_tokens"],
                                u["completion_tokens"],
                                u["total_tokens"],
                                now,
                                job_id,
                            ),
                        )
                        c_wr.commit()
                    finally:
                        c_wr.close()
            except Exception as exc:
                err_txt = str(exc)[:300]
                with _BATCH_DB_WRITE_LOCK:
                    c_wr = get_connection(read_only=False)
                    try:
                        now = utc_now()
                        c_wr.execute(
                            """
                            UPDATE ai_batch_items
                            SET item_status = 'error', error_msg = ?, updated_at = ?
                            WHERE job_id = ? AND handle = ?
                            """,
                            (err_txt, now, job_id, handle),
                        )
                        c_wr.execute(
                            """
                            UPDATE ai_batch_jobs
                            SET completed_items = completed_items + 1,
                                failed_items = failed_items + 1,
                                last_error = ?,
                                updated_at = ?
                            WHERE job_id = ?
                            """,
                            (err_txt, now, job_id),
                        )
                        c_wr.commit()
                    finally:
                        c_wr.close()
            finally:
                queue.task_done()

    n_workers = max(1, min(16, int(concurrency), max(1, len(pending))))
    try:
        await asyncio.gather(*(_worker() for _ in range(n_workers)))
        final_status = "completed"
        if ctrl.stop_event.is_set():
            final_status = "cancelled" if ctrl.mode == "cancel" else "paused"
    except asyncio.CancelledError:
        final_status = "cancelled" if ctrl.mode == "cancel" else "paused"
    except Exception as exc:
        final_status = "error"
        with _BATCH_DB_WRITE_LOCK:
            c_err = get_connection(read_only=False)
            try:
                c_err.execute("UPDATE ai_batch_jobs SET last_error = ? WHERE job_id = ?", (str(exc)[:300], job_id))
                c_err.commit()
            finally:
                c_err.close()

    with _BATCH_DB_WRITE_LOCK:
        c_end = get_connection(read_only=False)
        try:
            rem = c_end.execute("SELECT COUNT(*) FROM ai_batch_items WHERE job_id = ? AND item_status = 'pending'", (job_id,)).fetchone()[0]
            if final_status == "completed" and rem > 0:
                final_status = "paused"
            c_end.execute("UPDATE ai_batch_jobs SET status = ?, updated_at = ? WHERE job_id = ?", (final_status, utc_now(), job_id))
            c_end.commit()
        finally:
            c_end.close()
    _ACTIVE_BATCHES.pop(job_id, None)


def _format_job_row(r: sqlite3.Row) -> dict[str, Any]:
    d = dict(r)
    d["filters"] = json.loads(d.pop("filters_json") or "{}")
    d["apply_to_empty"] = bool(d["apply_to_empty"])
    tot = d["total_items"] or 0
    d["percent"] = round(100.0 * d["completed_items"] / tot, 1) if tot > 0 else 100.0
    d["is_active"] = d["job_id"] in _ACTIVE_BATCHES
    return d


async def start_batch_job(
    filters: dict[str, Any],
    edition: str = "vi100",
    concurrency: int = 4,
    apply_to_empty: bool = False,
    limit: int = 100,
    profile_id: str = "",
) -> dict[str, Any]:
    creds = resolve_credentials(profile_id=profile_id)
    if not creds["base_url"]:
        raise ValueError("Chưa cấu hình Base URL trong Cài đặt AI.")
    if not creds["model"]:
        raise ValueError("Chưa chọn Model trong Cài đặt AI.")

    ed = "vi50" if edition == "vi50" else "vi100"
    conc = max(1, min(16, int(concurrency or creds.get("concurrency_default", 4))))
    job_id = make_batch_id("aibatch")
    now = utc_now()

    f_copy = dict(filters)
    f_copy["edition"] = ed

    conn = get_connection(read_only=False)
    try:
        total_match, rows = query_batch_targets(conn, f_copy, limit=limit)
        if not rows:
            raise ValueError("Không có dòng nào khớp bộ lọc để dịch gợi ý hàng loạt.")
        conn.execute(
            """
            INSERT INTO ai_batch_jobs(
                job_id, status, edition, profile_id, profile_name, model,
                concurrency, apply_to_empty, filters_json, total_items,
                completed_items, succeeded_items, tag_warning_items, failed_items,
                prompt_tokens, completion_tokens, total_tokens, last_error, created_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,0,0,0,0,0,0,0,'',?,?)
            """,
            (
                job_id,
                "running",
                ed,
                creds["profile_id"],
                creds["profile_name"],
                creds["model"],
                conc,
                1 if apply_to_empty else 0,
                json.dumps(f_copy, ensure_ascii=False),
                len(rows),
                now,
                now,
            ),
        )
        conn.executemany(
            "INSERT INTO ai_batch_items(job_id, ord, handle, item_status) VALUES(?,?,?,'pending')",
            [(job_id, idx, r["handle"]) for idx, r in enumerate(rows)],
        )
        conn.commit()
        jrow = conn.execute("SELECT * FROM ai_batch_jobs WHERE job_id = ?", (job_id,)).fetchone()
    finally:
        conn.close()

    ctrl = _BatchControl()
    _ACTIVE_BATCHES[job_id] = ctrl
    ctrl.task = asyncio.create_task(_run_batch_worker(job_id, creds, ed, conc, apply_to_empty, ctrl))
    return {"job": _format_job_row(jrow), "total_matched": total_match}


def pause_batch_job(job_id: str) -> dict[str, Any]:
    ctrl = _ACTIVE_BATCHES.get(job_id)
    if ctrl:
        ctrl.mode = "pause"
        ctrl.stop_event.set()
    with _BATCH_DB_WRITE_LOCK:
        conn = get_connection(read_only=False)
        try:
            conn.execute(
                "UPDATE ai_batch_jobs SET status = 'paused', updated_at = ? WHERE job_id = ? AND status = 'running'",
                (utc_now(), job_id),
            )
            conn.commit()
            jr = conn.execute("SELECT * FROM ai_batch_jobs WHERE job_id = ?", (job_id,)).fetchone()
        finally:
            conn.close()
    if not jr:
        raise KeyError(f"Không tìm thấy lô {job_id}")
    return _format_job_row(jr)


def cancel_batch_job(job_id: str) -> dict[str, Any]:
    ctrl = _ACTIVE_BATCHES.get(job_id)
    if ctrl:
        ctrl.mode = "cancel"
        ctrl.stop_event.set()
    with _BATCH_DB_WRITE_LOCK:
        conn = get_connection(read_only=False)
        try:
            conn.execute(
                "UPDATE ai_batch_jobs SET status = 'cancelled', updated_at = ? WHERE job_id = ? AND status IN ('running', 'paused')",
                (utc_now(), job_id),
            )
            conn.commit()
            jr = conn.execute("SELECT * FROM ai_batch_jobs WHERE job_id = ?", (job_id,)).fetchone()
        finally:
            conn.close()
    if not jr:
        raise KeyError(f"Không tìm thấy lô {job_id}")
    return _format_job_row(jr)


async def resume_batch_job(job_id: str, concurrency: int | None = None, retry_errors: bool = True, profile_id: str = "") -> dict[str, Any]:
    if job_id in _ACTIVE_BATCHES:
        conn = get_connection(read_only=True)
        try:
            jr = conn.execute("SELECT * FROM ai_batch_jobs WHERE job_id = ?", (job_id,)).fetchone()
            return _format_job_row(jr)
        finally:
            conn.close()

    with _BATCH_DB_WRITE_LOCK:
        conn = get_connection(read_only=False)
        try:
            jr = conn.execute("SELECT * FROM ai_batch_jobs WHERE job_id = ?", (job_id,)).fetchone()
            if not jr:
                raise KeyError(f"Không tìm thấy lô {job_id}")
            if retry_errors:
                err_cnt = conn.execute(
                    "SELECT COUNT(*) FROM ai_batch_items WHERE job_id = ? AND item_status = 'error'",
                    (job_id,),
                ).fetchone()[0]
                if err_cnt > 0:
                    conn.execute(
                        "UPDATE ai_batch_items SET item_status = 'pending', error_msg = '' WHERE job_id = ? AND item_status = 'error'",
                        (job_id,),
                    )
                    conn.execute(
                        """
                        UPDATE ai_batch_jobs
                        SET completed_items = MAX(0, completed_items - ?),
                            failed_items = MAX(0, failed_items - ?)
                        WHERE job_id = ?
                        """,
                        (err_cnt, err_cnt, job_id),
                    )
            rem = conn.execute(
                "SELECT COUNT(*) FROM ai_batch_items WHERE job_id = ? AND item_status = 'pending'",
                (job_id,),
            ).fetchone()[0]
            if rem == 0:
                conn.execute("UPDATE ai_batch_jobs SET status = 'completed', updated_at = ? WHERE job_id = ?", (utc_now(), job_id))
                conn.commit()
                jr = conn.execute("SELECT * FROM ai_batch_jobs WHERE job_id = ?", (job_id,)).fetchone()
                return _format_job_row(jr)

            eff_conc = max(1, min(16, int(concurrency or jr["concurrency"] or 4)))
            creds = resolve_credentials(profile_id=profile_id or jr["profile_id"])
            if not creds["base_url"] or not creds["model"]:
                raise ValueError("Chưa cấu hình Base URL/Model trong Cài đặt AI để tiếp tục.")
            conn.execute(
                "UPDATE ai_batch_jobs SET status = 'running', concurrency = ?, updated_at = ? WHERE job_id = ?",
                (eff_conc, utc_now(), job_id),
            )
            conn.commit()
            jr = conn.execute("SELECT * FROM ai_batch_jobs WHERE job_id = ?", (job_id,)).fetchone()
        finally:
            conn.close()

    ctrl = _BatchControl()
    _ACTIVE_BATCHES[job_id] = ctrl
    ctrl.task = asyncio.create_task(
        _run_batch_worker(job_id, creds, jr["edition"], eff_conc, bool(jr["apply_to_empty"]), ctrl)
    )
    return _format_job_row(jr)


def list_batch_jobs(limit: int = 25) -> list[dict[str, Any]]:
    conn = get_connection(read_only=True)
    try:
        rows = conn.execute("SELECT * FROM ai_batch_jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [_format_job_row(r) for r in rows]
    finally:
        conn.close()


def get_batch_job_detail(job_id: str, item_status: str = "", limit: int = 80) -> dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        jr = conn.execute("SELECT * FROM ai_batch_jobs WHERE job_id = ?", (job_id,)).fetchone()
        if not jr:
            raise KeyError(f"Không tìm thấy lô {job_id}")
        where = ["bi.job_id = ?"]
        params: list[Any] = [job_id]
        if item_status:
            where.append("bi.item_status = ?")
            params.append(item_status)
        else:
            where.append("bi.item_status != 'pending'")
        irows = conn.execute(
            f"""
            SELECT bi.*, s.source_en, s.target_vi100, s.target_vi50, s.speaker_name,
                   s.act, s.review_state, s.primary_dialog_uuid, s.primary_node_uuid
            FROM ai_batch_items bi
            JOIN strings s ON s.handle = bi.handle
            WHERE {' AND '.join(where)}
            ORDER BY bi.ord DESC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()
        items = []
        for ir in irows:
            d = dict(ir)
            d["tag_issues"] = json.loads(d.pop("tag_issues_json") or "[]")
            items.append(d)
        return {"job": _format_job_row(jr), "items": items}
    finally:
        conn.close()


def apply_batch_job_suggestions(job_id: str, handles: list[str] | None = None, overwrite_existing: bool = False) -> dict[str, Any]:
    """Apply completed tag-safe AI suggestions from a batch job with review_state='ai_pending' (never overwriting human_reviewed)."""
    conn = get_connection(read_only=False)
    try:
        jr = conn.execute("SELECT * FROM ai_batch_jobs WHERE job_id = ?", (job_id,)).fetchone()
        if not jr:
            raise KeyError(f"Không tìm thấy lô {job_id}")
        ed = "vi50" if jr["edition"] == "vi50" else "vi100"
        tgt_col = "target_vi50" if ed == "vi50" else "target_vi100"
        undo_bid = make_batch_id("ai_apply")
        now = utc_now()

        where = ["bi.job_id = ?", "bi.tag_ok = 1", "bi.item_status = 'done'", "bi.suggested_text != ''"]
        params: list[Any] = [job_id]
        if handles:
            where.append(f"bi.handle IN ({','.join('?' * len(handles))})")
            params.extend(handles)

        rows = conn.execute(
            f"""
            SELECT bi.handle, bi.suggested_text, s.{tgt_col} AS cur_vi, s.review_state, s.primary_dialog_uuid, s.status
            FROM ai_batch_items bi
            JOIN strings s ON s.handle = bi.handle
            WHERE {' AND '.join(where)}
            """,
            params,
        ).fetchall()

        applied = 0
        skipped = 0
        for r in rows:
            if r["review_state"] == "human_reviewed":
                skipped += 1
                continue
            cur_vi = r["cur_vi"] or ""
            if cur_vi.strip() and not overwrite_existing:
                skipped += 1
                continue
            new_vi = unicodedata.normalize("NFC", r["suggested_text"])
            if new_vi == cur_vi:
                skipped += 1
                continue
            conn.execute(
                "INSERT INTO string_history(handle, edition, old_text, new_text, author, action_type, batch_id, created_at) VALUES(?,?,?,?,?,?,?,?)",
                (r["handle"], ed, cur_vi, new_vi, f"AI ({jr['model']})", "ai_batch_apply", undo_bid, now),
            )
            new_status = "translated" if r["status"] == "untranslated" else r["status"]
            conn.execute(
                f"UPDATE strings SET {tgt_col} = ?, review_state = 'ai_pending', status = ?, updated_by = ?, updated_at = ? WHERE handle = ?",
                (new_vi, new_status, f"AI ({jr['model']})", now, r["handle"]),
            )
            if ed == "vi100" and not cur_vi.strip() and r["primary_dialog_uuid"]:
                conn.execute(
                    "UPDATE dialogs SET translated_count = MAX(0, MIN(line_count, translated_count + 1)) WHERE dialog_uuid = ?",
                    (r["primary_dialog_uuid"],),
                )
            applied += 1
        conn.commit()
        return {"applied": applied, "skipped": skipped, "undo_batch_id": undo_bid, "edition": ed}
    finally:
        conn.close()


# ── Cached Larian Internal Context Translation (Synopsis / HowToTrigger / NodeContext) ──

_CONTEXT_SYSTEM_PROMPT = (
    "Bạn là biên dịch viên chuyên nghiệp cho game Baldur's Gate 3 (BG3). "
    "Nhiệm vụ của bạn là dịch các ghi chú kịch bản nội bộ của biên kịch và đạo diễn Larian "
    "(Tóm tắt cảnh Synopsis, Cách kích hoạt HowToTrigger, và Ghi chú đạo diễn nút NodeContext) "
    "từ tiếng Anh sang tiếng Việt tự nhiên, rõ nghĩa, chính xác để hỗ trợ người dịch nắm bắt ngữ cảnh.\n"
    "QUY TẮC BẮT BUỘC:\n"
    "1. Dịch đầy đủ mọi ý và ghi chú diễn xuất (như General Note, Situation Summary, tên biên kịch, One-liner, "
    "SwD = Nói Chuyện Với Người Chết, SWA = Nói Chuyện Với Động Vật, AD/PAD = thoại nền, Critpath = mạch chính).\n"
    "2. GIỮ NGUYÊN 100% mọi lệnh console/debug, tên bản đồ, tọa độ, tên cờ (flag), URL nội bộ và mã nhân vật/hội thoại "
    "(ví dụ: loadlevel WLD_Main_A, goto 285, 288, oe ..., SetGlobalOsirisFlag ..., S_LOW_..., larian://...).\n"
    "3. Dùng tiếng Việt hiện đại chuẩn (hóa, thủy, tòa, khóa), UTF-8 NFC; KHÔNG dùng từ dịch máy sáo rỗng "
    "(chết tiệt, quái gì, cái quái, quái nào). Luôn viết đúng tên riêng Lae'zel (có dấu nháy), Shadowheart, Astarion, Gale, Karlach, Wyll.\n"
    "4. BẮT BUỘC trả về duy nhất một đối tượng JSON hợp lệ (không thêm lời giải thích ngoài JSON) với các khóa tương ứng với dữ liệu đầu vào: "
    '"synopsis_vi", "how_to_trigger_vi", "nodes_vi" (object ánh xạ khóa chỉ số chuỗi "0", "1", ... sang bản dịch tiếng Việt).'
)


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    txt = _THINK_RE.sub("", raw or "").strip()
    fm = _CODE_FENCE_RE.match(txt)
    if fm:
        txt = fm.group(1).strip()
    try:
        obj = json.loads(txt)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(txt[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _norm_nfc(val: Any) -> str:
    return unicodedata.normalize("NFC", str(val or "").strip())


def get_context_translation_stats(conn: sqlite3.Connection | None = None) -> dict[str, int]:
    own = conn is None
    c = get_connection(read_only=True) if own else conn
    try:
        assert c is not None
        return {
            "dialogs_synopsis_total": c.execute(
                "SELECT COUNT(*) FROM dialogs WHERE trim(coalesce(synopsis, '')) != ''"
            ).fetchone()[0],
            "dialogs_synopsis_vi": c.execute(
                "SELECT COUNT(*) FROM dialogs WHERE trim(coalesce(synopsis, '')) != '' AND trim(coalesce(synopsis_vi, '')) != ''"
            ).fetchone()[0],
            "dialogs_trigger_total": c.execute(
                "SELECT COUNT(*) FROM dialogs WHERE trim(coalesce(how_to_trigger, '')) != ''"
            ).fetchone()[0],
            "dialogs_trigger_vi": c.execute(
                "SELECT COUNT(*) FROM dialogs WHERE trim(coalesce(how_to_trigger, '')) != '' AND trim(coalesce(how_to_trigger_vi, '')) != ''"
            ).fetchone()[0],
            "nodes_context_total": c.execute(
                "SELECT COUNT(*) FROM dialog_nodes WHERE trim(coalesce(node_context, '')) != ''"
            ).fetchone()[0],
            "nodes_context_vi": c.execute(
                "SELECT COUNT(*) FROM dialog_nodes WHERE trim(coalesce(node_context, '')) != '' AND trim(coalesce(node_context_vi, '')) != ''"
            ).fetchone()[0],
        }
    finally:
        if own and c is not None:
            c.close()


async def translate_dialog_context(
    dialog_uuid: str,
    active_node_uuid: str | None = None,
    include_nodes: bool = True,
    node_only: bool = False,
    max_nodes: int = 20,
    force: bool = False,
    profile_id: str = "",
) -> dict[str, Any]:
    """Translate a dialog's Larian Synopsis / HowToTrigger / NodeContext into Vietnamese and cache in SQLite."""
    dlg_id = (dialog_uuid or "").strip().lower()
    if not dlg_id:
        raise ValueError("Thiếu dialog_uuid để dịch ngữ cảnh.")
    act_nid = (active_node_uuid or "").strip().lower()
    node_cap = max(0, min(40, int(max_nodes)))

    # 1. Read current dialog & candidate node_context rows synchronously (close before await)
    conn = get_connection(read_only=True)
    try:
        _ensure_glossary_loaded(conn)
        drow = conn.execute(
            """
            SELECT dialog_uuid, name, act, area_name_vi, synopsis, how_to_trigger,
                   synopsis_vi, how_to_trigger_vi, context_ai_model, context_ai_at
            FROM dialogs WHERE dialog_uuid = ?
            """,
            (dlg_id,),
        ).fetchone()
        if not drow:
            raise KeyError(f"Không tìm thấy hội thoại {dialog_uuid}")

        syn_en = (drow["synopsis"] or "").strip()
        trg_en = (drow["how_to_trigger"] or "").strip()
        cur_syn_vi = (drow["synopsis_vi"] or "").strip()
        cur_trg_vi = (drow["how_to_trigger_vi"] or "").strip()
        cur_model = drow["context_ai_model"] or ""
        cur_at = drow["context_ai_at"] or ""

        need_syn = (not node_only) and bool(syn_en) and (force or not cur_syn_vi)
        need_trg = (not node_only) and bool(trg_en) and (force or not cur_trg_vi)

        # Gather node contexts to translate, prioritizing active_node_uuid -> its direct neighbors -> ord_index
        priority_nids: list[str] = []
        if act_nid:
            priority_nids.append(act_nid)
            if not node_only:
                for er in conn.execute(
                    "SELECT child_uuid FROM dialog_edges WHERE dialog_uuid = ? AND parent_uuid = ? ORDER BY ord",
                    (dlg_id, act_nid),
                ).fetchall():
                    priority_nids.append(er["child_uuid"].lower())
                for er in conn.execute(
                    "SELECT parent_uuid FROM dialog_edges WHERE dialog_uuid = ? AND child_uuid = ?",
                    (dlg_id, act_nid),
                ).fetchall():
                    priority_nids.append(er["parent_uuid"].lower())

        all_ctx_rows = conn.execute(
            """
            SELECT node_uuid, node_context, node_context_vi, ord_index
            FROM dialog_nodes
            WHERE dialog_uuid = ? AND trim(coalesce(node_context, '')) != ''
            ORDER BY ord_index
            """,
            (dlg_id,),
        ).fetchall()

        existing_nodes_vi: dict[str, str] = {}
        prio_rank = {nid: idx for idx, nid in enumerate(priority_nids)}
        ordered_rows = sorted(
            all_ctx_rows,
            key=lambda r: (0 if r["node_uuid"].lower() in prio_rank else 1, prio_rank.get(r["node_uuid"].lower(), 999999), r["ord_index"]),
        )

        # Deduplicate exact node_context text so repeated director notes cost 1 translation
        pending_texts: list[str] = []
        seen_pending: set[str] = set()
        for r in ordered_rows:
            nu = r["node_uuid"]
            nc = (r["node_context"] or "").strip()
            nc_vi = (r["node_context_vi"] or "").strip()
            if nc_vi:
                existing_nodes_vi[nu] = nc_vi
            if node_only:
                if nu.lower() != act_nid:
                    continue
                if nc and (force or not nc_vi) and nc not in seen_pending:
                    pending_texts.append(nc)
                    seen_pending.add(nc)
                break
            elif include_nodes and node_cap > 0:
                if nc and (force or not nc_vi) and nc not in seen_pending:
                    pending_texts.append(nc)
                    seen_pending.add(nc)
                    if len(pending_texts) >= node_cap:
                        break

        if not need_syn and not need_trg and not pending_texts:
            return {
                "dialog_uuid": dlg_id,
                "synopsis_vi": cur_syn_vi,
                "how_to_trigger_vi": cur_trg_vi,
                "node_contexts_vi": existing_nodes_vi,
                "context_ai_model": cur_model,
                "context_ai_at": cur_at,
                "model": cur_model,
                "latency_ms": 0,
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                "translated_nodes_count": 0,
                "cached": True,
            }

        combined_en = "\n".join(
            [t for t in (syn_en if need_syn else "", trg_en if need_trg else "", *pending_texts) if t]
        )
        matched_terms = GLOBAL_MATCHER.recognize(combined_en[:6000], "")
        seen_t: set[str] = set()
        glossary_lines: list[str] = []
        for mt in matched_terms:
            te = (mt.get("term_en") or "").strip()
            tv = (mt.get("translation_vi") or "").strip()
            if te and tv and te.lower() not in seen_t:
                seen_t.add(te.lower())
                glossary_lines.append(f"- {te} → {tv}")
                if len(glossary_lines) >= 28:
                    break

        dlg_name = drow["name"]
        dlg_act = drow["act"] or ""
        dlg_area = drow["area_name_vi"] or ""
    finally:
        conn.close()

    creds = resolve_credentials(profile_id=profile_id)
    if not creds["base_url"]:
        raise ValueError("Chưa cấu hình Base URL trong Cài đặt AI (tab Trợ Lý AI).")
    if not creds["model"]:
        raise ValueError("Chưa chọn Model trong Cài đặt AI (tab Trợ Lý AI).")

    sys_prompt = _CONTEXT_SYSTEM_PROMPT
    if glossary_lines:
        sys_prompt += "\n\nTHUẬT NGỮ THAM CHIẾU TỪ THUVIEN.JSON:\n" + "\n".join(glossary_lines)

    input_obj: dict[str, Any] = {}
    if need_syn:
        input_obj["synopsis"] = syn_en
    if need_trg:
        input_obj["how_to_trigger"] = trg_en
    if pending_texts:
        input_obj["nodes"] = {str(i): txt for i, txt in enumerate(pending_texts)}

    user_prompt = (
        f"Cảnh hội thoại: {dlg_name} ({dlg_act}" + (f" — {dlg_area}" if dlg_area else "") + ")\n"
        "Hãy dịch các trường trong JSON sau sang tiếng Việt và trả về đúng 1 JSON object chứa:\n"
        + ('- "synopsis_vi": chuỗi tiếng Việt cho "synopsis"\n' if need_syn else "")
        + ('- "how_to_trigger_vi": chuỗi tiếng Việt cho "how_to_trigger" (giữ nguyên lệnh/tọa độ debug)\n' if need_trg else "")
        + ('- "nodes_vi": object ánh xạ từng khóa số trong "nodes" sang chuỗi tiếng Việt tương ứng\n' if pending_texts else "")
        + "\nDỮ LIỆU GỐC (JSON):\n"
        + json.dumps(input_obj, ensure_ascii=False)
    )

    est_max_tokens = max(2048, int(creds.get("max_tokens") or 1024), min(6000, len(combined_en) // 2 + 600))
    res = await call_chat_completions(
        base_url=creds["base_url"],
        api_key=creds["api_key"],
        model=creds["model"],
        messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=min(0.3, float(creds.get("temperature") or 0.25)),
        max_tokens=est_max_tokens,
        timeout_sec=max(45.0, float(creds.get("timeout_sec") or 60.0)),
    )

    parsed = _extract_json_object(res["content"])
    new_syn_vi = cur_syn_vi
    new_trg_vi = cur_trg_vi
    translated_text_map: dict[str, str] = {}

    if isinstance(parsed, dict):
        if need_syn and parsed.get("synopsis_vi"):
            new_syn_vi = _norm_nfc(parsed["synopsis_vi"])
        if need_trg and parsed.get("how_to_trigger_vi"):
            new_trg_vi = _norm_nfc(parsed["how_to_trigger_vi"])
        if pending_texts:
            nv_obj = parsed.get("nodes_vi")
            if isinstance(nv_obj, dict):
                for i, orig_txt in enumerate(pending_texts):
                    cand = nv_obj.get(str(i))
                    if cand:
                        translated_text_map[orig_txt] = _norm_nfc(cand)
            elif isinstance(nv_obj, list):
                for i, orig_txt in enumerate(pending_texts):
                    if i < len(nv_obj) and nv_obj[i]:
                        translated_text_map[orig_txt] = _norm_nfc(nv_obj[i])
    else:
        # Graceful fallback when only a single field was requested and a model returned plain text
        req_count = int(need_syn) + int(need_trg) + len(pending_texts)
        if req_count == 1:
            plain = clean_ai_translation_output(res["content"], combined_en)
            if plain:
                if need_syn:
                    new_syn_vi = plain
                elif need_trg:
                    new_trg_vi = plain
                elif len(pending_texts) == 1:
                    translated_text_map[pending_texts[0]] = plain
        else:
            raise RuntimeError("AI không trả về đúng định dạng JSON khi dịch nhiều mục ngữ cảnh. Hãy thử lại hoặc chọn model khác.")

    now = utc_now()
    model_used = res["model"]
    updated_nodes_count = 0

    wconn = get_connection(read_only=False)
    try:
        if need_syn or need_trg:
            wconn.execute(
                """
                UPDATE dialogs
                SET synopsis_vi = ?, how_to_trigger_vi = ?, context_ai_model = ?, context_ai_at = ?
                WHERE dialog_uuid = ?
                """,
                (new_syn_vi, new_trg_vi, model_used, now, dlg_id),
            )
            cur_model = model_used
            cur_at = now
            if need_syn and new_syn_vi:
                wconn.execute(
                    """
                    UPDATE map_encounters
                    SET summary_vi = ?
                    WHERE primary_dialog_uuid = ? AND is_curated = 0
                    """,
                    (new_syn_vi, dlg_id),
                )
        if translated_text_map:
            for orig_txt, vi_txt in translated_text_map.items():
                cur = wconn.execute(
                    """
                    UPDATE dialog_nodes
                    SET node_context_vi = ?
                    WHERE dialog_uuid = ? AND trim(node_context) = ?
                    """,
                    (vi_txt, dlg_id, orig_txt),
                )
                updated_nodes_count += cur.rowcount
            for nr in wconn.execute(
                "SELECT node_uuid, node_context_vi FROM dialog_nodes WHERE dialog_uuid = ? AND node_context_vi != ''",
                (dlg_id,),
            ).fetchall():
                existing_nodes_vi[nr["node_uuid"]] = nr["node_context_vi"]
        record_token_usage(model_used, res["usage"], conn=wconn, persist=True)
        wconn.commit()
    finally:
        wconn.close()

    return {
        "dialog_uuid": dlg_id,
        "synopsis_vi": new_syn_vi,
        "how_to_trigger_vi": new_trg_vi,
        "node_contexts_vi": existing_nodes_vi,
        "context_ai_model": cur_model,
        "context_ai_at": cur_at,
        "model": model_used,
        "latency_ms": res["latency_ms"],
        "usage": res["usage"],
        "translated_nodes_count": updated_nodes_count,
        "cached": False,
    }


async def translate_context_batch(
    act: str = "",
    map_key: str = "",
    q: str = "",
    limit: int = 20,
    concurrency: int = 3,
    include_nodes: bool = False,
    force: bool = False,
    profile_id: str = "",
) -> dict[str, Any]:
    """Batch-translate dialog Synopsis/HowToTrigger (and optionally NodeContext) with per-dialog SQLite caching."""
    lim = max(1, min(100, int(limit)))
    conc = max(1, min(8, int(concurrency)))

    where = ["line_count > 0", "(trim(coalesce(synopsis, '')) != '' OR trim(coalesce(how_to_trigger, '')) != '')"]
    params: list[Any] = []
    if not force:
        where.append(
            "((trim(coalesce(synopsis, '')) != '' AND trim(coalesce(synopsis_vi, '')) = '') "
            "OR (trim(coalesce(how_to_trigger, '')) != '' AND trim(coalesce(how_to_trigger_vi, '')) = ''))"
        )
    if (act or "").strip():
        where.append("act = ?")
        params.append(act.strip())
    if (map_key or "").strip():
        where.append("map_key = ?")
        params.append(map_key.strip())
    if (q or "").strip():
        like = f"%{q.strip()}%"
        where.append("(name LIKE ? OR synopsis LIKE ? OR speakers_json LIKE ?)")
        params.extend([like, like, like])

    conn = get_connection(read_only=True)
    try:
        rows = conn.execute(
            f"""
            SELECT dialog_uuid, name
            FROM dialogs
            WHERE {' AND '.join(where)}
            ORDER BY automated ASC, has_approval DESC, has_roll DESC, line_count DESC
            LIMIT ?
            """,
            [*params, lim],
        ).fetchall()
        targets = [(r["dialog_uuid"], r["name"]) for r in rows]
    finally:
        conn.close()

    if not targets:
        return {
            "total_targeted": 0,
            "succeeded": 0,
            "failed": 0,
            "errors": [],
            "usage_sum": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "stats": get_context_translation_stats(),
        }

    creds = resolve_credentials(profile_id=profile_id)
    if not creds["base_url"]:
        raise ValueError("Chưa cấu hình Base URL trong Cài đặt AI.")
    if not creds["model"]:
        raise ValueError("Chưa chọn Model trong Cài đặt AI.")

    sem = asyncio.Semaphore(conc)
    succeeded = 0
    failed = 0
    errors: list[dict[str, str]] = []
    usage_sum = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    async def _run_one(du: str, nm: str) -> None:
        nonlocal succeeded, failed
        async with sem:
            try:
                r = await translate_dialog_context(
                    dialog_uuid=du,
                    include_nodes=include_nodes,
                    max_nodes=12 if include_nodes else 0,
                    force=force,
                    profile_id=profile_id,
                )
                succeeded += 1
                u = r.get("usage") or {}
                usage_sum["prompt_tokens"] += int(u.get("prompt_tokens") or 0)
                usage_sum["completion_tokens"] += int(u.get("completion_tokens") or 0)
                usage_sum["total_tokens"] += int(u.get("total_tokens") or 0)
            except Exception as exc:
                failed += 1
                if len(errors) < 15:
                    errors.append({"dialog_uuid": du, "name": nm, "error": str(exc)})

    await asyncio.gather(*(_run_one(du, nm) for du, nm in targets))
    return {
        "total_targeted": len(targets),
        "succeeded": succeeded,
        "failed": failed,
        "errors": errors,
        "usage_sum": usage_sum,
        "stats": get_context_translation_stats(),
    }

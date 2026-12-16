import copy
import json
import os
import re
import threading
import uuid
from pathlib import Path

from backend.config import AI_SETTINGS_LOCAL_PATH, LOCAL_ENV_PATH, ensure_dirs

_SETTINGS_LOCK = threading.Lock()

AI_PRESETS: list[dict] = [
    {
        "id": "vilao",
        "label": "Vilao AI (Cổng trung gian OpenAI-compatible)",
        "base_url": "https://api.vilao.ai/v1",
        "default_model": "gpt-4o-mini",
        "env_key": "VILAO_API_KEY",
        "description": "Cổng trung gian chuẩn OpenAI hỗ trợ nhiều model (GPT, Claude, Gemini, DeepSeek).",
    },
    {
        "id": "openai",
        "label": "OpenAI Official",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "env_key": "OPENAI_API_KEY",
        "description": "API chính thức từ OpenAI.",
    },
    {
        "id": "deepseek",
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "env_key": "DEEPSEEK_API_KEY",
        "description": "API chính thức từ DeepSeek (deepseek-chat, deepseek-reasoner).",
    },
    {
        "id": "custom",
        "label": "Custom Base URL (Chuẩn OpenAI /v1)",
        "base_url": "",
        "default_model": "",
        "env_key": "OPENAI_COMPAT_API_KEY",
        "description": "Mọi gateway tương thích OpenAI /v1/chat/completions (OpenRouter, LiteLLM, OneAPI, Ollama...).",
    },
]

_PRESET_MAP = {p["id"]: p for p in AI_PRESETS}

DEFAULT_SYSTEM_PROMPT = """Bạn là biên dịch viên bản địa hóa game chuyên nghiệp cho Baldur's Gate 3 (vũ trụ Forgotten Realms / Dungeons & Dragons 5e).

NGUYÊN TẮC VĂN PHONG:
1. Văn phong Dark Fantasy phương Tây tự nhiên, giàu kịch tính, dễ hiểu, sắc bén và giàu nhịp điệu hội thoại đời thực (độ dài khoảng 1.05x–1.15x câu gốc tiếng Anh).
2. Giữ đúng chất giọng, tầng lớp và cảm xúc của từng nhân vật (Speaker): mỉa mai, thô ráp, đường phố cho kẻ giang hồ/quái vật; điềm đạm, bác học cho pháp sư/quý tộc; KHÔNG tự kiểm duyệt lời chửi thề, tiếng lóng hay hài đen vốn có trong bản gốc.
3. Dùng tiếng Việt hiện đại làm gốc. TUYỆT ĐỐI tránh văn phong kiếm hiệp/tiên hiệp Hán-Việt cổ sáo rỗng (không dùng: tại hạ, các hạ, đa tạ, bằng hữu, thiên hạ, nhân thế, trần thế, vạn vật, đại họa, hào hoa...).
4. TUYỆT ĐỐI tránh lối dịch máy (không dùng: "chết tiệt", "cái quái", "quái gì", "quái nào", hạn chế "một cách + tính từ" và "của bạn" thừa thãi).
5. Đặt dấu thanh kiểu mới (hóa, thủy, tòa, khóa), dùng ngoặc kép chuẩn "...", giữ nhất quán cặp xưng hô (vai vế) giữa Speaker và Listener dựa trên ngữ cảnh, cảm xúc và các câu thoại liền trước/sau trong nhánh."""


def normalize_base_url(url: str) -> str:
    s = (url or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/completions", "/models"):
        if s.lower().endswith(suffix):
            s = s[: -len(suffix)].rstrip("/")
    return s


def mask_api_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) < 12:
        return "***"
    return f"{k[:6]}...{k[-4:]}"


def _read_dotenv(path: Path = LOCAL_ENV_PATH) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    try:
        for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if len(v) >= 2 and ((v[0] == '"' and v[-1] == '"') or (v[0] == "'" and v[-1] == "'")):
                v = v[1:-1]
            if k:
                out[k] = v
    except Exception:
        pass
    return out


def _get_env_key_for_preset(preset: str, dotenv_cache: dict[str, str] | None = None) -> str:
    env_name = _PRESET_MAP.get(preset, {}).get("env_key", "")
    if not env_name:
        return ""
    val = os.environ.get(env_name, "").strip()
    if val:
        return val
    cache = dotenv_cache if dotenv_cache is not None else _read_dotenv()
    return cache.get(env_name, "").strip()


def _default_settings_doc() -> dict:
    return {
        "active_profile_id": "vilao-default",
        "system_prompt": DEFAULT_SYSTEM_PROMPT,
        "profiles": [
            {
                "id": "vilao-default",
                "name": "Vilao AI (Mặc định)",
                "preset": "vilao",
                "base_url": "https://api.vilao.ai/v1",
                "api_key": "",
                "model": "gpt-4o-mini",
                "temperature": 0.3,
                "max_tokens": 1024,
                "timeout_sec": 60.0,
                "concurrency_default": 4,
            },
            {
                "id": "deepseek-default",
                "name": "DeepSeek",
                "preset": "deepseek",
                "base_url": "https://api.deepseek.com/v1",
                "api_key": "",
                "model": "deepseek-chat",
                "temperature": 0.3,
                "max_tokens": 1024,
                "timeout_sec": 60.0,
                "concurrency_default": 4,
            },
            {
                "id": "openai-default",
                "name": "OpenAI Official",
                "preset": "openai",
                "base_url": "https://api.openai.com/v1",
                "api_key": "",
                "model": "gpt-4o-mini",
                "temperature": 0.3,
                "max_tokens": 1024,
                "timeout_sec": 60.0,
                "concurrency_default": 4,
            },
        ],
    }


def _read_raw_doc() -> dict:
    ensure_dirs()
    if not AI_SETTINGS_LOCAL_PATH.is_file():
        return _default_settings_doc()
    try:
        data = json.loads(AI_SETTINGS_LOCAL_PATH.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            return _default_settings_doc()
        profiles = data.get("profiles")
        if not isinstance(profiles, list) or len(profiles) == 0:
            data["profiles"] = _default_settings_doc()["profiles"]
        if not data.get("system_prompt"):
            data["system_prompt"] = DEFAULT_SYSTEM_PROMPT
        if not data.get("active_profile_id"):
            data["active_profile_id"] = data["profiles"][0]["id"]
        return data
    except Exception:
        return _default_settings_doc()


def _write_raw_doc(doc: dict) -> None:
    ensure_dirs()
    AI_SETTINGS_LOCAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    AI_SETTINGS_LOCAL_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def _sanitize_profile(p: dict, include_secrets: bool, dotenv_cache: dict[str, str]) -> dict:
    stored_key = str(p.get("api_key") or "").strip()
    env_key = _get_env_key_for_preset(str(p.get("preset") or "custom"), dotenv_cache) if not stored_key else ""
    effective_key = stored_key or env_key
    key_source = "local_config" if stored_key else ("env" if env_key else "none")
    out = {
        "id": str(p.get("id") or f"prof-{uuid.uuid4().hex[:8]}"),
        "name": str(p.get("name") or "Profile AI"),
        "preset": str(p.get("preset") or "custom"),
        "base_url": normalize_base_url(str(p.get("base_url") or "")),
        "model": str(p.get("model") or ""),
        "temperature": float(p.get("temperature", 0.3)),
        "max_tokens": int(p.get("max_tokens", 1024)),
        "timeout_sec": float(p.get("timeout_sec", 60.0)),
        "concurrency_default": max(1, min(16, int(p.get("concurrency_default", 4)))),
        "has_api_key": bool(effective_key),
        "api_key_masked": mask_api_key(effective_key),
        "key_source": key_source,
    }
    if include_secrets:
        out["api_key"] = effective_key
    return out


def load_ai_settings(include_secrets: bool = False) -> dict:
    with _SETTINGS_LOCK:
        doc = _read_raw_doc()
    dotenv_cache = _read_dotenv()
    profiles = [_sanitize_profile(p, include_secrets, dotenv_cache) for p in doc["profiles"]]
    active_id = doc.get("active_profile_id", "")
    if profiles and not any(p["id"] == active_id for p in profiles):
        active_id = profiles[0]["id"]
    return {
        "active_profile_id": active_id,
        "system_prompt": str(doc.get("system_prompt") or DEFAULT_SYSTEM_PROMPT),
        "default_system_prompt": DEFAULT_SYSTEM_PROMPT,
        "profiles": profiles,
        "presets": copy.deepcopy(AI_PRESETS),
        "storage_file": str(AI_SETTINGS_LOCAL_PATH),
    }


def save_ai_settings_meta(active_profile_id: str | None = None, system_prompt: str | None = None) -> dict:
    with _SETTINGS_LOCK:
        doc = _read_raw_doc()
        if active_profile_id is not None:
            if any(p.get("id") == active_profile_id for p in doc["profiles"]):
                doc["active_profile_id"] = active_profile_id
        if system_prompt is not None:
            doc["system_prompt"] = system_prompt.strip() or DEFAULT_SYSTEM_PROMPT
        _write_raw_doc(doc)
    return load_ai_settings(include_secrets=False)


def upsert_ai_profile(payload: dict) -> dict:
    with _SETTINGS_LOCK:
        doc = _read_raw_doc()
        pid = str(payload.get("id") or "").strip()
        if not pid:
            slug = re.sub(r"[^a-z0-9]+", "-", str(payload.get("name") or "profile").lower()).strip("-")[:20] or "prof"
            pid = f"{slug}-{uuid.uuid4().hex[:6]}"
        existing = next((p for p in doc["profiles"] if p.get("id") == pid), None)
        old_key = str(existing.get("api_key") or "") if existing else ""
        old_masked = mask_api_key(old_key)

        if payload.get("clear_api_key"):
            new_key = ""
        else:
            incoming_key = payload.get("api_key")
            if incoming_key is None or incoming_key == "__KEEP__" or (old_masked and str(incoming_key).strip() == old_masked):
                new_key = old_key
            else:
                new_key = str(incoming_key).strip()

        preset = str(payload.get("preset") or (existing.get("preset") if existing else "custom") or "custom")
        if preset not in _PRESET_MAP:
            preset = "custom"
        base_url = normalize_base_url(
            str(payload.get("base_url") if payload.get("base_url") is not None else (existing.get("base_url") if existing else _PRESET_MAP[preset]["base_url"]))
        )

        record = {
            "id": pid,
            "name": str(payload.get("name") or (existing.get("name") if existing else _PRESET_MAP[preset]["label"])).strip(),
            "preset": preset,
            "base_url": base_url,
            "api_key": new_key,
            "model": str(payload.get("model") if payload.get("model") is not None else (existing.get("model") if existing else _PRESET_MAP[preset]["default_model"])).strip(),
            "temperature": max(0.0, min(1.5, float(payload.get("temperature", existing.get("temperature", 0.3) if existing else 0.3)))),
            "max_tokens": max(64, min(8192, int(payload.get("max_tokens", existing.get("max_tokens", 1024) if existing else 1024)))),
            "timeout_sec": max(5.0, min(300.0, float(payload.get("timeout_sec", existing.get("timeout_sec", 60.0) if existing else 60.0)))),
            "concurrency_default": max(1, min(16, int(payload.get("concurrency_default", existing.get("concurrency_default", 4) if existing else 4)))),
        }
        if existing:
            idx = doc["profiles"].index(existing)
            doc["profiles"][idx] = record
        else:
            doc["profiles"].append(record)
        if payload.get("set_active"):
            doc["active_profile_id"] = pid
        _write_raw_doc(doc)

    settings = load_ai_settings(include_secrets=False)
    saved_profile = next((p for p in settings["profiles"] if p["id"] == pid), None)
    return {"profile": saved_profile, "settings": settings}


def delete_ai_profile(profile_id: str) -> dict:
    with _SETTINGS_LOCK:
        doc = _read_raw_doc()
        remaining = [p for p in doc["profiles"] if p.get("id") != profile_id]
        if not remaining:
            raise ValueError("Phải giữ lại ít nhất 1 Profile kết nối AI.")
        doc["profiles"] = remaining
        if doc.get("active_profile_id") == profile_id:
            doc["active_profile_id"] = remaining[0]["id"]
        _write_raw_doc(doc)
    return load_ai_settings(include_secrets=False)


def resolve_credentials(
    profile_id: str = "",
    base_url: str = "",
    api_key: str | None = None,
    model: str = "",
) -> dict:
    """Resolve effective connection credentials (combining saved profile, .env fallback, and optional unsaved form overrides)."""
    settings = load_ai_settings(include_secrets=True)
    target_id = (profile_id or "").strip() or settings["active_profile_id"]
    prof = next((p for p in settings["profiles"] if p["id"] == target_id), None)
    if prof is None and settings["profiles"]:
        prof = settings["profiles"][0]

    stored_key = prof.get("api_key", "") if prof else ""
    stored_masked = mask_api_key(stored_key)

    eff_key = stored_key
    if api_key is not None and api_key != "__KEEP__":
        s_in = str(api_key).strip()
        if s_in and s_in != stored_masked:
            eff_key = s_in

    eff_base = normalize_base_url(base_url) if (base_url or "").strip() else (prof.get("base_url", "") if prof else "")
    eff_model = (model or "").strip() or (prof.get("model", "") if prof else "")
    return {
        "profile_id": prof["id"] if prof else "",
        "profile_name": prof["name"] if prof else "Custom",
        "preset": prof["preset"] if prof else "custom",
        "base_url": eff_base,
        "api_key": eff_key,
        "model": eff_model,
        "temperature": prof.get("temperature", 0.3) if prof else 0.3,
        "max_tokens": prof.get("max_tokens", 1024) if prof else 1024,
        "timeout_sec": prof.get("timeout_sec", 60.0) if prof else 60.0,
        "concurrency_default": prof.get("concurrency_default", 4) if prof else 4,
        "system_prompt": settings["system_prompt"],
    }

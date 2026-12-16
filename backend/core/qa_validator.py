import re
import unicodedata
from collections import Counter

TAG_RE = re.compile(r"</?(?:LSTag|hl|br|i|b|u|font)\b[^>]*>", re.I)
BR_NORM_RE = re.compile(r"<br\s*/?>", re.I)
TAG_STRIP_RE = re.compile(r"<[^>]+>")
PLACEHOLDER_RE = re.compile(
    r"\[(?:\d+%?|\[\d+\]|"
    r"(?:GEN|GLO|CAMP|LOW|WYR|SHA|CRE|SCL|HAG|GOB|DEN|ORI|END|INT|TUT|ACT|PLA|UND|COL|MOO|TWN|BGO|CTY|FOR|CRI|CRA|CHA|SYS|IE|Key|KEY|Hireling|Translate)[_:][^\]]+|"
    r"(?:Left|Right)(?:Stick|StickX|StickY|StickPress|Trigger|Bumper)|DPad\w+|Button\d+|Action\d+|Start|Select|Back|Cancel)\]"
    r"|%(?:\d+\$)?(?:\.\d+)?[sdif]|\{\d+\}"
)
POS_ARG_RE = re.compile(r"\[(\d+)\]")
OLD_TONE_RE = re.compile(
    r"\b(?![Qq]u|[Gg]i)[A-Za-zÀ-ỹĐđ]*?(?:o[àáảãạèéẻẽẹ]|u[ỳýỷỹỵ])(?![a-zà-ỹđ])\b",
    re.I,
)
CHET_TIET_RE = re.compile(r"\bchết tiệt\b", re.I)
QUAI_GI_RE = re.compile(r"\b(?:cái quái|quái gì|quái nào)\b", re.I)
MOT_CACH_RE = re.compile(r"\bmột cách\s+[a-zà-ỹ]", re.I)
FRENCH_QUOTES_RE = re.compile(r"[«»]")

KNOWN_UPSTREAM_MALFORMED_UIDS = {
    "h0c44de1bg7df4g4ea6g892bgbef986151f3a",
    "h704a2fe0g5cf9g4962gbd6dgcea6725d832b",
    "hbf602360g6cc3g48d8g855bg2f9add3d61be",
}


def _extract_tags(text: str) -> Counter:
    tags = []
    for m in TAG_RE.finditer(text or ""):
        t = m.group(0)
        if BR_NORM_RE.fullmatch(t):
            t = "<br>"
        tags.append(t)
    return Counter(tags)


def _extract_placeholders(text: str) -> Counter:
    return Counter(m.group(0) for m in PLACEHOLDER_RE.finditer(text or ""))


def visible_length(text: str) -> int:
    return len(PLACEHOLDER_RE.sub("", TAG_STRIP_RE.sub("", text or "")).strip())


def validate_translation(
    source_en: str,
    target_vi: str,
    handle: str = "",
    string_type: str = "TranslatedString",
    version: int = 1,
) -> dict:
    """Validate BG3 translation against source_en for tag/placeholder/FSString/NFC/anti-MT safety."""
    errors: list[dict] = []
    warnings: list[dict] = []
    src = source_en or ""
    tgt = target_vi or ""

    if version is not None and int(version) < 1:
        errors.append({"code": "INVALID_VERSION", "message": f"Version phải >= 1 (hiện tại: {version})."})

    if tgt and not unicodedata.is_normalized("NFC", tgt):
        warnings.append({"code": "NON_NFC", "message": "Văn bản không ở chuẩn Unicode UTF-8 NFC (sẽ tự chuẩn hóa khi lưu/xuất)."})

    if not tgt.strip():
        return {"ok": True, "errors": errors, "warnings": warnings, "ratio": 0.0, "en_len": visible_length(src), "vi_len": 0}

    # Tag parity
    if handle not in KNOWN_UPSTREAM_MALFORMED_UIDS:
        src_tags = _extract_tags(src)
        tgt_tags = _extract_tags(tgt)
        if src_tags != tgt_tags:
            missing = list((src_tags - tgt_tags).elements())
            extra = list((tgt_tags - src_tags).elements())
            errors.append({
                "code": "TAG_MISMATCH",
                "message": f"Lệch thẻ định dạng XML/LSTag — thiếu: {missing or 'không'}, thừa: {extra or 'không'}.",
            })

    # Placeholder parity ([1], [2], [GEN_...], {0}, %s)
    src_ph = _extract_placeholders(src)
    tgt_ph = _extract_placeholders(tgt)
    if src_ph != tgt_ph:
        missing = list((src_ph - tgt_ph).elements())
        extra = list((tgt_ph - src_ph).elements())
        errors.append({
            "code": "PLACEHOLDER_MISMATCH",
            "message": f"Lệch biến chèn — thiếu: {missing or 'không'}, thừa: {extra or 'không'}.",
        })

    # Extra explicit TranslatedFSString positional argument check
    if string_type == "TranslatedFSString":
        src_args = Counter(POS_ARG_RE.findall(src))
        tgt_args = Counter(POS_ARG_RE.findall(tgt))
        if src_args != tgt_args:
            errors.append({
                "code": "FSSTRING_ARG_MISMATCH",
                "message": f"TranslatedFSString sai tham số vị trí [1..N]: gốc={dict(src_args)} vs dịch={dict(tgt_args)}.",
            })

    # Soft editorial/typography warnings (never block valid saves)
    if OLD_TONE_RE.search(tgt):
        warnings.append({"code": "OLD_TONE", "message": "Có từ đặt dấu thanh kiểu cũ (nên dùng hóa, thủy, tòa, khóa)."})
    if CHET_TIET_RE.search(tgt):
        warnings.append({"code": "BANNED_MT_CALQUE", "message": "Phát hiện cụm dịch máy 'chết tiệt' — cân nhắc thay tự nhiên hơn."})
    if QUAI_GI_RE.search(tgt):
        warnings.append({"code": "BANNED_MT_CALQUE", "message": "Phát hiện cụm dịch máy 'quái gì / cái quái' — cân nhắc thay tự nhiên hơn."})
    if MOT_CACH_RE.search(tgt):
        warnings.append({"code": "MOT_CACH_FILLER", "message": "Phát hiện cụm 'một cách + tính từ' — kiểm tra có cần rút gọn không."})
    if FRENCH_QUOTES_RE.search(tgt):
        warnings.append({"code": "FRENCH_QUOTES", "message": "Nên dùng ngoặc kép chuẩn \"...\" thay vì « »."})

    en_len = visible_length(src)
    vi_len = visible_length(tgt)
    ratio = round(vi_len / en_len, 2) if en_len > 0 else 1.0
    if en_len >= 40 and ratio > 1.38:
        warnings.append({"code": "TOO_LONG", "message": f"Câu dịch hơi dài so với gốc ({ratio:.2f}x, mục tiêu ~1.05x–1.18x)."})

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "ratio": ratio,
        "en_len": en_len,
        "vi_len": vi_len,
    }

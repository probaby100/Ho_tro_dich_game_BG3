import struct
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape


LOCA_MAGIC = b"LOCA"


def read_loca_bytes(data: bytes, preserve_version: bool = True) -> dict[str, tuple[int, str]]:
    """Parse Larian binary .loca into {contentuid: (version, text)}."""
    if len(data) < 12 or data[:4] != LOCA_MAGIC:
        raise ValueError("Invalid LOCA magic header")
    num_entries, texts_off = struct.unpack_from("<II", data, 4)
    expected_off = 12 + num_entries * 70
    if texts_off != expected_off:
        raise ValueError(f"Unexpected LOCA texts offset: {texts_off} != {expected_off}")
    out: dict[str, tuple[int, str]] = {}
    off = 12
    tpos = texts_off
    for _ in range(num_entries):
        uid_b = data[off : off + 64].split(b"\x00", 1)[0]
        uid = uid_b.decode("ascii")
        version, byte_len = struct.unpack_from("<HI", data, off + 64)
        raw = data[tpos : tpos + byte_len]
        if raw.endswith(b"\x00"):
            raw = raw[:-1]
        text = raw.decode("utf-8", errors="replace")
        out[uid] = (int(version) if preserve_version else 1, text)
        off += 70
        tpos += byte_len
    return out


def read_loca_file(path: str | Path) -> dict[str, tuple[int, str]]:
    with open(path, "rb") as f:
        return read_loca_bytes(f.read())


def write_loca_bytes(entries: dict[str, tuple[int, str]]) -> bytes:
    """Serialize {contentuid: (version, text)} to Larian binary .loca (UTF-8 NFC)."""
    sorted_uids = sorted(entries.keys())
    num_entries = len(sorted_uids)
    texts_off = 12 + num_entries * 70
    header_parts = [struct.pack("<4sII", LOCA_MAGIC, num_entries, texts_off)]
    text_parts: list[bytes] = []
    for uid in sorted_uids:
        ver, text = entries[uid]
        uid_b = uid.encode("ascii")
        if len(uid_b) >= 64:
            raise ValueError(f"LOCA contentuid exceeds 63 bytes: {uid}")
        norm = unicodedata.normalize("NFC", text or "")
        raw = norm.encode("utf-8") + b"\x00"
        safe_ver = max(1, int(ver)) if ver is not None else 1
        header_parts.append(struct.pack("<64sHI", uid_b.ljust(64, b"\x00"), safe_ver & 0xFFFF, len(raw)))
        text_parts.append(raw)
    return b"".join(header_parts) + b"".join(text_parts)


def write_loca_file(path: str | Path, entries: dict[str, tuple[int, str]]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "wb") as f:
        f.write(write_loca_bytes(entries))


def read_larian_xml_bytes(data: bytes) -> dict[str, tuple[int, str]]:
    """Parse Larian <contentList><content contentuid='...' version='...'>...</content></contentList>."""
    root = ET.fromstring(data.decode("utf-8-sig"))
    out: dict[str, tuple[int, str]] = {}
    for elem in root.iter("content"):
        uid = elem.attrib.get("contentuid", "").strip()
        if not uid:
            continue
        try:
            ver = int(elem.attrib.get("version", "1"))
        except ValueError:
            ver = 1
        text = elem.text if elem.text is not None else ""
        # Handle edge case where nested unescaped tags slipped into XML
        if len(elem):
            inner = [text]
            for child in elem:
                inner.append(ET.tostring(child, encoding="unicode"))
            text = "".join(inner)
        out[uid] = (max(1, ver), unicodedata.normalize("NFC", text))
    return out


def write_larian_xml_bytes(entries: dict[str, tuple[int, str]]) -> bytes:
    """Serialize {contentuid: (version, text)} to canonical Larian XML with escaped <LSTag> & exact version."""
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<contentList>"]
    for uid in sorted(entries.keys()):
        ver, text = entries[uid]
        safe_ver = max(1, int(ver)) if ver is not None else 1
        norm = unicodedata.normalize("NFC", text or "")
        esc_text = escape(norm, {'"': "&quot;"})
        lines.append(f'\t<content contentuid="{uid}" version="{safe_ver}">{esc_text}</content>')
    lines.append("</contentList>\n")
    return "\n".join(lines).encode("utf-8")


def write_larian_xml_file(path: str | Path, entries: dict[str, tuple[int, str]]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "wb") as f:
        f.write(write_larian_xml_bytes(entries))

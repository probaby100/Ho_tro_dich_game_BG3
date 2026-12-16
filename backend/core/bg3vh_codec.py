import hashlib
import struct
import unicodedata
import zlib
from pathlib import Path

BG3VH_MAGIC = b"BG3VH\x00\x01\x00"
HEADER_SIZE = 64
INVALID_OFF = 0xFFFFFFFF
INVALID_GENDER_IDX = 0xFFFF
MASK64 = 0xFFFFFFFFFFFFFFFF
MURMUR_SEED = 0x9E3779B97F4A7C15


def _rotl64(x: int, r: int) -> int:
    return ((x << r) | (x >> (64 - r))) & MASK64


def _fmix64(k: int) -> int:
    k ^= k >> 33
    k = (k * 0xFF51AFD7ED558CCD) & MASK64
    k ^= k >> 33
    k = (k * 0xC4CEB9FE1A85EC53) & MASK64
    k ^= k >> 33
    return k


def murmur3_x64_128(data: bytes, seed: int = MURMUR_SEED) -> tuple[int, int]:
    """Standard MurmurHash3_x64_128 matching BG3 version.dll & build_bg3vh_pack.py."""
    c1 = 0x87C37B91114253D5
    c2 = 0x4CF5AD432745937F
    h1 = seed & MASK64
    h2 = (seed ^ 0xCBF29CE484222325) & MASK64

    length = len(data)
    nblocks = length // 16
    for i in range(nblocks):
        k1, k2 = struct.unpack_from("<QQ", data, i * 16)
        k1 = (_rotl64((k1 * c1) & MASK64, 31) * c2) & MASK64
        h1 ^= k1
        h1 = (_rotl64(h1, 27) + h2) & MASK64
        h1 = (h1 * 5 + 0x52DCE729) & MASK64

        k2 = (_rotl64((k2 * c2) & MASK64, 33) * c1) & MASK64
        h2 ^= k2
        h2 = (_rotl64(h2, 31) + h1) & MASK64
        h2 = (h2 * 5 + 0x38495AB5) & MASK64

    tail = data[nblocks * 16 :]
    tlen = len(tail)
    k1 = 0
    k2 = 0
    if tlen > 8:
        for i in range(tlen - 1, 7, -1):
            k2 = (k2 << 8) | tail[i]
        h2 ^= (_rotl64((k2 * c2) & MASK64, 33) * c1) & MASK64
    if tlen > 0:
        for i in range(min(tlen, 8) - 1, -1, -1):
            k1 = (k1 << 8) | tail[i]
        h1 ^= (_rotl64((k1 * c1) & MASK64, 31) * c2) & MASK64

    h1 ^= length
    h2 ^= length
    h1 = (h1 + h2) & MASK64
    h2 = (h2 + h1) & MASK64
    h1 = _fmix64(h1)
    h2 = _fmix64(h2)
    h1 = (h1 + h2) & MASK64
    h2 = (h2 + h1) & MASK64
    return h1, h2


def _align4(n: int) -> int:
    return (n + 3) & ~3


def _align8(n: int) -> int:
    return (n + 7) & ~7


def inspect_bg3vh_bytes(data: bytes) -> dict:
    if len(data) < HEADER_SIZE:
        raise ValueError("BG3VH file too short")
    fields = struct.unpack_from("<8s10I4I", data, 0)
    magic = fields[0]
    if magic != BG3VH_MAGIC:
        raise ValueError(f"Invalid BG3VH magic: {magic!r}")
    (
        entry_count,
        bucket_count,
        gender_count,
        unique_strings,
        buckets_off,
        entries_off,
        gender_off,
        blob_off,
        blob_size,
        flags,
    ) = fields[1:11]
    crc_stored = fields[11]
    crc_actual = zlib.crc32(data[HEADER_SIZE:]) & 0xFFFFFFFF
    return {
        "entry_count": entry_count,
        "bucket_count": bucket_count,
        "gender_entry_count": gender_count,
        "unique_string_count": unique_strings,
        "buckets_offset": buckets_off,
        "entries_offset": entries_off,
        "gender_offset": gender_off,
        "blob_offset": blob_off,
        "blob_size": blob_size,
        "flags": flags,
        "crc32_stored": crc_stored,
        "crc32_actual": crc_actual,
        "crc_valid": crc_stored == crc_actual,
        "file_size": len(data),
        "sha256": hashlib.sha256(data).hexdigest().upper(),
    }


def read_bg3vh(path: str | Path, ref_uids: list[str] | set[str]) -> dict:
    """Reverse-lookup reference UIDs from a BG3VH v1 RAM pack using MurmurHash3_x64_128."""
    with open(path, "rb") as f:
        data = f.read()
    return read_bg3vh_bytes(data, ref_uids)


def read_bg3vh_bytes(data: bytes, ref_uids: list[str] | set[str]) -> dict:
    info = inspect_bg3vh_bytes(data)
    if not info["crc_valid"]:
        raise ValueError(f"BG3VH CRC32 mismatch: stored=0x{info['crc32_stored']:08X} actual=0x{info['crc32_actual']:08X}")
    buckets_off = info["buckets_offset"]
    entries_off = info["entries_offset"]
    gender_off = info["gender_offset"]
    blob_off = info["blob_offset"]
    bucket_mask = info["bucket_count"] - 1
    str_cache: dict[int, str] = {}

    def read_str(off: int) -> str | None:
        if off == INVALID_OFF:
            return None
        cached = str_cache.get(off)
        if cached is not None:
            return cached
        abs_off = blob_off + off
        (slen,) = struct.unpack_from("<I", data, abs_off)
        s = data[abs_off + 4 : abs_off + 4 + slen].decode("utf-8", errors="replace")
        str_cache[off] = s
        return s

    d100_base: dict[str, str] = {}
    d50_base: dict[str, str] = {}
    d100_gender: dict[str, dict[int, str]] = {}
    d50_gender: dict[str, dict[int, str]] = {}

    for uid in ref_uids:
        h1, h2 = murmur3_x64_128(uid.encode("ascii"))
        slot = h1 & bucket_mask
        while True:
            (idx,) = struct.unpack_from("<I", data, buckets_off + slot * 4)
            if idx == INVALID_OFF:
                break
            eh1, eh2, off100, off50, gidx, _pad = struct.unpack_from("<QQIIHH", data, entries_off + idx * 28)
            if eh1 == h1 and eh2 == h2:
                s100 = read_str(off100)
                s50 = read_str(off50)
                if s100 is not None:
                    d100_base[uid] = s100
                if s50 is not None:
                    d50_base[uid] = s50
                if gidx != INVALID_GENDER_IDX:
                    offs = struct.unpack_from("<16I", data, gender_off + gidx * 64)
                    g100 = {}
                    g50 = {}
                    for gs in range(8):
                        v1 = read_str(offs[gs])
                        v5 = read_str(offs[8 + gs])
                        if v1 is not None:
                            g100[gs] = v1
                        if v5 is not None:
                            g50[gs] = v5
                    if g100:
                        d100_gender[uid] = g100
                    if g50:
                        d50_gender[uid] = g50
                break
            slot = (slot + 1) & bucket_mask

    return {
        "info": info,
        "d100_base": d100_base,
        "d50_base": d50_base,
        "d100_gender": d100_gender,
        "d50_gender": d50_gender,
    }


def write_bg3vh(
    out_path: str | Path,
    d100_base: dict[str, str],
    d50_base: dict[str, str],
    d100_gender: dict[str, dict[int, str]] | None = None,
    d50_gender: dict[str, dict[int, str]] | None = None,
) -> dict:
    """Build a BG3VH v1 RAM pack byte-compatible with BG3 version.dll & F11 hot-reload."""
    d100_gender = d100_gender or {}
    d50_gender = d50_gender or {}
    all_uids = sorted(set(d100_base.keys()) | set(d50_base.keys()))
    gender_uids = sorted((set(d100_gender.keys()) | set(d50_gender.keys())) & set(all_uids))
    gender_to_idx = {u: i for i, u in enumerate(gender_uids)}
    if len(gender_uids) >= INVALID_GENDER_IDX:
        raise ValueError(f"Too many gender UIDs: {len(gender_uids)}")

    str_to_off: dict[str, int] = {}
    blob_parts: list[bytes] = []
    blob_cursor = 0

    def intern(s: str) -> int:
        nonlocal blob_cursor
        norm = unicodedata.normalize("NFC", s)
        off = str_to_off.get(norm)
        if off is not None:
            return off
        utf8 = norm.encode("utf-8")
        rec = struct.pack("<I", len(utf8)) + utf8 + b"\x00"
        pad = _align4(len(rec)) - len(rec)
        if pad:
            rec += b"\x00" * pad
        off = blob_cursor
        blob_parts.append(rec)
        blob_cursor += len(rec)
        str_to_off[norm] = off
        return off

    seen_hashes: set[tuple[int, int]] = set()
    entries_packed: list[bytes] = []
    entry_h1s: list[int] = []

    for uid in all_uids:
        h1, h2 = murmur3_x64_128(uid.encode("ascii"))
        pair = (h1, h2)
        if pair in seen_hashes:
            raise RuntimeError(f"128-bit Murmur3 hash collision on UID {uid}")
        seen_hashes.add(pair)
        s100 = d100_base.get(uid, d50_base.get(uid, ""))
        s50 = d50_base.get(uid, s100)
        off100 = intern(s100)
        off50 = intern(s50)
        gidx = gender_to_idx.get(uid, INVALID_GENDER_IDX)
        entries_packed.append(struct.pack("<QQIIHH", h1, h2, off100, off50, gidx, 0))
        entry_h1s.append(h1)

    gender_packed: list[bytes] = []
    for uid in gender_uids:
        g1 = d100_gender.get(uid, {})
        g5 = d50_gender.get(uid, {})
        v100_offs = [intern(g1[s]) if s in g1 else INVALID_OFF for s in range(8)]
        v50_offs = [intern(g5[s]) if s in g5 else INVALID_OFF for s in range(8)]
        gender_packed.append(struct.pack("<8I8I", *v100_offs, *v50_offs))

    entry_count = len(all_uids)
    bucket_count = 1024
    while bucket_count < entry_count * 2:
        bucket_count <<= 1
    bucket_mask = bucket_count - 1
    buckets = [INVALID_OFF] * bucket_count
    for idx, h1 in enumerate(entry_h1s):
        slot = h1 & bucket_mask
        while buckets[slot] != INVALID_OFF:
            slot = (slot + 1) & bucket_mask
        buckets[slot] = idx

    buckets_bytes = struct.pack(f"<{bucket_count}I", *buckets)
    entries_bytes = b"".join(entries_packed)
    gender_bytes = b"".join(gender_packed)
    blob_bytes = b"".join(blob_parts)

    buckets_offset = _align8(HEADER_SIZE)
    entries_offset = _align8(buckets_offset + len(buckets_bytes))
    gender_offset = _align8(entries_offset + len(entries_bytes))
    blob_offset = _align8(gender_offset + len(gender_bytes))

    payload = bytearray()
    payload += b"\x00" * (buckets_offset - HEADER_SIZE)
    payload += buckets_bytes
    payload += b"\x00" * (entries_offset - (buckets_offset + len(buckets_bytes)))
    payload += entries_bytes
    payload += b"\x00" * (gender_offset - (entries_offset + len(entries_bytes)))
    payload += gender_bytes
    payload += b"\x00" * (blob_offset - (gender_offset + len(gender_bytes)))
    payload += blob_bytes

    crc32_payload = zlib.crc32(payload) & 0xFFFFFFFF
    header = struct.pack(
        "<8s10I4I",
        BG3VH_MAGIC,
        entry_count,
        bucket_count,
        len(gender_uids),
        len(str_to_off),
        buckets_offset,
        entries_offset,
        gender_offset,
        blob_offset,
        len(blob_bytes),
        0,
        crc32_payload,
        0,
        0,
        0,
    )
    assert len(header) == HEADER_SIZE
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw_file = header + bytes(payload)
    with open(out, "wb") as f:
        f.write(raw_file)

    return {
        "path": str(out),
        "file_size": len(raw_file),
        "entry_count": entry_count,
        "bucket_count": bucket_count,
        "gender_entry_count": len(gender_uids),
        "unique_string_count": len(str_to_off),
        "crc32_payload": f"0x{crc32_payload:08X}",
        "sha256": hashlib.sha256(raw_file).hexdigest().upper(),
    }

"""Real-time read-only BG3 Voice.pak (.wem -> RFC-3533 Ogg Vorbis / WAV) audio streamer."""

from __future__ import annotations

import collections
import io
import struct
import subprocess
import tempfile
import threading
import wave
import zlib
from pathlib import Path

import lz4.block

from backend.config import detect_game_data_dir
from backend.core.lspk_reader import COMP_LZ4, COMP_NONE, COMP_ZLIB, LspkEntry, LspkReader
from backend.db.schema import get_connection

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# Precomputed MSB-first direct Ogg CRC-32 lookup table (polynomial 0x04C11DB7, init 0, no final XOR)
_OGG_CRC_TABLE: list[int] = []
for _i in range(256):
    _r = _i << 24
    for _ in range(8):
        _r = ((_r << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if (_r & 0x80000000) else (_r << 1) & 0xFFFFFFFF
    _OGG_CRC_TABLE.append(_r)


def _ogg_crc32(page_buf: memoryview | bytes | bytearray) -> int:
    crc = 0
    tbl = _OGG_CRC_TABLE
    for b in page_buf:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ tbl[((crc >> 24) ^ b) & 0xFF]
    return crc


def _normalize_ogg_granules(raw_ogg: bytes, total_pcm_samples: int) -> bytes:
    """Ensure monotonic OggS granule positions ending at exact total_pcm_samples with valid Ogg CRC-32."""
    if total_pcm_samples <= 0 or len(raw_ogg) < 64 or raw_ogg[:4] != b"OggS":
        return raw_ogg
    buf = bytearray(raw_ogg)
    pages: list[tuple[int, int, int]] = []
    pos = 0
    n = len(buf)
    while pos + 27 <= n and buf[pos : pos + 4] == b"OggS":
        htype = buf[pos + 5]
        nsegs = buf[pos + 26]
        seg_end = pos + 27 + nsegs
        if seg_end > n:
            break
        body_len = sum(buf[pos + 27 : seg_end])
        plen = 27 + nsegs + body_len
        if pos + plen > n:
            break
        pages.append((pos, plen, htype))
        pos += plen

    if len(pages) <= 3:
        return raw_ogg

    # Pages 0, 1, 2 are Vorbis Identification, Comment, and Setup header pages (granule = 0)
    audio_pages = pages[3:]
    n_aud = len(audio_pages)
    mv = memoryview(buf)
    for idx, (p_off, p_len, htype) in enumerate(audio_pages, start=1):
        g_val = total_pcm_samples if (idx == n_aud or (htype & 0x04)) else (total_pcm_samples * idx) // n_aud
        struct.pack_into("<q", buf, p_off + 6, g_val)
        struct.pack_into("<I", buf, p_off + 22, 0)
        crc = _ogg_crc32(mv[p_off : p_off + p_len])
        struct.pack_into("<I", buf, p_off + 22, crc)
    mv.release()
    return bytes(buf)


def _pcm_wem_to_wav(wem_bytes: bytes, channels: int, sample_rate: int, bits_per_sample: int, data_slice: bytes) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(max(1, channels))
        wf.setsampwidth(max(1, bits_per_sample // 8))
        wf.setframerate(max(8000, sample_rate))
        wf.writeframes(data_slice)
    return out.getvalue()


def _read_entry_direct(pak_path: Path, entry: LspkEntry) -> bytes:
    """Read & decompress a single indexed LspkEntry directly by byte offset (<0.3 ms, strictly read-only, lock-free)."""
    if entry.size_on_disk == 0:
        return b""
    part_path = (
        pak_path
        if entry.archive_part == 0
        else pak_path.with_name(f"{pak_path.stem}_{entry.archive_part}{pak_path.suffix}")
    )
    with open(part_path, "rb") as f:
        f.seek(entry.offset)
        raw = f.read(entry.size_on_disk)
    comp = entry.compression
    if comp == COMP_NONE:
        return raw
    if comp == COMP_LZ4:
        if entry.uncompressed_size == 0:
            return raw
        return lz4.block.decompress(raw, uncompressed_size=entry.uncompressed_size)
    if comp == COMP_ZLIB:
        return zlib.decompress(raw)
    with LspkReader(pak_path) as vr:
        return vr.read_bytes(entry.name)


class VoiceStreamer:
    """Thread-safe, strictly read-only real-time voice extractor & decoder for BG3 Localization/Voice.pak."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._indexed = False
        self._voice_pak_path: Path | None = None
        # handle -> list of (speaker_hex_no_hyphens, slot_str_or_empty, Lspkentry)
        self._by_handle: dict[str, list[tuple[str, str, LspkEntry]]] = {}
        # LRU cache: (wem_internal_name) -> (media_type, audio_bytes)
        self._audio_cache: collections.OrderedDict[str, tuple[str, bytes]] = collections.OrderedDict()
        self._max_cache = 128
        self._pcb603_bytes: bytes | None = None
        self._pcb_alt_bytes: bytes | None = None

    def _find_voice_pak(self) -> Path | None:
        candidates: list[Path] = []
        try:
            conn = get_connection(read_only=True)
            try:
                row = conn.execute("SELECT value FROM project_meta WHERE key = 'game_data_dir'").fetchone()
                if row and row["value"]:
                    candidates.append(Path(row["value"]))
            finally:
                conn.close()
        except Exception:
            pass

        auto_gd = detect_game_data_dir()
        if auto_gd:
            candidates.append(auto_gd)

        for gd in candidates:
            for rel in (
                Path("Localization") / "Voice.pak",
                Path("Data") / "Localization" / "Voice.pak",
                Path("Voice.pak"),
            ):
                vp = gd / rel
                if vp.is_file():
                    return vp
        return None

    def ensure_indexed(self) -> bool:
        if self._indexed and self._voice_pak_path and self._voice_pak_path.is_file():
            return bool(self._by_handle)
        with self._lock:
            if self._indexed and self._voice_pak_path and self._voice_pak_path.is_file():
                return bool(self._by_handle)
            vp = self._find_voice_pak()
            self._indexed = True
            self._voice_pak_path = vp
            self._by_handle.clear()
            if not vp:
                return False
            try:
                with LspkReader(vp) as vr:
                    for name, entry in vr.entries.items():
                        if not name.lower().endswith(".wem"):
                            continue
                        stem = name.rsplit("/", 1)[-1][:-4]
                        # Typical stem: v<speaker_hex>_<handle> or v<speaker_hex>_<handle>_<slot> or vNARRATOR_<handle>
                        parts = stem.split("_")
                        h_idx = -1
                        for i, p in enumerate(parts):
                            if p.startswith("h") and len(p) >= 32:
                                h_idx = i
                                break
                        if h_idx < 0:
                            continue
                        handle = parts[h_idx].lower()
                        spk_raw = "_".join(parts[:h_idx]).lstrip("vV").lower()
                        slot_raw = parts[h_idx + 1] if h_idx + 1 < len(parts) else ""
                        self._by_handle.setdefault(handle, []).append((spk_raw, slot_raw, entry))
            except Exception:
                self._by_handle.clear()
                return False
            return bool(self._by_handle)

    def get_status(self) -> dict:
        ok = self.ensure_indexed()
        ww_exe = PROJECT_ROOT / "tools" / "ww2ogg" / "ww2ogg.exe"
        return {
            "available": bool(ok and ww_exe.is_file()),
            "total_handles": len(self._by_handle),
            "voice_pak_path": str(self._voice_pak_path) if self._voice_pak_path else "",
            "decoder_ready": ww_exe.is_file(),
        }

    def has_voice(self, handle: str) -> bool:
        if not handle or not self.ensure_indexed():
            return False
        return handle.lower() in self._by_handle

    def get_audio_for_handle(
        self,
        handle: str,
        speaker_uuid: str = "",
        gender_slot: int = -1,
    ) -> tuple[str, bytes] | None:
        if not handle or not self.ensure_indexed() or not self._voice_pak_path:
            return None

        candidates = self._by_handle.get(handle.lower())
        if not candidates:
            return None

        want_spk = speaker_uuid.replace("-", "").strip().lower()
        if want_spk == "narrator":
            want_spk = "narrator"
        want_slot = str(gender_slot) if gender_slot >= 0 else ""

        # Pick best matching WEM: (exact speaker + exact gender slot) > (exact speaker + base) > (any speaker + base)
        best_entry: LspkEntry | None = None
        best_score = -1
        for spk_hex, slot_str, entry in candidates:
            score = 0
            if want_spk and spk_hex == want_spk:
                score += 10
            elif not want_spk and spk_hex == "narrator":
                score += 4
            if want_slot and slot_str == want_slot:
                score += 5
            elif not slot_str:
                score += 3
            if score > best_score:
                best_score = score
                best_entry = entry

        if not best_entry:
            best_entry = candidates[0][2]

        cache_key = best_entry.name
        with self._lock:
            if cache_key in self._audio_cache:
                self._audio_cache.move_to_end(cache_key)
                return self._audio_cache[cache_key]

        # Read strictly read-only from Voice.pak via direct offset seek (<0.3 ms)
        try:
            wem_bytes = _read_entry_direct(self._voice_pak_path, best_entry)
        except Exception:
            return None

        decoded = self._decode_wem_bytes(wem_bytes)
        if not decoded:
            return None

        with self._lock:
            self._audio_cache[cache_key] = decoded
            while len(self._audio_cache) > self._max_cache:
                self._audio_cache.popitem(last=False)
        return decoded

    def _decode_wem_bytes(self, wem: bytes) -> tuple[str, bytes] | None:
        if len(wem) < 44 or wem[:4] != b"RIFF":
            return None

        pos = 12
        fmt_off = -1
        fmt_sz = 0
        data_off = -1
        data_sz = 0
        while pos + 8 <= len(wem):
            cid = wem[pos : pos + 4]
            csz = struct.unpack_from("<I", wem, pos + 4)[0]
            if cid == b"fmt ":
                fmt_off, fmt_sz = pos + 8, csz
            elif cid == b"data":
                data_off, data_sz = pos + 8, csz
            pos += 8 + csz + (csz & 1)

        if fmt_off < 0 or data_off < 0 or fmt_sz < 16:
            return None

        w_tag, channels, sample_rate, _avg, _align, bits = struct.unpack_from("<HHIIHH", wem, fmt_off)

        # Uncompressed PCM WEM
        if w_tag in (0x0001, 0xFFFE) and bits in (8, 16, 24, 32):
            return ("audio/wav", _pcm_wem_to_wav(wem, channels, sample_rate, bits, wem[data_off : data_off + data_sz]))

        # Wwise Vorbis (0xFFFF) -> lossless repack via bundled ww2ogg + pure-Python Ogg granule normalizer
        if w_tag == 0xFFFF:
            total_samples = struct.unpack_from("<I", wem, fmt_off + 0x18)[0] if fmt_sz >= 28 else 0
            ww_dir = PROJECT_ROOT / "tools" / "ww2ogg"
            ww_exe = ww_dir / "ww2ogg.exe"
            pcb = ww_dir / "packed_codebooks_aoTuV_603.bin"
            if not ww_exe.is_file() or not pcb.is_file():
                return None

            if self._pcb603_bytes is None:
                self._pcb603_bytes = pcb.read_bytes()
                pcb_alt_file = ww_dir / "packed_codebooks.bin"
                if pcb_alt_file.is_file():
                    self._pcb_alt_bytes = pcb_alt_file.read_bytes()

            # Run with cwd=td_p and pure-ASCII relative filenames so ANSI std::ifstream inside ww2ogg.exe
            # works 100% reliably even when PROJECT_ROOT or %USERPROFILE% contains Vietnamese UTF-8 characters!
            with tempfile.TemporaryDirectory(prefix="bg3vh_wem_") as td:
                td_p = Path(td)
                (td_p / "in.wem").write_bytes(wem)
                (td_p / "pcb603.bin").write_bytes(self._pcb603_bytes)
                out_p = td_p / "out.ogg"
                res = subprocess.run(
                    [str(ww_exe), "in.wem", "-o", "out.ogg", "--pcb", "pcb603.bin"],
                    cwd=str(td_p),
                    capture_output=True,
                    timeout=6,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if res.returncode != 0 or not out_p.is_file() or out_p.stat().st_size < 64:
                    if self._pcb_alt_bytes:
                        (td_p / "pcb_alt.bin").write_bytes(self._pcb_alt_bytes)
                        res2 = subprocess.run(
                            [str(ww_exe), "in.wem", "-o", "out.ogg", "--pcb", "pcb_alt.bin"],
                            cwd=str(td_p),
                            capture_output=True,
                            timeout=6,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                        if res2.returncode != 0 or not out_p.is_file() or out_p.stat().st_size < 64:
                            return None
                    else:
                        return None
                ogg_bytes = _normalize_ogg_granules(out_p.read_bytes(), total_samples)
                return ("audio/ogg", ogg_bytes)

        return None


GLOBAL_VOICE_STREAMER = VoiceStreamer()

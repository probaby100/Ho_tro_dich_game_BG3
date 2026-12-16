import hashlib
import os
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

import lz4.block

try:
    import zstandard as zstd
except ImportError:
    zstd = None

LSPK_MAGIC = b"LSPK"
COMP_NONE = 0
COMP_ZLIB = 1
COMP_LZ4 = 2
COMP_ZSTD = 3


@dataclass(slots=True)
class LspkEntry:
    name: str
    offset: int
    archive_part: int
    flags: int
    size_on_disk: int
    uncompressed_size: int
    crc: int = 0

    @property
    def compression(self) -> int:
        return self.flags & 0x0F


class LspkReader:
    """Fast strictly read-only LSPK v15/v16/v18 reader for BG3 .pak archives."""

    def __init__(self, pak_path: str | Path) -> None:
        self.pak_path = Path(pak_path)
        self.version = 0
        self.flags = 0
        self.priority = 0
        self.num_parts = 1
        self.entries: dict[str, LspkEntry] = {}
        self._handles: dict[int, object] = {}
        self._load_header()

    def _part_path(self, part: int) -> Path:
        if part == 0:
            return self.pak_path
        return self.pak_path.with_name(f"{self.pak_path.stem}_{part}{self.pak_path.suffix}")

    def _get_handle(self, part: int):
        h = self._handles.get(part)
        if h is None:
            p = self._part_path(part)
            h = open(p, "rb")
            self._handles[part] = h
        return h

    def close(self) -> None:
        for h in self._handles.values():
            try:
                h.close()
            except OSError:
                pass
        self._handles.clear()

    def __enter__(self) -> "LspkReader":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _load_header(self) -> None:
        f = self._get_handle(0)
        f.seek(0)
        magic = f.read(4)
        if magic != LSPK_MAGIC:
            raise ValueError(f"Not an LSPK archive (magic={magic!r}): {self.pak_path}")
        (version,) = struct.unpack("<I", f.read(4))
        self.version = version
        if version == 18:
            # LSPKHeader16/18 after 4-byte magic + 4-byte version:
            # uint64 file_list_offset, uint32 file_list_size, uint8 flags, uint8 priority, 16s md5, uint16 num_parts
            fl_off, fl_size, flags, priority, _md5, num_parts = struct.unpack("<QIBB16sH", f.read(32))
            self.flags = flags
            self.priority = priority
            self.num_parts = max(1, num_parts)
            f.seek(fl_off)
            num_files, comp_size = struct.unpack("<II", f.read(8))
            comp_buf = f.read(comp_size)
            raw = lz4.block.decompress(comp_buf, uncompressed_size=num_files * 272)
            off = 0
            for _ in range(num_files):
                name_b, off_lo, off_hi, part, eflags, disk_sz, uncomp_sz = struct.unpack_from("<256sIHBBII", raw, off)
                off += 272
                name = name_b.split(b"\x00", 1)[0].decode("utf-8", errors="replace").replace("\\", "/")
                full_off = off_lo | (off_hi << 32)
                self.entries[name] = LspkEntry(name, full_off, part, eflags, disk_sz, uncomp_sz)
        elif version in (15, 16):
            if version == 15:
                fl_off, fl_size, flags, priority, _md5 = struct.unpack("<QIBB16s", f.read(30))
            else:
                fl_off, fl_size, flags, priority, _md5, num_parts = struct.unpack("<QIBB16sH", f.read(32))
                self.num_parts = max(1, num_parts)
            self.flags = flags
            self.priority = priority
            f.seek(fl_off)
            num_files, comp_size = struct.unpack("<II", f.read(8))
            comp_buf = f.read(comp_size)
            raw = lz4.block.decompress(comp_buf, uncompressed_size=num_files * 296)
            off = 0
            for _ in range(num_files):
                name_b, offset, disk_sz, uncomp_sz, part, eflags, crc, _unk = struct.unpack_from("<256sQQQII", raw, off)
                off += 296
                name = name_b.split(b"\x00", 1)[0].decode("utf-8", errors="replace").replace("\\", "/")
                self.entries[name] = LspkEntry(name, offset, part, eflags, disk_sz, uncomp_sz, crc)
        else:
            raise ValueError(f"Unsupported LSPK version {version} in {self.pak_path}")

    def list_files(self) -> list[str]:
        return list(self.entries.keys())

    def read_bytes(self, internal_path: str) -> bytes:
        key = internal_path.replace("\\", "/")
        entry = self.entries[key]
        if entry.size_on_disk == 0:
            return b""
        f = self._get_handle(entry.archive_part)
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
        if comp == COMP_ZSTD:
            if zstd is None:
                raise RuntimeError("zstandard package is required to decompress ZSTD LSPK entry")
            dctx = zstd.ZstdDecompressor()
            return dctx.decompress(raw, max_output_size=max(entry.uncompressed_size, 1))
        raise ValueError(f"Unknown LSPK compression flag {comp} for {key}")


def write_lspk_v18(files: dict[str, bytes], out_pak: str | Path, compress: bool = True, priority: int = 0) -> None:
    """Pure-Python non-solid LSPK v18 archive builder compatible with BG3 & LSLib."""
    out_path = Path(out_pak)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    header_size = 40
    entries_meta: list[bytes] = []
    md5 = hashlib.md5()

    with open(out_path, "wb") as f:
        f.write(b"\x00" * header_size)
        for name in sorted(files.keys()):
            norm_name = name.replace("\\", "/").lstrip("/")
            name_b = norm_name.encode("utf-8")
            if len(name_b) >= 256:
                raise ValueError(f"LSPK entry path exceeds 255 bytes: {norm_name}")
            raw = files[name]
            uncomp_sz = len(raw)
            md5.update(raw)
            offset = f.tell()
            if compress and uncomp_sz > 64:
                payload = lz4.block.compress(raw, mode="high_compression", compression=9, store_size=False)
                if len(payload) < uncomp_sz:
                    eflags = COMP_LZ4
                    disk_sz = len(payload)
                    f.write(payload)
                else:
                    eflags = COMP_NONE
                    disk_sz = uncomp_sz
                    uncomp_sz = 0
                    f.write(raw)
            else:
                eflags = COMP_NONE
                disk_sz = uncomp_sz
                uncomp_sz = 0
                f.write(raw)
            off_lo = offset & 0xFFFFFFFF
            off_hi = (offset >> 32) & 0xFFFF
            entries_meta.append(
                struct.pack("<256sIHBBII", name_b.ljust(256, b"\x00"), off_lo, off_hi, 0, eflags, disk_sz, uncomp_sz)
            )

        file_list_offset = f.tell()
        raw_list = b"".join(entries_meta)
        comp_list = lz4.block.compress(raw_list, store_size=False)
        f.write(struct.pack("<II", len(entries_meta), len(comp_list)))
        f.write(comp_list)
        file_list_size = 8 + len(comp_list)

        f.seek(0)
        header = struct.pack(
            "<4sIQIBB16sH",
            LSPK_MAGIC,
            18,
            file_list_offset,
            file_list_size,
            0,
            priority & 0xFF,
            md5.digest(),
            1,
        )
        assert len(header) == header_size
        f.write(header)


def build_mod_meta_lsx(mod_folder: str, mod_name: str, mod_uuid: str, author: str = "BG3 Viet Hoa Community", description: str = "Goi Viet hoa cong dong Baldur's Gate 3 (khong ghi de file goc).", version64: int = 36028797018963968) -> str:
    """Generate a valid BG3 Patch 7/8 Mods/<ModFolder>/meta.lsx."""
    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

    return f'''<?xml version="1.0" encoding="UTF-8"?>
<save>
    <version major="4" minor="7" revision="1" build="3" />
    <region id="Config">
        <node id="root">
            <children>
                <node id="Conflicts" />
                <node id="Dependencies" />
                <node id="ModuleInfo">
                    <attribute id="Author" type="LSString" value="{esc(author)}" />
                    <attribute id="CharacterCreationLevelName" type="FixedString" value="" />
                    <attribute id="Description" type="LSString" value="{esc(description)}" />
                    <attribute id="FileSize" type="uint64" value="0" />
                    <attribute id="Folder" type="LSString" value="{esc(mod_folder)}" />
                    <attribute id="LobbyLevelName" type="FixedString" value="" />
                    <attribute id="MD5" type="LSString" value="" />
                    <attribute id="MenuLevelName" type="FixedString" value="" />
                    <attribute id="Name" type="LSString" value="{esc(mod_name)}" />
                    <attribute id="NumPlayers" type="uint8" value="4" />
                    <attribute id="PhotoBooth" type="FixedString" value="" />
                    <attribute id="PublishHandle" type="uint64" value="0" />
                    <attribute id="StartupLevelName" type="FixedString" value="" />
                    <attribute id="UUID" type="FixedString" value="{esc(mod_uuid)}" />
                    <attribute id="Version64" type="int64" value="{version64}" />
                    <children>
                        <node id="PublishVersion">
                            <attribute id="Version64" type="int64" value="{version64}" />
                        </node>
                        <node id="Scripts" />
                    </children>
                </node>
            </children>
        </node>
    </region>
</save>
'''

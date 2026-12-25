"""Pure-Python read-only BG3 VirtualTexture (.gts/.gtp) level map extractor."""

from __future__ import annotations

import io
import struct
from pathlib import Path
from PIL import Image

from backend.core.lspk_reader import LspkReader

# Exact WorldMapMetaData specs (gtex_hash, center_x, center_z, world_w, world_h, z_crop_min)
ACT_VTEX_MAP_SPECS: dict[str, tuple[str, float, float, float, float, float | None]] = {
    "TUT_Avernus_C": ("85af7c60b106403940fb30f74516a420", -75.48411, -376.15527, 485.79962, 198.19984, None),
    "WLD_Main_A": ("cd38741a8c98fdcca943ac9fa9bf6e64", 127.60, 388.06, 645.20, 542.20, None),
    "UND_Underdark": ("a0bc9d996450a448ee04dce6c73b471f", 33.74, -300.76, 337.53, 548.68, 0.77),
    "CRE_Main_A": ("11a23084ce330af6d7f8e120ebd6de23", 61.50, 73.31, 1134.90, 1171.70, None),
    "SCL_Main_A": ("589552f3b92420951d51525920b1d5d7", -78.15, 61.40, 549.00, 666.80, None),
    "CTY_Main_A": ("448b252cdb048764c9033bc679022aff", -62.86548, -106.38596, 608.0999, 406.73306, None),
    "CAMP_Main_A": ("c7ea23bcd017d3a407c08005d1c53a6a", 0.0, 0.0, 110.0, 100.0, None),
}


def _fastlz_decompress(data: bytes) -> bytes:
    if not data:
        return b""
    lvl = (data[0] >> 5) + 1
    out = bytearray()
    ip = 0
    n = len(data)
    first = True
    if lvl == 1:
        while ip < n:
            ctrl = data[ip]
            ip += 1
            if first:
                ctrl &= 31
                first = False
            if ctrl >= 32:
                length = (ctrl >> 5) - 1
                ofs = (ctrl & 31) << 8
                if length == 6:
                    length += data[ip]
                    ip += 1
                ofs += data[ip]
                ip += 1
                length += 3
                ref = len(out) - ofs - 1
                for _ in range(length):
                    out.append(out[ref])
                    ref += 1
            else:
                length = ctrl + 1
                out.extend(data[ip : ip + length])
                ip += length
    else:
        while ip < n:
            ctrl = data[ip]
            ip += 1
            if first:
                ctrl &= 31
                first = False
            if ctrl >= 32:
                length = (ctrl >> 5) - 1
                ofs = (ctrl & 31) << 8
                if length == 6:
                    while True:
                        code = data[ip]
                        ip += 1
                        length += code
                        if code != 255:
                            break
                code = data[ip]
                ip += 1
                ofs += code
                if code == 255 and (ofs - 255) == (31 << 8):
                    ofs = ((data[ip] << 8) + data[ip + 1]) + 8191
                    ip += 2
                length += 3
                ref = len(out) - ofs - 1
                for _ in range(length):
                    out.append(out[ref])
                    ref += 1
            else:
                length = ctrl + 1
                out.extend(data[ip : ip + length])
                ip += length
    return bytes(out)


def _make_bc3_dds(w: int, h: int, payload: bytes) -> bytes:
    hdr = bytearray(128)
    hdr[0:4] = b"DDS "
    struct.pack_into("<7I", hdr, 4, 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000, h, w, len(payload), 0, 1)
    struct.pack_into("<2I4s5I", hdr, 76, 32, 0x4, b"DXT5", 0, 0, 0, 0, 0)
    struct.pack_into("<I", hdr, 108, 0x1000)
    return bytes(hdr) + payload


def extract_act_maps_from_vtex(game_data_dir: str | Path, maps_out_dir: str | Path) -> int:
    """Extract real in-game BG3 Act level maps from VirtualTextures.pak (strictly read-only)."""
    vt_pak = Path(game_data_dir) / "VirtualTextures.pak"
    out_dir = Path(maps_out_dir)
    if not vt_pak.is_file():
        return 0
    out_dir.mkdir(parents=True, exist_ok=True)

    extracted = 0
    gts_cache: dict[str, bytes] = {}
    gtp_cache: dict[str, bytes] = {}

    with LspkReader(vt_pak) as vr:
        for map_key, (gtex_hash, _cx, _cz, _ww, _wh, y_frac) in ACT_VTEX_MAP_SPECS.items():
            out_png = out_dir / f"act_{map_key}.png"
            if out_png.is_file():
                extracted += 1
                continue
            try:
                shard = gtex_hash[0].lower()
                gts_path = f"Generated/Public/VirtualTextures/Albedo_Normal_Physical_{shard}.gts"
                if gts_path not in gts_cache:
                    gts_cache[gts_path] = vr.read_bytes(gts_path)
                gts = gts_cache[gts_path]

                _m, _v, _u, _g, n_layers, _lo, n_levels, levels_off, tw, th, tb = struct.unpack_from(
                    "<4sII16sIQIQIII", gts, 0
                )
                num_flat = struct.unpack_from("<I", gts, 0x44)[0]
                flat_off = struct.unpack_from("<Q", gts, 0x48)[0]
                page_size, _num_pfs, pfs_off = struct.unpack_from("<IIQ", gts, 0x80)
                fcc_size, fcc_off = struct.unpack_from("<II", gts, 0x90)
                inner_w = tw - 2 * tb
                inner_h = th - 2 * tb

                fcc = gts[fcc_off : fcc_off + fcc_size]
                pos = fcc.find(gtex_hash.encode("utf-16-le"))
                if pos < 0:
                    continue
                window = fcc[pos : pos + 260]

                def _tag_u32(tag: bytes) -> int:
                    p = window.find(tag)
                    return struct.unpack_from("<I", window, p + 8)[0]

                px_w = _tag_u32(b"WDTH")
                px_h = _tag_u32(b"HGHT")
                px_x = _tag_u32(b"XXXX")
                px_y = _tag_u32(b"YYYY")

                mip = 0
                while mip + 1 < n_levels and max(px_w >> mip, px_h >> mip) > 2200 * 1.45:
                    mip += 1

                lw, lh, loff = struct.unpack_from("<IIQ", gts, levels_off + mip * 16)
                mip_x, mip_y = px_x >> mip, px_y >> mip
                mip_w, mip_h = max(1, px_w >> mip), max(1, px_h >> mip)
                tx0, ty0 = mip_x // inner_w, mip_y // inner_h
                tx1 = (mip_x + mip_w + inner_w - 1) // inner_w
                ty1 = (mip_y + mip_h + inner_h - 1) // inner_h

                pf_names: dict[int, str] = {}
                tile_cache: dict[int, Image.Image | None] = {}

                canvas = Image.new("RGBA", ((tx1 - tx0) * inner_w, (ty1 - ty0) * inner_h), (0, 0, 0, 0))
                expected_bc3 = (tw // 4) * (th // 4) * 16

                for ty in range(ty0, ty1):
                    if ty < 0 or ty >= lh:
                        continue
                    for tx in range(tx0, tx1):
                        if tx < 0 or tx >= lw:
                            continue
                        tid = struct.unpack_from("<I", gts, loff + ((ty * lw + tx) * n_layers) * 4)[0]
                        if (tid & 0x80000000) or tid >= num_flat:
                            continue
                        if tid not in tile_cache:
                            pf_idx, page_idx, chunk_idx, _, _, _ = struct.unpack_from("<HHHHHH", gts, flat_off + tid * 12)
                            if pf_idx not in pf_names:
                                raw_nm = gts[pfs_off + pf_idx * 536 : pfs_off + pf_idx * 536 + 512]
                                pf_names[pf_idx] = raw_nm.decode("utf-16-le", "ignore").split("\x00", 1)[0]
                            gtp_key = f"Generated/Public/VirtualTextures/{pf_names[pf_idx]}"
                            if gtp_key not in gtp_cache:
                                gtp_cache[gtp_key] = vr.read_bytes(gtp_key)
                            gtp = gtp_cache[gtp_key]
                            page_base = page_idx * page_size
                            hdr_skip = 24 if page_idx == 0 else 0
                            num_chunks = struct.unpack_from("<I", gtp, page_base + hdr_skip)[0]
                            if chunk_idx >= num_chunks:
                                tile_cache[tid] = None
                            else:
                                chunk_off = struct.unpack_from("<I", gtp, page_base + hdr_skip + 4 + chunk_idx * 4)[0]
                                abs_off = page_base + chunk_off
                                _c, _pb, comp_sz = struct.unpack_from("<III", gtp, abs_off)
                                bc_bytes = _fastlz_decompress(gtp[abs_off + 12 : abs_off + 12 + comp_sz])
                                if len(bc_bytes) < expected_bc3:
                                    tile_cache[tid] = None
                                else:
                                    dds = _make_bc3_dds(tw, th, bc_bytes[:expected_bc3])
                                    with Image.open(io.BytesIO(dds)) as tim:
                                        tile_cache[tid] = tim.convert("RGBA").crop((tb, tb, tb + inner_w, tb + inner_h))
                        t_im = tile_cache[tid]
                        if t_im is not None:
                            canvas.paste(t_im, ((tx - tx0) * inner_w, (ty - ty0) * inner_h))

                sub_x, sub_y = mip_x - tx0 * inner_w, mip_y - ty0 * inner_h
                im = canvas.crop((sub_x, sub_y, sub_x + mip_w, sub_y + mip_h))
                W, H = im.size
                max_y_scan = int(H * y_frac) if y_frac else H
                scan_im = im.crop((0, 0, W, max_y_scan))
                bbox = scan_im.getchannel("A").point(lambda a: 255 if a > 20 else 0).getbbox()
                if bbox:
                    pad = 24 if y_frac else int(max(W, H) * 0.025)
                    bx0, by0 = max(0, bbox[0] - pad), max(0, bbox[1] - pad)
                    bx1, by1 = min(W, bbox[2] + pad), min(max_y_scan, bbox[3] + pad)
                    im = im.crop((bx0, by0, bx1, by1))
                if max(im.width, im.height) > 2048:
                    im.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
                im.save(out_png, format="PNG", optimize=True)
                extracted += 1
            except Exception:
                continue
    return extracted

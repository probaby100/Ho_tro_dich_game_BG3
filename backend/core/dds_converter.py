import io
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image


def dds_bytes_to_png(dds_data: bytes, out_png: str | Path, max_size: tuple[int, int] | None = None) -> tuple[int, int]:
    """Decode DDS bytes (BC1/BC2/BC3/BC5/BC7/RGBA via Pillow) to PNG."""
    out = Path(out_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(dds_data)) as img:
        rgba = img.convert("RGBA")
        if max_size and (rgba.width > max_size[0] or rgba.height > max_size[1]):
            rgba.thumbnail(max_size, Image.Resampling.LANCZOS)
        rgba.save(out, format="PNG", optimize=True)
        return rgba.size


def parse_icon_atlas_uvs(lsx_bytes: bytes) -> dict[str, tuple[float, float, float, float]]:
    """Parse Public/*/GUI/*Icons*.lsx IconUV nodes into {MapKey: (U1, V1, U2, V2)}."""
    root = ET.fromstring(lsx_bytes.decode("utf-8-sig", errors="replace"))
    uvs: dict[str, tuple[float, float, float, float]] = {}
    for node in root.iter("node"):
        if node.attrib.get("id") != "IconUV":
            continue
        attrs = {a.attrib.get("id"): a.attrib.get("value", "") for a in node.findall("attribute")}
        key = attrs.get("MapKey", "").strip()
        if not key:
            continue
        try:
            u1 = float(attrs.get("U1", "0"))
            v1 = float(attrs.get("V1", "0"))
            u2 = float(attrs.get("U2", "0"))
            v2 = float(attrs.get("V2", "0"))
            if u2 > u1 and v2 > v1:
                uvs[key] = (u1, v1, u2, v2)
        except ValueError:
            continue
    return uvs


def crop_atlas_icons(
    dds_data: bytes,
    uv_map: dict[str, tuple[float, float, float, float]],
    out_dir: str | Path,
    keys_subset: set[str] | None = None,
) -> int:
    """Crop icon atlas DDS to individual PNGs."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    with Image.open(io.BytesIO(dds_data)) as img:
        rgba = img.convert("RGBA")
        w, h = rgba.size
        for key, (u1, v1, u2, v2) in uv_map.items():
            if keys_subset is not None and key not in keys_subset:
                continue
            safe = sanitize_asset_name(key)
            target = out / f"{safe}.png"
            if target.exists():
                count += 1
                continue
            box = (max(0, int(round(u1 * w))), max(0, int(round(v1 * h))), min(w, int(round(u2 * w))), min(h, int(round(v2 * h))))
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            rgba.crop(box).save(target, format="PNG")
            count += 1
    return count


def sanitize_asset_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._()\-]+", "_", name.strip())[:180]

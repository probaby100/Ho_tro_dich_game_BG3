import json
import random
import sqlite3
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from backend.config import MAPS_DIR, detect_game_data_dir
from backend.core.camp_storyline import build_camp_storyline_payload
from backend.core.maps_catalog import CATALOG_VERSION, calc_d20_probability, populate_maps_and_encounters
from backend.core.party_banter import pick_party_banter
from backend.core.terrain_nav import build_terrain_and_nav_grid
from backend.core.vtex_extractor import extract_act_maps_from_vtex
from backend.db.schema import get_connection

router = APIRouter(prefix="/api/maps", tags=["maps"])

_LEVEL_ALIASES: dict[str, tuple[str, ...]] = {
    "TUT_Avernus_C": ("TUT_Avernus_C",),
    "WLD_Main_A": ("WLD_Main_A",),
    "UND_Underdark": ("WLD_Main_A", "WLD_Underdark_C", "WLD_UnderdarkSubs_C"),
    "CRE_Main_A": ("CRE_Main_A",),
    "SCL_Main_A": ("SCL_Main_A",),
    "CTY_Main_A": ("CTY_Main_A", "BGO_Main_A"),
}

_ENSURED_ONCE = False


def _ensure_act_maps_and_books(conn: sqlite3.Connection) -> None:
    """Auto-sync real Act map bounds & 132 in-world books on first request without requiring manual re-extract."""
    global _ENSURED_ONCE
    if _ENSURED_ONCE:
        return
    _ENSURED_ONCE = True
    if not (MAPS_DIR / "act_WLD_Main_A.png").is_file():
        gd = detect_game_data_dir()
        if gd:
            try:
                extract_act_maps_from_vtex(gd, MAPS_DIR)
            except Exception:
                pass
    try:
        has_books_tbl = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='map_books'"
        ).fetchone()[0]
        book_cnt = conn.execute("SELECT COUNT(*) FROM map_books").fetchone()[0] if has_books_tbl else 0
        wld_row = conn.execute("SELECT image_url, waypoints_json FROM maps_2d WHERE map_key = 'WLD_Main_A'").fetchone()
        has_camp = conn.execute("SELECT COUNT(*) FROM maps_2d WHERE map_key = 'CAMP_Main_A'").fetchone()[0]
        wld_wp_raw = (wld_row["waypoints_json"] or "") if wld_row else ""
        needs_refresh = (
            book_cnt == 0
            or has_camp == 0
            or CATALOG_VERSION not in wld_wp_raw
            or (
                (MAPS_DIR / "act_WLD_Main_A.png").is_file()
                and wld_row is not None
                and "act_WLD_Main_A.png" not in (wld_row["image_url"] or "")
            )
        )
        if needs_refresh:
            populate_maps_and_encounters(conn)
    except Exception:
        pass


def _interpolate_y(wx: float, wz: float, samples: list[list[float]], default_y: float) -> float:
    if not samples:
        return default_y
    num = 0.0
    den = 0.0
    for sx, sy, sz in samples:
        d2 = (wx - sx) ** 2 + (wz - sz) ** 2
        if d2 < 1.0:
            return sy
        w = 1.0 / (d2 + 120.0)
        num += w * sy
        den += w
    return round(num / den, 2) if den > 0 else default_y


@router.get("")
def list_maps():
    conn = get_connection()
    try:
        _ensure_act_maps_and_books(conn)
        rows = conn.execute(
            """
            SELECT m.*,
                   (SELECT COUNT(*) FROM map_encounters e WHERE e.map_key = m.map_key) AS encounter_count,
                   (SELECT COUNT(*) FROM map_books b WHERE b.map_key = m.map_key) AS book_count
            FROM maps_2d m
            ORDER BY CASE m.map_key
                WHEN 'CAMP_Main_A' THEN 0
                WHEN 'TUT_Avernus_C' THEN 1
                WHEN 'WLD_Main_A' THEN 2
                WHEN 'UND_Underdark' THEN 3
                WHEN 'CRE_Main_A' THEN 4
                WHEN 'SCL_Main_A' THEN 5
                WHEN 'CTY_Main_A' THEN 6
                ELSE 99 END
            """
        ).fetchall()
    finally:
        conn.close()
    items = []
    for r in rows:
        d = dict(r)
        wp_raw = json.loads(d.pop("waypoints_json") or "[]")
        if isinstance(wp_raw, dict):
            d["start_point"] = wp_raw.get("start_point") or None
            d["waypoints"] = wp_raw.get("waypoints") or []
        else:
            d["start_point"] = None
            d["waypoints"] = wp_raw
        d["routes"] = json.loads(d.pop("routes_json") or "[]")
        d["subregions"] = json.loads(d.pop("subregions_json") or "[]")
        items.append(d)
    return {"items": items}


class PartyBanterRequest(BaseModel):
    party_uuids: list[str]
    map_key: str = "WLD_Main_A"
    exclude_dialog_uuids: list[str] = []
    party_attitudes: dict[str, str] = {}


@router.post("/party/banter")
def get_next_party_banter(req: PartyBanterRequest):
    conn = get_connection()
    try:
        banter = pick_party_banter(
            conn,
            party_uuids=req.party_uuids,
            map_key=req.map_key,
            exclude_dialog_uuids=req.exclude_dialog_uuids,
            party_attitudes=req.party_attitudes,
        )
        return {"banter": banter}
    finally:
        conn.close()


@router.get("/camp/storyline")
def get_camp_storyline(q: str = Query(""), limit: int = Query(80, ge=10, le=250)):
    conn = get_connection()
    try:
        _ensure_act_maps_and_books(conn)
        return build_camp_storyline_payload(conn, search_q=q, limit=limit)
    finally:
        conn.close()


@router.get("/dice/simulate")
def simulate_dice(
    dc: int = Query(15, ge=1, le=40),
    bonus: int = Query(0, ge=-5, le=20),
    mode: str = Query("normal"),
):
    prob = calc_d20_probability(dc, bonus, mode)
    r1 = random.randint(1, 20)
    r2 = random.randint(1, 20) if mode in ("advantage", "disadvantage") else None
    if mode == "advantage" and r2 is not None:
        natural = max(r1, r2)
    elif mode == "disadvantage" and r2 is not None:
        natural = min(r1, r2)
    else:
        natural = r1
    total = natural + bonus
    if natural == 20:
        success = True
        label = "Thành công chí mạng (Nat 20)!"
    elif natural == 1:
        success = False
        label = "Thất bại chí mạng (Nat 1)!"
    elif total >= dc:
        success = True
        label = f"Thành công ({total} >= DC {dc})"
    else:
        success = False
        label = f"Thất bại ({total} < DC {dc})"
    return {
        **prob,
        "rolls": [r1] if r2 is None else [r1, r2],
        "natural": natural,
        "total": total,
        "success": success,
        "label": label,
    }


@router.get("/{map_key}")
def get_map_detail(map_key: str):
    conn = get_connection()
    try:
        _ensure_act_maps_and_books(conn)
        mr = conn.execute("SELECT * FROM maps_2d WHERE map_key = ?", (map_key,)).fetchone()
        if not mr:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy bản đồ {map_key}")
        m = dict(mr)
        wp_raw = json.loads(m.pop("waypoints_json") or "[]")
        if isinstance(wp_raw, dict):
            m["start_point"] = wp_raw.get("start_point") or None
            m["waypoints"] = wp_raw.get("waypoints") or []
        else:
            m["start_point"] = None
            m["waypoints"] = wp_raw
        m["routes"] = json.loads(m.pop("routes_json") or "[]")
        m["subregions"] = json.loads(m.pop("subregions_json") or "[]")

        aliases = _LEVEL_ALIASES.get(map_key, (map_key,))
        ph = ",".join("?" * len(aliases))
        crows = conn.execute(
            f"""
            SELECT pos_x, pos_y, pos_z
            FROM characters
            WHERE level_name IN ({ph})
              AND pos_x IS NOT NULL AND pos_y IS NOT NULL AND pos_z IS NOT NULL
              AND pos_x BETWEEN ? AND ?
              AND pos_z BETWEEN ? AND ?
            """,
            [*aliases, m["world_min_x"], m["world_max_x"], m["world_min_z"], m["world_max_z"]],
        ).fetchall()

        brows = conn.execute(
            """
            SELECT b.*,
                   ts.source_en AS title_en,
                   ts.target_vi100 AS title_vi100,
                   ts.target_vi50 AS title_vi50,
                   ts.version AS title_version,
                   ts.string_type AS title_string_type,
                   cs.source_en AS content_en,
                   cs.target_vi100 AS content_vi100,
                   cs.target_vi50 AS content_vi50,
                   cs.version AS content_version,
                   cs.string_type AS content_string_type,
                   cs.status AS content_status,
                   cs.review_state AS content_review_state
            FROM map_books b
            LEFT JOIN strings ts ON ts.handle = b.title_handle
            LEFT JOIN strings cs ON cs.handle = b.content_handle
            WHERE b.map_key = ?
            ORDER BY b.world_z DESC, b.world_x ASC
            """,
            (map_key,),
        ).fetchall()

        # Combine real character + real book 3D coordinates for dense terrain elevation relief
        raw_3d_pts = [(float(r["pos_x"]), float(r["pos_y"]), float(r["pos_z"])) for r in crows]
        raw_3d_pts.extend([(float(b["world_x"]), float(b["world_y"]), float(b["world_z"])) for b in brows])

        elev_samples: list[list[float]] = []
        elev_min = 0.0
        elev_max = 30.0
        default_y = 10.0
        if raw_3d_pts:
            ys = sorted(p[1] for p in raw_3d_pts)
            lo = ys[max(0, int(len(ys) * 0.04))] - 2.0
            hi = ys[min(len(ys) - 1, int(len(ys) * 0.96))] + 3.0
            default_y = round(ys[len(ys) // 2], 2)
            elev_min = round(lo, 2)
            elev_max = round(max(lo + 8.0, hi), 2)
            span_x = max(1.0, float(m["world_max_x"]) - float(m["world_min_x"]))
            span_z = max(1.0, float(m["world_max_z"]) - float(m["world_min_z"]))
            bins: dict[tuple[int, int], list[tuple[float, float, float]]] = {}
            for px, py, pz in raw_3d_pts:
                cy = max(lo, min(hi, py))
                gx = int(18 * (px - float(m["world_min_x"])) / span_x)
                gz = int(14 * (pz - float(m["world_min_z"])) / span_z)
                bins.setdefault((gx, gz), []).append((px, cy, pz))
            for pts in bins.values():
                elev_samples.append([
                    round(sum(p[0] for p in pts) / len(pts), 1),
                    round(sum(p[1] for p in pts) / len(pts), 2),
                    round(sum(p[2] for p in pts) / len(pts), 1),
                ])

        m["elevation_samples"] = elev_samples
        m["elev_min"] = elev_min
        m["elev_max"] = elev_max

        erows = conn.execute(
            """
            SELECT e.*, d.name AS dialog_name, d.line_count, d.translated_count,
                   d.synopsis AS dialog_synopsis, d.synopsis_vi AS dialog_synopsis_vi,
                   c.pos_y AS char_pos_y, c.race_name_vi AS speaker_race_vi,
                   c.gender AS speaker_gender, c.level_name AS char_level_name
            FROM map_encounters e
            LEFT JOIN dialogs d ON d.dialog_uuid = e.primary_dialog_uuid
            LEFT JOIN characters c ON c.character_uuid = e.speaker_uuid
            WHERE e.map_key = ?
            ORDER BY e.is_curated DESC, e.rowid ASC
            """,
            (map_key,),
        ).fetchall()
    finally:
        conn.close()

    aliases_set = set(_LEVEL_ALIASES.get(map_key, (map_key,)))
    encounters = []
    poi_coords: list[tuple[float, float]] = []
    sp = m.get("start_point")
    if isinstance(sp, dict):
        if "x" in sp and "z" in sp:
            poi_coords.append((float(sp["x"]), float(sp["z"])))
        for sub_map in (sp.get("origin_starts") or {}, sp.get("entry_from") or {}):
            if isinstance(sub_map, dict):
                for pt in sub_map.values():
                    if isinstance(pt, dict) and "x" in pt and "z" in pt:
                        poi_coords.append((float(pt["x"]), float(pt["z"])))
    for er in erows:
        ed = dict(er)
        ed["approaches"] = json.loads(ed.pop("approaches_json") or "[]")
        dlg_syn = ed.pop("dialog_synopsis", "") or ""
        dlg_syn_vi = ed.pop("dialog_synopsis_vi", "") or ""
        raw_cy = ed.pop("char_pos_y", None)
        char_lvl = ed.pop("char_level_name", None) or ""
        ed["speaker_race_vi"] = ed.pop("speaker_race_vi", None) or ""
        ed["speaker_gender"] = ed.pop("speaker_gender", None) or "Neutral"
        if raw_cy is not None and (not char_lvl or char_lvl in aliases_set):
            wy = max(elev_min, min(elev_max, float(raw_cy)))
        else:
            wy = _interpolate_y(float(ed["world_x"]), float(ed["world_z"]), elev_samples, default_y)
        ed["world_y"] = round(wy, 2)
        ed["summary_en"] = (ed.get("summary_en") or dlg_syn or "").strip()
        if not ed.get("summary_vi") and dlg_syn_vi:
            ed["summary_vi"] = dlg_syn_vi
        lc = ed.get("line_count") or 0
        tc = ed.get("translated_count") or 0
        ed["progress_pct"] = round(100.0 * tc / lc, 1) if lc > 0 else 0.0
        encounters.append(ed)
        poi_coords.append((float(ed["world_x"]), float(ed["world_z"])))

    books = []
    for br in brows:
        bd = dict(br)
        t_en = (bd.get("title_en") or bd.get("title_fallback_en") or "").strip()
        t_vi100 = (bd.get("title_vi100") or bd.get("title_fallback_vi") or t_en).strip()
        t_vi50 = (bd.get("title_vi50") or t_vi100).strip()
        c_en = (bd.get("content_en") or "").strip()
        c_vi100 = (bd.get("content_vi100") or "").strip()
        c_vi50 = (bd.get("content_vi50") or c_vi100).strip()
        if not c_en:
            continue
        books.append({
            "book_id": bd["book_id"],
            "map_key": bd["map_key"],
            "book_kind": bd["book_kind"],
            "world_x": bd["world_x"],
            "world_y": bd["world_y"],
            "world_z": bd["world_z"],
            "title_handle": bd["title_handle"] or "",
            "title_version": bd.get("title_version") or 1,
            "title_string_type": bd.get("title_string_type") or "TranslatedString",
            "title_en": t_en,
            "title_vi100": t_vi100,
            "title_vi50": t_vi50,
            "content_handle": bd["content_handle"],
            "content_version": bd.get("content_version") or 1,
            "content_string_type": bd.get("content_string_type") or "TranslatedString",
            "content_en": c_en,
            "content_vi100": c_vi100,
            "content_vi50": c_vi50,
            "status": bd.get("content_status") or ("translated" if c_vi100 else "untranslated"),
            "review_state": bd.get("content_review_state") or "none",
        })
        poi_coords.append((float(bd["world_x"]), float(bd["world_z"])))

    m["terrain_grid"] = build_terrain_and_nav_grid(
        m,
        elev_samples=elev_samples,
        elev_min=elev_min,
        elev_max=elev_max,
        routes=m["routes"],
        poi_coords=poi_coords,
    )

    return {"map": m, "encounters": encounters, "books": books}


@router.post("/{map_key}/background")
async def upload_custom_map_bg(map_key: str, file: UploadFile = File(...)):
    safe_key = "".join(c for c in map_key if c.isalnum() or c == "_")
    out_path = MAPS_DIR / f"custom_{safe_key}.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(await file.read())
    url = f"/api/assets/map/{out_path.name}"
    conn = get_connection()
    try:
        conn.execute("UPDATE maps_2d SET image_url = ? WHERE map_key = ?", (url, map_key))
        conn.commit()
    finally:
        conn.close()
    return {"image_url": url}

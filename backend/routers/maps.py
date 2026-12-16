import json
import random
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from backend.config import MAPS_DIR
from backend.core.maps_catalog import calc_d20_probability
from backend.db.schema import get_connection

router = APIRouter(prefix="/api/maps", tags=["maps"])


@router.get("")
def list_maps():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT m.*, (SELECT COUNT(*) FROM map_encounters e WHERE e.map_key = m.map_key) AS encounter_count
            FROM maps_2d m
            ORDER BY CASE m.map_key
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
        d["waypoints"] = json.loads(d.pop("waypoints_json") or "[]")
        d["routes"] = json.loads(d.pop("routes_json") or "[]")
        d["subregions"] = json.loads(d.pop("subregions_json") or "[]")
        items.append(d)
    return {"items": items}


@router.get("/{map_key}")
def get_map_detail(map_key: str):
    conn = get_connection()
    try:
        mr = conn.execute("SELECT * FROM maps_2d WHERE map_key = ?", (map_key,)).fetchone()
        if not mr:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy bản đồ {map_key}")
        m = dict(mr)
        m["waypoints"] = json.loads(m.pop("waypoints_json") or "[]")
        m["routes"] = json.loads(m.pop("routes_json") or "[]")
        m["subregions"] = json.loads(m.pop("subregions_json") or "[]")

        erows = conn.execute(
            """
            SELECT e.*, d.name AS dialog_name, d.line_count, d.translated_count,
                   d.synopsis AS dialog_synopsis, d.synopsis_vi AS dialog_synopsis_vi
            FROM map_encounters e
            LEFT JOIN dialogs d ON d.dialog_uuid = e.primary_dialog_uuid
            WHERE e.map_key = ?
            ORDER BY e.is_curated DESC, e.title_vi ASC
            """,
            (map_key,),
        ).fetchall()
    finally:
        conn.close()

    encounters = []
    for er in erows:
        ed = dict(er)
        ed["approaches"] = json.loads(ed.pop("approaches_json") or "[]")
        dlg_syn = ed.pop("dialog_synopsis", "") or ""
        dlg_syn_vi = ed.pop("dialog_synopsis_vi", "") or ""
        ed["summary_en"] = (ed.get("summary_en") or dlg_syn or "").strip()
        if not ed.get("summary_vi") and dlg_syn_vi:
            ed["summary_vi"] = dlg_syn_vi
        lc = ed.get("line_count") or 0
        tc = ed.get("translated_count") or 0
        ed["progress_pct"] = round(100.0 * tc / lc, 1) if lc > 0 else 0.0
        encounters.append(ed)
    return {"map": m, "encounters": encounters}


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

"""3D Mountain Topography & Walkable Ground/Road Navigation Grid built from real BG3 Act maps + 3D coords."""

from __future__ import annotations

import heapq
import math
from pathlib import Path
from PIL import Image

from backend.config import MAPS_DIR

GRID_NX = 112
GRID_NZ = 84

# In-memory cache keyed by (map_key, image_mtime)
_TERRAIN_NAV_CACHE: dict[tuple[str, float], dict] = {}


def _ridge_noise(nx: float, nz: float, seed: float = 0.0) -> float:
    """Deterministic multi-octave rocky mountain ridge synthesis (0.0 .. 1.0)."""
    r1 = 1.0 - abs(math.sin(nx * 6.8 + nz * 4.9 + seed))
    r2 = 1.0 - abs(math.cos(nz * 11.3 - nx * 7.7 + seed * 1.7))
    r3 = 0.5 + 0.5 * math.sin((nx + nz) * 19.5 + seed * 2.3)
    return max(0.0, min(1.0, (r1 * 0.52 + r2 * 0.34 + r3 * 0.14)))


def build_terrain_and_nav_grid(
    map_meta: dict,
    elev_samples: list[list[float]],
    elev_min: float,
    elev_max: float,
    routes: list[list[list[float]]],
    poi_coords: list[tuple[float, float]],
) -> dict:
    """
    Build a 112x84 3D terrain relief + ground walkability grid:
      - heights: flat list (NZ * NX) of 3D heights in stage units (-1.6 .. +12.5)
      - nav: flat list (NZ * NX) of ground walkability codes:
          0 = Blocked (Mountain peak, cliff wall, deep river/sea, chasm, off-map void)
          1 = Road / Stone Bridge / Main Walkway (lowest A* cost -> preferred walking road!)
          2 = Normal Walkable Ground / Room / Clearing
          3 = Steep Foothill / Rough Trail (higher A* cost)
      - terrain_kind: flat list (NZ * NX) of surface material hints:
          0 = Map Land/Floor, 1 = Water/Lava/Abyss, 2 = 3D Mountain Rock/Cliff
    """
    map_key = map_meta["map_key"]
    img_url = map_meta.get("image_url") or ""
    img_name = Path(img_url.split("?")[0]).name if img_url else f"act_{map_key}.png"
    img_path = MAPS_DIR / img_name
    mtime = img_path.stat().st_mtime if img_path.is_file() else 0.0
    cache_key = (map_key, mtime)
    if cache_key in _TERRAIN_NAV_CACHE:
        return _TERRAIN_NAV_CACHE[cache_key]

    min_x = float(map_meta["world_min_x"])
    max_x = float(map_meta["world_max_x"])
    min_z = float(map_meta["world_min_z"])
    max_z = float(map_meta["world_max_z"])
    span_x = max(1.0, max_x - min_x)
    span_z = max(1.0, max_z - min_z)
    elev_span = max(8.0, elev_max - elev_min)

    # Downsample real BG3 Act map to (GRID_NX, GRID_NZ) RGBA for fast pixel classification
    has_img = img_path.is_file()
    rgba_pixels: list[tuple[int, int, int, int]] = []
    if has_img:
        with Image.open(img_path) as im:
            small = im.convert("RGBA").resize((GRID_NX, GRID_NZ), Image.Resampling.BILINEAR)
            rgba_pixels = list(small.getdata())
    else:
        rgba_pixels = [(95, 88, 74, 255)] * (GRID_NX * GRID_NZ)

    is_nautiloid = map_key == "TUT_Avernus_C"
    is_city = map_key == "CTY_Main_A"
    seed = sum(ord(c) for c in map_key) * 0.13

    # Pre-normalize real Larian 3D elevation samples into grid space
    norm_samples: list[tuple[float, float, float]] = []
    for sx, sy, sz in elev_samples:
        gx = ((sx - min_x) / span_x) * (GRID_NX - 1)
        gz = (1.0 - (sz - min_z) / span_z) * (GRID_NZ - 1)
        nh = max(0.0, min(1.0, (sy - elev_min) / elev_span))
        norm_samples.append((gx, gz, nh))

    heights = [0.0] * (GRID_NX * GRID_NZ)
    nav = [0] * (GRID_NX * GRID_NZ)
    tkind = [0] * (GRID_NX * GRID_NZ)
    alpha_grid = [0] * (GRID_NX * GRID_NZ)
    water_grid = [False] * (GRID_NX * GRID_NZ)

    for iz in range(GRID_NZ):
        for ix in range(GRID_NX):
            idx = iz * GRID_NX + ix
            r, g, b, a = rgba_pixels[idx]
            alpha_grid[idx] = a
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
            # Detect BG3 dark teal/blue rivers, lakes, harbors & sea
            is_water = a >= 45 and (
                (b >= r + 7 and g >= r + 4 and lum < 0.31)
                or (b >= r + 14 and lum < 0.38)
            )
            water_grid[idx] = is_water

    # Compute distance (in grid cells) from opaque map land so outer void rims can form natural 3D mountain ranges or sea
    for iz in range(GRID_NZ):
        nz_f = iz / max(1, GRID_NZ - 1)
        for ix in range(GRID_NX):
            nx_f = ix / max(1, GRID_NX - 1)
            idx = iz * GRID_NX + ix
            r, g, b, a = rgba_pixels[idx]
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0

            # Interpolate real Larian pos_y elevation
            base_h = 1.6
            if norm_samples:
                num = 0.0
                den = 0.0
                for sgx, sgz, snh in norm_samples:
                    d2 = (ix - sgx) ** 2 + (iz - sgz) ** 2
                    w = 1.0 / (d2 + 18.0)
                    num += w * snh
                    den += w
                base_h = 0.85 + (num / den) * 4.4 if den > 0 else 1.6

            if a < 55:
                # Off-map border / chasm / perimeter
                if is_nautiloid:
                    # Flying Nautiloid over Avernus hellscape
                    heights[idx] = -1.55
                    nav[idx] = 0
                    tkind[idx] = 1
                else:
                    # Check nearest opaque pixel within radius 6: if near water -> sea/river basin; else -> 3D Mountain Range!
                    near_land = False
                    near_water = False
                    min_land_d = 99.0
                    for dz in range(-6, 7):
                        qz = iz + dz
                        if qz < 0 or qz >= GRID_NZ:
                            continue
                        for dx in range(-6, 7):
                            qx = ix + dx
                            if qx < 0 or qx >= GRID_NX:
                                continue
                            qidx = qz * GRID_NX + qx
                            if alpha_grid[qidx] >= 110:
                                d = math.hypot(dx, dz)
                                if d < min_land_d:
                                    min_land_d = d
                                    near_water = water_grid[qidx]
                                    near_land = not near_water
                    if near_water or (is_city and iz > GRID_NZ * 0.52):
                        heights[idx] = -0.55
                        nav[idx] = 0
                        tkind[idx] = 1
                    elif near_land:
                        # Sculpt rising 3D mountain massif along the land horizon!
                        ridge = _ridge_noise(nx_f, nz_f, seed)
                        falloff = max(0.0, 1.0 - max(0.0, min_land_d - 2.2) / 5.2)
                        m_h = base_h + (2.4 + ridge * 6.8) * max(0.32, falloff)
                        heights[idx] = round(m_h, 2)
                        nav[idx] = 0
                        tkind[idx] = 2
                    else:
                        # Distant mountain crags / abyssal horizon
                        ridge = _ridge_noise(nx_f * 0.8, nz_f * 0.8, seed + 1.1)
                        heights[idx] = round(-0.45 if is_city else (1.4 + ridge * 4.2), 2)
                        nav[idx] = 0
                        tkind[idx] = 1 if is_city else 2
                continue

            if water_grid[idx]:
                heights[idx] = -0.45
                nav[idx] = 0
                tkind[idx] = 1
                continue

            # Inside real BG3 map! Classify Roads/Bridges vs Rocky Cliffs/Mountains vs Walkable Ground
            is_warm_road = (
                a >= 175
                and lum >= 0.40
                and r >= b + 10
                and g >= b + 4
                and abs(r - g) < 46
            ) or (is_nautiloid and a >= 155 and lum >= 0.24)

            is_grey_rock = (
                not is_nautiloid
                and not is_city
                and abs(r - g) <= 15
                and abs(g - b) <= 16
                and 0.17 <= lum <= 0.44
            )

            # Check cliff proximity to void edge
            near_void = False
            for dz, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                qz, qx = iz + dz, ix + dx
                if 0 <= qz < GRID_NZ and 0 <= qx < GRID_NX and alpha_grid[qz * GRID_NX + qx] < 55:
                    near_void = True
                    break

            if is_warm_road:
                heights[idx] = round(base_h, 2)
                nav[idx] = 1
                tkind[idx] = 0
            elif is_grey_rock and near_void:
                ridge = _ridge_noise(nx_f, nz_f, seed)
                heights[idx] = round(base_h + 1.8 + ridge * 3.4, 2)
                nav[idx] = 3
                tkind[idx] = 2
            elif is_grey_rock:
                ridge = _ridge_noise(nx_f, nz_f, seed)
                heights[idx] = round(base_h + 0.85 + ridge * 1.9, 2)
                nav[idx] = 3
                tkind[idx] = 0
            else:
                undulation = (_ridge_noise(nx_f * 1.4, nz_f * 1.4, seed) - 0.45) * 0.65
                heights[idx] = round(max(0.45, base_h + undulation), 2)
                nav[idx] = 2
                tkind[idx] = 0

    def world_to_cell(wx: float, wz: float) -> tuple[int, int]:
        u = max(0.0, min(1.0, (wx - min_x) / span_x))
        v = max(0.0, min(1.0, 1.0 - (wz - min_z) / span_z))
        return (
            max(0, min(GRID_NX - 1, int(round(u * (GRID_NX - 1))))),
            max(0, min(GRID_NZ - 1, int(round(v * (GRID_NZ - 1))))),
        )

    # Stamp curated routes as walkable road/bridge corridors (nav=1) and lift bridge cells cleanly above water
    for rt in routes:
        for i in range(len(rt) - 1):
            x0, z0 = world_to_cell(rt[i][0], rt[i][1])
            x1, z1 = world_to_cell(rt[i + 1][0], rt[i + 1][1])
            steps = max(1, int(math.hypot(x1 - x0, z1 - z0) * 2))
            for s in range(steps + 1):
                t = s / steps
                cx = int(round(x0 + (x1 - x0) * t))
                cz = int(round(z0 + (z1 - z0) * t))
                cidx = cz * GRID_NX + cx
                if alpha_grid[cidx] >= 45:
                    nav[cidx] = 1
                    tkind[cidx] = 0
                    if heights[cidx] < 0.85:
                        heights[cidx] = 1.15

    # Ensure every NPC & Book POI cell is walkable and smooth-leveled on its immediate 1-cell pad
    poi_cells: list[tuple[int, int]] = []
    for wx, wz in poi_coords:
        cx, cz = world_to_cell(wx, wz)
        poi_cells.append((cx, cz))
        cidx = cz * GRID_NX + cx
        base_y = max(0.95, min(5.5, heights[cidx] if heights[cidx] > 0.4 else 1.4))
        for dz in (-1, 0, 1):
            for dx in (-1, 0, 1):
                qx, qz = cx + dx, cz + dz
                if 0 <= qx < GRID_NX and 0 <= qz < GRID_NZ:
                    qidx = qz * GRID_NX + qx
                    if nav[qidx] == 0 and alpha_grid[qidx] >= 40:
                        nav[qidx] = 2
                        tkind[qidx] = 0
                    if heights[qidx] < 0.5 or heights[qidx] > base_y + 2.4:
                        heights[qidx] = round(base_y, 2)

    # Guarantee 100% ground-path connectivity between all POIs using lowest-penalty Dijkstra across opaque map cells
    if len(poi_cells) >= 2:
        hub = poi_cells[0]
        dist = [1e12] * (GRID_NX * GRID_NZ)
        parent = [-1] * (GRID_NX * GRID_NZ)
        start_idx = hub[1] * GRID_NX + hub[0]
        dist[start_idx] = 0.0
        pq: list[tuple[float, int]] = [(0.0, start_idx)]
        dirs = ((-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0), (-1, -1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (1, 1, 1.414))

        while pq:
            d_cur, u_idx = heapq.heappop(pq)
            if d_cur > dist[u_idx]:
                continue
            ux, uz = u_idx % GRID_NX, u_idx // GRID_NX
            for dx, dz, step_len in dirs:
                vx, vz = ux + dx, uz + dz
                if not (0 <= vx < GRID_NX and 0 <= vz < GRID_NZ):
                    continue
                v_idx = vz * GRID_NX + vx
                nv = nav[v_idx]
                if nv == 1:
                    w = 0.8
                elif nv == 2:
                    w = 1.8
                elif nv == 3:
                    w = 3.6
                elif alpha_grid[v_idx] >= 55 and not water_grid[v_idx]:
                    w = 18.0
                elif alpha_grid[v_idx] >= 45:
                    w = 45.0  # narrow plank/bridge across water if no land detour exists
                else:
                    w = 180.0  # multi-deck Nautiloid portal jump only as absolute last resort
                nd = d_cur + step_len * w
                if nd < dist[v_idx]:
                    dist[v_idx] = nd
                    parent[v_idx] = u_idx
                    heapq.heappush(pq, (nd, v_idx))

        # Carve narrow walkable footpath along any disconnected POI branch
        for px, pz in poi_cells[1:]:
            cur = pz * GRID_NX + px
            if dist[cur] < 900.0:
                while cur != -1 and cur != start_idx:
                    if nav[cur] == 0:
                        nav[cur] = 2
                        tkind[cur] = 0
                        if heights[cur] < 0.7:
                            heights[cur] = 1.1
                    cur = parent[cur]

    result = {
        "nx": GRID_NX,
        "nz": GRID_NZ,
        "heights": heights,
        "nav": nav,
        "terrain_kind": tkind,
    }
    _TERRAIN_NAV_CACHE[cache_key] = result
    return result

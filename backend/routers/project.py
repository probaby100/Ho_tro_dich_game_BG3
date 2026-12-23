import asyncio
import json
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from backend.config import (
    BUNDLED_VIETHOA_DIR,
    MAPS_DIR,
    detect_divine_exe,
    detect_game_data_dir,
    detect_release_dir,
    list_detected_viethoa_dirs,
)
from backend.core.extractor_pipeline import (
    EXTRACT_STATE,
    ensure_portrait_png,
    get_extract_state,
    run_extraction,
)
from backend.core.viethoa_sync import (
    inspect_viethoa_dir,
    pick_folder_native,
    pull_viethoa_to_studio,
    push_studio_to_viethoa,
)
from backend.db.queries import get_meta, get_project_stats
from backend.db.schema import get_connection

router = APIRouter(prefix="/api/project", tags=["project"])


class ExtractRequest(BaseModel):
    game_data_dir: str = ""
    release_dir: str = ""
    seed_viethoa: bool = True
    max_dialogs: int = 0
    extract_portraits_limit: int = 200


class PickFolderRequest(BaseModel):
    title: str = "Chọn thư mục"
    initial_dir: str = ""


class InspectViethoaRequest(BaseModel):
    path: str = ""


class SyncViethoaRequest(BaseModel):
    folder: str
    direction: str = "pull"  # pull | push
    overwrite_existing: bool = True
    sync_glossary: bool = True
    copy_runtime_shell: bool = True
    set_as_active: bool = False


@router.get("/status")
def project_status():
    conn = get_connection()
    try:
        stats = get_project_stats(conn)
    finally:
        conn.close()
    detected_rel = detect_release_dir()
    detected_gd = detect_game_data_dir()
    saved_rel = (stats.get("release_dir") or "").strip()
    saved_gd = (stats.get("game_data_dir") or "").strip()
    active_path = saved_rel if (saved_rel and Path(saved_rel).is_dir()) else detected_rel
    if active_path and active_path != saved_rel:
        stats["release_dir"] = active_path
    if saved_gd and not Path(saved_gd).is_dir():
        stats["game_data_dir"] = detected_gd
    return {
        "detected": {
            "game_data_dir": detected_gd,
            "release_dir": detected_rel,
            "bundled_viethoa_dir": str(BUNDLED_VIETHOA_DIR) if BUNDLED_VIETHOA_DIR.is_dir() else "",
            "viethoa_candidates": list_detected_viethoa_dirs(),
            "divine_exe": detect_divine_exe(),
        },
        "active_viethoa": inspect_viethoa_dir(active_path),
        "stats": stats,
        "extract": get_extract_state(),
    }


@router.post("/pick-folder")
async def api_pick_folder(req: PickFolderRequest):
    return await asyncio.to_thread(pick_folder_native, req.title, req.initial_dir)


@router.post("/inspect-viethoa")
def api_inspect_viethoa(req: InspectViethoaRequest):
    return inspect_viethoa_dir(req.path)


@router.post("/sync-viethoa")
def api_sync_viethoa(req: SyncViethoaRequest):
    direction = (req.direction or "pull").strip().lower()
    if direction not in ("pull", "push"):
        raise HTTPException(status_code=400, detail="direction phải là 'pull' hoặc 'push'.")
    conn = get_connection(read_only=False)
    try:
        if direction == "pull":
            return pull_viethoa_to_studio(
                conn,
                folder=req.folder,
                overwrite_existing=req.overwrite_existing,
                sync_glossary=req.sync_glossary,
            )
        return push_studio_to_viethoa(
            conn,
            target_folder=req.folder,
            sync_glossary=req.sync_glossary,
            copy_runtime_shell=req.copy_runtime_shell,
            set_as_active=req.set_as_active,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi đồng bộ bản Việt hóa: {exc}")
    finally:
        conn.close()


@router.post("/extract")
def start_extract(req: ExtractRequest):
    state = get_extract_state()
    if state.get("running"):
        return {"started": False, "message": "Đang có tiến trình trích xuất chạy.", "extract": state}
    gd = req.game_data_dir.strip() or detect_game_data_dir()
    if not gd or not (Path(gd) / "Localization" / "English.pak").is_file():
        raise HTTPException(status_code=400, detail=f"Không tìm thấy Localization/English.pak trong: {gd}")

    def _worker():
        try:
            run_extraction(
                game_data_dir=gd,
                release_dir=req.release_dir.strip() or detect_release_dir(),
                seed_viethoa=req.seed_viethoa,
                max_dialogs=req.max_dialogs,
                extract_portraits_limit=req.extract_portraits_limit,
            )
        except Exception:
            pass

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    return {"started": True, "message": "Đã bắt đầu trích xuất chỉ đọc từ thư mục game."}


@router.get("/extract/stream")
async def stream_extract_progress():
    async def event_gen():
        last_payload = ""
        for _ in range(1800):
            st = get_extract_state()
            payload = json.dumps(st, ensure_ascii=False)
            if payload != last_payload:
                yield f"data: {payload}\n\n"
                last_payload = payload
            if not st.get("running") and st.get("phase") in ("done", "error", "idle"):
                if st.get("phase") in ("done", "error"):
                    break
            await asyncio.sleep(0.4)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


assets_router = APIRouter(prefix="/api/assets", tags=["assets"])


@assets_router.get("/portrait/{portrait_key:path}")
def get_portrait(portrait_key: str):
    conn = get_connection()
    try:
        saved_gd = (get_meta(conn, "game_data_dir") or "").strip()
        gd = saved_gd if (saved_gd and Path(saved_gd).is_dir()) else detect_game_data_dir()
    finally:
        conn.close()
    png = ensure_portrait_png(portrait_key, gd)
    if not png or not png.is_file():
        raise HTTPException(status_code=404, detail="Portrait not found")
    return FileResponse(png, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@assets_router.get("/map/{filename}")
def get_map_image(filename: str):
    safe = Path(filename).name
    fp = MAPS_DIR / safe
    if not fp.is_file():
        raise HTTPException(status_code=404, detail="Map image not found")
    return FileResponse(fp, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

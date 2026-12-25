from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import ASSETS_DIR, STATIC_DIR, ensure_dirs
from backend.core.ai_translator import mark_interrupted_jobs_paused
from backend.core.glossary_engine import GLOBAL_MATCHER
from backend.db.schema import get_connection, init_db
from backend.routers.ai import router as ai_router
from backend.routers.dialogs import router as dialogs_router
from backend.routers.diff_export import export_router, import_router
from backend.routers.glossary import router as glossary_router
from backend.routers.maps import router as maps_router
from backend.routers.project import assets_router, router as project_router
from backend.routers.strings import router as strings_router
from backend.routers.voice import router as voice_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dirs()
    init_db()
    mark_interrupted_jobs_paused()
    conn = get_connection()
    try:
        GLOBAL_MATCHER.reload_from_db(conn)
    finally:
        conn.close()
    yield


app = FastAPI(
    title="BG3 Việt Hóa Studio",
    version="1.0.0",
    description="Ứng dụng dịch thuật cộng đồng Baldur's Gate 3 sang tiếng Việt",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(project_router)
app.include_router(assets_router)
app.include_router(strings_router)
app.include_router(dialogs_router)
app.include_router(glossary_router)
app.include_router(import_router)
app.include_router(export_router)
app.include_router(maps_router)
app.include_router(ai_router)
app.include_router(voice_router)

ensure_dirs()
app.mount("/assets/maps", StaticFiles(directory=str(ASSETS_DIR / "maps")), name="maps_assets")
app.mount("/assets/portraits", StaticFiles(directory=str(ASSETS_DIR / "portraits")), name="portraits_assets")
app.mount("/assets/icons", StaticFiles(directory=str(ASSETS_DIR / "icons")), name="icons_assets")


(STATIC_DIR / "assets").mkdir(parents=True, exist_ok=True)
app.mount("/assets", StaticFiles(directory=str(STATIC_DIR / "assets")), name="spa_assets")


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "BG3 Việt Hóa Studio"}


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")
    candidate = STATIC_DIR / full_path
    if full_path and candidate.is_file():
        return FileResponse(candidate)
    index_html = STATIC_DIR / "index.html"
    if index_html.is_file():
        return FileResponse(
            index_html,
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    return {"message": "BG3 Việt Hóa Studio backend đang chạy. Chưa build frontend/dist."}

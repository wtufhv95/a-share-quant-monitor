from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import init_db
from app.routers import auth, dashboard, etf, logs, price, rsi, settings as settings_router
from app.services.monitor_engine import monitor_scheduler
from app.time_utils import format_bj, now_bj


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if os.getenv("DISABLE_SCHEDULER", "").strip() != "1":
        monitor_scheduler.start()
    try:
        yield
    finally:
        monitor_scheduler.shutdown()


app = FastAPI(
    title="A-Share Quant Monitor",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(etf.router)
app.include_router(price.router)
app.include_router(rsi.router)
app.include_router(settings_router.router)
app.include_router(logs.router)


@app.get("/health")
def health_check() -> dict:
    return {"status": "ok", "time": format_bj(now_bj())}


_dist_dir = settings.frontend_dist_dir
_assets_dir = _dist_dir / "assets"
if _assets_dir.is_dir():
    app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail="API endpoint not found")

    if _dist_dir.is_dir():
        dist_root = _dist_dir.resolve()
        candidate = (_dist_dir / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(dist_root):
            return FileResponse(str(candidate))
        index_file = _dist_dir / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))

    return {"message": "A-Share Quant Monitor API is running. Frontend dist not built yet."}

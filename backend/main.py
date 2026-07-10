"""
FastAPI application entry point.
"""
from __future__ import annotations
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

_root = Path(__file__).resolve().parent.parent
for _sub in ["trellis_src", "kaolin"]:
    _p = str(_root / _sub)
    if _p not in sys.path and (_root / _sub).exists():
        sys.path.insert(0, _p)
while "" in sys.path:
    sys.path.remove("")
while str(_root) in sys.path:
    sys.path.remove(str(_root))
sys.path.append(str(_root))

import os
_cache_root = _root / "model_cache"
os.environ.setdefault("HF_HOME", str(_cache_root / "huggingface"))
os.environ.setdefault("HF_HUB_CACHE", str(_cache_root / "huggingface" / "hub"))
os.environ.setdefault("TORCH_HOME", str(_cache_root / "torch"))
os.environ.setdefault("U2NET_HOME", str(_cache_root / "u2net"))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router
from backend.config import settings
from backend.models.db import create_tables
from backend.worker import generation_worker
import asyncio

# ── Logging setup ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("logs/api.log"),
    ],
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup ────────────────────────────────────────────────────────────
    logger.info(f"Starting {settings.app_name}")
    settings.ensure_dirs()
    create_tables()
    logger.info("SQLite tables ready")
    
    worker_task = asyncio.create_task(generation_worker())
    
    yield
    # ── Shutdown ───────────────────────────────────────────────────────────
    logger.info("Shutting down")
    worker_task.cancel()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# CORS — allow Vite dev server and local hosting
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_origin, 
        "http://localhost:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000"
    ],
    allow_origin_regex=".*",  # Allow all for local dev without triggering credentials assertion
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(router, prefix="/api")

# Fallback WebSocket route for older frontend builds
from backend.api.routes import task_websocket
@app.websocket("/ws/{task_id}")
async def task_websocket_fallback(websocket, task_id: str):
    await task_websocket(websocket, task_id)

# Serve React build from /frontend/dist (production)
FRONTEND_DIST = Path(__file__).parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
    logger.info(f"Serving frontend from {FRONTEND_DIST}")
else:
    logger.warning(
        f"Frontend build not found at {FRONTEND_DIST}. "
        "Run: cd frontend && npm run build"
    )

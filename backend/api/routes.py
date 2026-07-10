"""
FastAPI route handlers — REST endpoints + WebSocket relay.
"""
from __future__ import annotations
import asyncio
import json
import logging
import uuid
from pathlib import Path
from typing import Optional, List

from fastapi import (
    APIRouter, BackgroundTasks, Depends, File, Form,
    HTTPException, UploadFile, WebSocket, WebSocketDisconnect,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.api.schemas import (
    GenerateResponse, HealthResponse, SettingsPayload,
    TaskListResponse, TaskStatusResponse,
)
from backend.config import settings
from backend.models.db import SessionLocal, Task, TaskStatus, get_db
from backend.pipeline.memory import vram_stats
from backend.pipeline.preprocess import ValidationError, preprocess
from backend.worker import task_queue, manager

router = APIRouter()
logger = logging.getLogger(__name__)

# ── Health ────────────────────────────────────────────────────────────────────
@router.get("/health", response_model=HealthResponse)
async def health():
    stats = vram_stats()
    return HealthResponse(
        status="ok",
        gpu_name=stats.get("device_name"),
        vram_total_gb=stats.get("total_gb"),
        vram_free_gb=stats.get("free_gb"),
        queue_depth=task_queue.qsize(),
        worker_alive=True,
    )


# ── Generate ──────────────────────────────────────────────────────────────────
@router.post("/generate", response_model=GenerateResponse)
async def generate(
    files: List[UploadFile] = File(default=[]),
    file: Optional[UploadFile] = File(default=None),
    quality: str = Form(default="normal"),
    seed: int = Form(default=42),
    texture_prompt: Optional[str] = Form(default=None),
    texture_resolution: int = Form(default=1024),
    ss_steps: int = Form(default=12),
    ss_cfg: float = Form(default=7.5),
    slat_steps: int = Form(default=12),
    slat_cfg: float = Form(default=3.0),
    multi_image_mode: str = Form(default="stochastic"),
    db: Session = Depends(get_db),
):
    logger.info(f"Generate request: quality={quality}, seed={seed}, ss_steps={ss_steps}, "
                f"ss_cfg={ss_cfg}, slat_steps={slat_steps}, slat_cfg={slat_cfg}, "
                f"multi_image_mode={multi_image_mode}, files={len(files)}, "
                f"file={'yes' if file else 'no'}")

    if quality not in ("draft", "normal", "high", "ultra", "expert"):
        raise HTTPException(400, "quality must be draft | normal | high | ultra | expert")

    # Consolidate: prefer 'files' list; fall back to single 'file' for backward compat
    active_files = [f for f in files if f and f.filename] if files else []
    if not active_files and file and file.filename:
        active_files = [file]
    if not active_files:
        raise HTTPException(400, "No image files uploaded")

    task_id = str(uuid.uuid4())
    metas = []
    input_paths = []
    file_hashes = []
    for i, f in enumerate(active_files):
        f_bytes = await f.read()
        try:
            rgba, f_hash, meta = preprocess(f_bytes, f.filename or "upload.png", f"{task_id}_{i}")
            metas.append(meta)
            input_paths.append(meta["input_path"])
            file_hashes.append(f_hash)
        except ValidationError as exc:
            raise HTTPException(400, detail={"code": exc.code, "message": str(exc)})

    file_hash = file_hashes[0]
    meta = metas[0]

    # Deduplication check
    existing = (
        db.query(Task)
        .filter(Task.input_hash == file_hash, Task.status == TaskStatus.DONE)
        .order_by(Task.created_at.desc())
        .first()
    )
    if existing:
        logger.info(f"Dedup hit for hash {file_hash[:12]}… → task {existing.id}")
        return GenerateResponse(
            task_id=existing.id, queue_position=0, cached=True,
            message="Returning cached result for identical primary image"
        )

    # Create DB record
    db_task = Task(
        id=task_id, status=TaskStatus.QUEUED, quality=quality,
        texture_prompt=texture_prompt, texture_resolution=texture_resolution,
        **meta
    )
    db.add(db_task)
    db.commit()

    db_task.celery_id = "native_worker"
    db.commit()

    queue_depth = task_queue.qsize()
    await task_queue.put({
        "task_id": task_id,
        "input_image_paths": input_paths,
        "quality": quality,
        "seed": seed,
        "texture_prompt": texture_prompt,
        "texture_resolution": texture_resolution,
        "ss_steps": ss_steps,
        "ss_cfg": ss_cfg,
        "slat_steps": slat_steps,
        "slat_cfg": slat_cfg,
        "multi_image_mode": multi_image_mode
    })

    return GenerateResponse(task_id=task_id, queue_position=queue_depth)


# ── Task CRUD ─────────────────────────────────────────────────────────────────
@router.get("/tasks", response_model=TaskListResponse)
def list_tasks(
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
):
    offset = (page - 1) * page_size
    total = db.query(Task).count()
    tasks = (
        db.query(Task)
        .order_by(Task.created_at.desc())
        .offset(offset).limit(page_size)
        .all()
    )
    return TaskListResponse(
        tasks=[TaskStatusResponse(**t.to_dict()) for t in tasks],
        total=total, page=page, page_size=page_size,
    )


@router.get("/tasks/{task_id}", response_model=TaskStatusResponse)
def get_task(task_id: str, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    return TaskStatusResponse(**task.to_dict())


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: str, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    
    # Delete files
    for attr in ("glb_path", "obj_path", "thumb_path", "input_path"):
        p = getattr(task, attr, None)
        if p and Path(p).exists():
            Path(p).unlink(missing_ok=True)
    db.delete(task)
    db.commit()


# ── Downloads ─────────────────────────────────────────────────────────────────
def _serve_file(path: Optional[str], media_type: str, filename: str) -> FileResponse:
    if not path or not Path(path).exists():
        raise HTTPException(404, "File not available yet")
    return FileResponse(path, media_type=media_type,
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/download/{task_id}/glb")
def download_glb(task_id: str, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    return _serve_file(task.glb_path, "model/gltf-binary", f"{task_id}.glb")


@router.get("/download/{task_id}/obj")
def download_obj(task_id: str, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    return _serve_file(task.obj_path, "text/plain", f"{task_id}.obj")


@router.get("/download/{task_id}/thumbnail")
def download_thumbnail(task_id: str, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    return _serve_file(task.thumb_path, "image/jpeg", f"{task_id}_thumb.jpg")


# ── Settings ──────────────────────────────────────────────────────────────────
@router.get("/settings")
def get_settings():
    return {
        "low_vram_mode": settings.low_vram_mode,
        "fp16_enabled": settings.fp16_enabled,
        "slat_steps": settings.slat_steps,
        "sparse_resolution": settings.sparse_resolution,
        "guidance_scale": settings.slat_cfg,
        "target_face_count": settings.target_face_count,
        "texture_size": settings.texture_size,
        "export_glb": settings.export_glb,
        "export_obj": settings.export_obj,
    }


@router.post("/settings")
def update_settings(payload: SettingsPayload):
    data = payload.model_dump(exclude_none=True)
    # Map 'guidance_scale' → 'slat_cfg' since that's the actual config field name
    if "guidance_scale" in data:
        data["slat_cfg"] = data.pop("guidance_scale")
    for field, value in data.items():
        if hasattr(settings, field):
            setattr(settings, field, value)
    return get_settings()


# ── WebSocket relay ───────────────────────────────────────────────────────────
@router.websocket("/ws/{task_id}")
async def task_websocket(websocket: WebSocket, task_id: str):
    """
    Directly manage websocket connections for the task_id.
    """
    await manager.connect(websocket, task_id)
    try:
        while True:
            # Keep the connection open. The manager will push messages directly.
            # We just wait for the client to disconnect or the manager to disconnect us.
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, task_id)
        logger.info(f"WebSocket disconnected: {task_id}")
    except Exception as exc:
        manager.disconnect(websocket, task_id)
        logger.warning(f"WebSocket error for {task_id}: {exc}")

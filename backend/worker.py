import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from fastapi import WebSocket

from backend.config import settings
from backend.models.db import SessionLocal, Task as DBTask, TaskStatus

logger = logging.getLogger(__name__)

class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}
        self.task_states: dict[str, dict] = {}
        self.loop = None

    async def connect(self, websocket: WebSocket, task_id: str):
        await websocket.accept()
        if task_id not in self.active_connections:
            self.active_connections[task_id] = []
        self.active_connections[task_id].append(websocket)
        # Send cached state to late joiners
        cached = self.task_states.get(task_id)
        if cached:
            await websocket.send_text(json.dumps({"type": "state_snapshot", **cached}))

    def disconnect(self, websocket: WebSocket, task_id: str):
        if task_id in self.active_connections:
            if websocket in self.active_connections[task_id]:
                self.active_connections[task_id].remove(websocket)

    def broadcast_sync(self, task_id: str, message: dict):
        """Called from the synchronous GPU generation thread, safely pushes to the async event loop."""
        self.task_states[task_id] = message
        if self.loop is not None and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self._broadcast_async(task_id, message), self.loop)
        else:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._broadcast_async(task_id, message))
            except RuntimeError:
                pass

    async def _broadcast_async(self, task_id: str, message: dict):
        if task_id in self.active_connections:
            disconnected = []
            msg_str = json.dumps(message)
            for ws in self.active_connections[task_id]:
                try:
                    await ws.send_text(msg_str)
                except Exception:
                    disconnected.append(ws)
            for ws in disconnected:
                self.disconnect(ws, task_id)

manager = ConnectionManager()
task_queue = asyncio.Queue()

def _update_db(task_id: str, **kwargs) -> None:
    db = SessionLocal()
    try:
        task = db.query(DBTask).filter(DBTask.id == task_id).first()
        if not task:
            return
        for k, v in kwargs.items():
            if hasattr(task, k):
                setattr(task, k, v)
        task.updated_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        logger.error(f"DB update failed: {exc}")
        db.rollback()
    finally:
        db.close()

def generate_3d_sync(
    task_id: str, 
    input_image_paths: list[str], 
    quality: str, 
    seed: int, 
    texture_prompt: str = None, 
    texture_resolution: int = 1024,
    ss_steps: int = 12,
    ss_cfg: float = 7.5,
    slat_steps: int = 12,
    slat_cfg: float = 3.0,
    multi_image_mode: str = "stochastic"
):
    from backend.pipeline.trellis_runner import get_runner
    from backend.pipeline.postprocess import export_mesh
    from PIL import Image

    start_time = time.time()
    stage_times = {}

    def progress_cb(stage: str, pct: int, extra: dict) -> None:
        event = {"type": "progress", "stage": stage, "pct": pct, **extra}
        manager.broadcast_sync(task_id, {"task_id": task_id, **event})
        current_state = {"status": "running", "stage": stage, "progress": pct, **extra}
        manager.broadcast_sync(task_id, {"task_id": task_id, **current_state})
        _update_db(task_id, stage=stage, progress=max(0, pct))
        logger.info(f"[{task_id}] {stage} {pct}%")

    try:
        _update_db(task_id, status=TaskStatus.RUNNING)
        manager.broadcast_sync(task_id, {"task_id": task_id, "type": "stage_start", "stage": "preprocessing"})

        images = [Image.open(p).convert("RGBA") for p in input_image_paths]

        if quality == "draft":
            ss_steps = 6
            slat_steps = 6
        elif quality == "high":
            ss_steps = 20
            slat_steps = 20
        elif quality == "ultra":
            ss_steps = 30
            slat_steps = 30

        t_infer_start = time.time()
        manager.broadcast_sync(task_id, {"task_id": task_id, "type": "stage_start", "stage": "image_encoding", "stage_index": 3, "total_stages": 7})

        runner = get_runner()
        result = runner.generate(
            images, 
            progress_cb=progress_cb, 
            seed=seed,
            ss_steps=ss_steps,
            ss_cfg=ss_cfg,
            slat_steps=slat_steps,
            slat_cfg=slat_cfg,
            multi_image_mode=multi_image_mode
        )
        stage_times["inference"] = round(time.time() - t_infer_start, 2)
        oom_degraded = result.get("oom_degraded", False)

        t_post_start = time.time()
        manager.broadcast_sync(task_id, {"task_id": task_id, "type": "stage_start", "stage": "mesh_export", "stage_index": 6, "total_stages": 7})

        file_result = export_mesh(result, task_id, progress_cb, texture_prompt, texture_resolution)
        stage_times["postprocess"] = round(time.time() - t_post_start, 2)
        stage_times["total"] = round(time.time() - start_time, 2)

        _update_db(
            task_id,
            status=TaskStatus.DONE,
            stage="done",
            progress=100,
            oom_degraded=oom_degraded,
            glb_path=file_result.get("glb_path"),
            obj_path=file_result.get("obj_path"),
            thumb_path=file_result.get("thumb_path"),
            face_count=file_result.get("face_count"),
            vertex_count=file_result.get("vertex_count"),
            output_size=file_result.get("output_size"),
            gen_time=stage_times["total"],
            stage_times=stage_times,
        )

        complete_event = {
            "type": "complete",
            "glb_url": f"/api/download/{task_id}/glb" if file_result.get("glb_path") else None,
            "obj_url": f"/api/download/{task_id}/obj" if file_result.get("obj_path") else None,
            "thumb_url": f"/api/download/{task_id}/thumbnail",
            "oom_degraded": oom_degraded,
            "gen_time": stage_times["total"],
            "face_count": file_result.get("face_count"),
        }
        manager.broadcast_sync(task_id, {"task_id": task_id, **complete_event})
        return complete_event

    except Exception as exc:
        import traceback
        error_code = type(exc).__name__.upper()
        error_msg = str(exc)
        tb = traceback.format_exc()
        logger.error(f"[{task_id}] FAILED - {error_code}: {error_msg}\n{tb}")

        _update_db(
            task_id,
            status=TaskStatus.FAILED,
            stage="failed",
            error_code=error_code,
            error_msg=error_msg[:2000],
        )
        fatal_event = {"type": "fatal", "code": error_code, "message": error_msg}
        manager.broadcast_sync(task_id, {"task_id": task_id, **fatal_event})

async def generation_worker():
    loop = asyncio.get_running_loop()
    manager.loop = loop
    logger.info("Native FastAPI background worker started. Ready for GPU jobs.")
    while True:
        task_data = await task_queue.get()
        try:
            # Run in a separate thread to prevent blocking the FastAPI async event loop
            await loop.run_in_executor(
                None,
                generate_3d_sync,
                task_data["task_id"],
                task_data["input_image_paths"],
                task_data["quality"],
                task_data["seed"],
                task_data.get("texture_prompt"),
                task_data.get("texture_resolution", 1024),
                task_data.get("ss_steps", 12),
                task_data.get("ss_cfg", 7.5),
                task_data.get("slat_steps", 12),
                task_data.get("slat_cfg", 3.0),
                task_data.get("multi_image_mode", "stochastic")
            )
        except Exception as e:
            logger.error(f"Worker unhandled exception: {e}")
        finally:
            task_queue.task_done()

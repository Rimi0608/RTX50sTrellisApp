"""
Pydantic request / response schemas.
"""
from __future__ import annotations
from typing import Optional, List
from pydantic import BaseModel, Field


class GenerateResponse(BaseModel):
    task_id: str
    queue_position: int
    cached: bool = False
    message: str = "Job enqueued"


class TaskStatusResponse(BaseModel):
    id: str
    status: str
    stage: Optional[str] = None
    progress: int = 0
    quality: str = "normal"
    oom_degraded: bool = False
    texture_prompt: Optional[str] = None
    texture_resolution: int = 1024
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    image_w: Optional[int] = None
    image_h: Optional[int] = None
    face_count: Optional[int] = None
    vertex_count: Optional[int] = None
    output_size: Optional[int] = None
    gen_time: Optional[float] = None
    error_code: Optional[str] = None
    error_msg: Optional[str] = None
    has_glb: bool = False
    has_obj: bool = False
    has_thumb: bool = False


class TaskListResponse(BaseModel):
    tasks: List[TaskStatusResponse]
    total: int
    page: int
    page_size: int


class SettingsPayload(BaseModel):
    low_vram_mode: Optional[bool] = None
    fp16_enabled: Optional[bool] = None
    slat_steps: Optional[int] = Field(None, ge=4, le=30)
    sparse_resolution: Optional[int] = Field(None, ge=32, le=128)
    guidance_scale: Optional[float] = Field(None, ge=1.0, le=20.0)
    target_face_count: Optional[int] = Field(None, ge=10_000, le=1_000_000)
    texture_size: Optional[int] = None
    export_glb: Optional[bool] = None
    export_obj: Optional[bool] = None


class HealthResponse(BaseModel):
    status: str
    gpu_name: Optional[str] = None
    vram_total_gb: Optional[float] = None
    vram_free_gb: Optional[float] = None
    queue_depth: int = 0
    worker_alive: bool = False
    app_version: str = "1.0.0"

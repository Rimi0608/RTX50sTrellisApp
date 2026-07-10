"""
Central configuration. All values can be overridden via .env or env vars.
Import `settings` everywhere; never hard-code values.
"""
from __future__ import annotations
from pathlib import Path
from typing import List

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
except ImportError:
    raise SystemExit("pip install pydantic-settings")

import torch


ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        protected_namespaces=('settings_',),
        extra="ignore",
    )

    # App
    app_name: str = "TRELLIS 3D Generator"
    debug: bool = False
    secret_key: str = "change-me-in-production"
    frontend_origin: str = "http://localhost:5173"

    # Inference / VRAM
    low_vram_mode: bool = False
    fp16_enabled: bool = True
    use_xformers: bool = False

    # SLAT prior sampler — normal quality
    slat_steps: int = 12
    slat_cfg: float = 7.5
    sparse_resolution: int = 64

    # Degraded quality (OOM fallback)
    slat_steps_degraded: int = 8
    sparse_resolution_degraded: int = 48
    slat_cfg_degraded: float = 6.0

    # SLAT decoder sampler
    slat_decode_steps: int = 12
    slat_decode_cfg: float = 3.0

    # Mesh post-processing
    target_face_count: int = 100_000
    texture_size: int = 1024
    export_glb: bool = True
    export_obj: bool = True
    thumbnail_size: int = 512

    # Model identifiers
    trellis_model_id: str = "JeffreyXiang/TRELLIS-image-large"
    rembg_model: str = "isnet-general-use"

    # Input validation
    max_upload_mb: int = 16
    max_image_dim: int = 2048
    allowed_mime_types: List[str] = ["image/jpeg", "image/png", "image/webp"]

    # Storage paths (strictly self-contained inside project root)
    output_dir: Path = ROOT_DIR / "outputs"
    input_dir: Path = ROOT_DIR / "inputs"
    db_path: Path = ROOT_DIR / "trellis.db"
    model_cache_dir: Path = ROOT_DIR / "model_cache"

    # Redis / Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_task_soft_time_limit: int = 1500  # 25 min
    celery_task_hard_time_limit: int = 1800  # 30 min

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path.resolve()}"

    @property
    def torch_dtype(self):
        return torch.float16 if self.fp16_enabled else torch.float32

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def ensure_dirs(self) -> None:
        for d in (self.output_dir, self.input_dir, self.model_cache_dir, Path("./logs")):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()

"""
SQLAlchemy ORM models and session factory.
Run migrations with: alembic upgrade head
"""
from __future__ import annotations
import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, Float, Integer,
    JSON, String, Text, create_engine, func,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import settings


class Base(DeclarativeBase):
    pass


class TaskStatus(str, enum.Enum):
    QUEUED    = "queued"
    RUNNING   = "running"
    DONE      = "done"
    FAILED    = "failed"
    CANCELLED = "cancelled"


class Task(Base):
    __tablename__ = "tasks"

    id           = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at   = Column(DateTime, default=datetime.utcnow)
    updated_at   = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    status       = Column(Enum(TaskStatus), default=TaskStatus.QUEUED, index=True)
    stage        = Column(String(64), nullable=True)
    progress     = Column(Integer, default=0)         # 0-100
    quality      = Column(String(16), default="normal")
    oom_degraded = Column(Boolean, default=False)
    texture_prompt = Column(String(1024), nullable=True)
    texture_resolution = Column(Integer, default=1024)

    # Input
    input_hash   = Column(String(64), index=True)    # SHA-256 for dedup
    input_path   = Column(String(512))
    input_size   = Column(Integer)
    image_w      = Column(Integer, nullable=True)
    image_h      = Column(Integer, nullable=True)

    # Output
    glb_path     = Column(String(512), nullable=True)
    obj_path     = Column(String(512), nullable=True)
    thumb_path   = Column(String(512), nullable=True)
    face_count   = Column(Integer, nullable=True)
    vertex_count = Column(Integer, nullable=True)
    output_size  = Column(Integer, nullable=True)

    # Timing
    queue_time   = Column(Float, nullable=True)
    gen_time     = Column(Float, nullable=True)
    stage_times  = Column(JSON, nullable=True)       # {stage_name: seconds}

    # Error
    error_code   = Column(String(64), nullable=True)
    error_msg    = Column(Text, nullable=True)

    # Celery job reference
    celery_id    = Column(String(36), nullable=True)

    def to_dict(self) -> dict:
        return {
            "id":           self.id,
            "status":       self.status.value if self.status else None,
            "stage":        self.stage,
            "progress":     self.progress,
            "quality":      self.quality,
            "oom_degraded": self.oom_degraded,
            "texture_prompt": self.texture_prompt,
            "texture_resolution": self.texture_resolution,
            "created_at":   self.created_at.isoformat() if self.created_at else None,
            "updated_at":   self.updated_at.isoformat() if self.updated_at else None,
            "image_w":      self.image_w,
            "image_h":      self.image_h,
            "face_count":   self.face_count,
            "vertex_count": self.vertex_count,
            "output_size":  self.output_size,
            "gen_time":     self.gen_time,
            "error_code":   self.error_code,
            "error_msg":    self.error_msg,
            "has_glb":      self.glb_path is not None,
            "has_obj":      self.obj_path is not None,
            "has_thumb":    self.thumb_path is not None,
        }


# ── Engine & Session ──────────────────────────────────────────────────────────
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},  # needed for SQLite
    echo=settings.debug,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


def get_db():
    """FastAPI dependency that yields a DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

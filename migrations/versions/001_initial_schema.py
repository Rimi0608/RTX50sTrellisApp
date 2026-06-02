"""Initial schema

Revision ID: 001
Revises:
Create Date: 2024-01-01
"""
from alembic import op
import sqlalchemy as sa

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tasks",
        sa.Column("id",           sa.String(36),  primary_key=True),
        sa.Column("created_at",   sa.DateTime,    nullable=True),
        sa.Column("updated_at",   sa.DateTime,    nullable=True),
        sa.Column("status",       sa.String(16),  nullable=True, index=True),
        sa.Column("stage",        sa.String(64),  nullable=True),
        sa.Column("progress",     sa.Integer,     default=0),
        sa.Column("quality",      sa.String(16),  default="normal"),
        sa.Column("oom_degraded", sa.Boolean,     default=False),
        sa.Column("input_hash",   sa.String(64),  nullable=True, index=True),
        sa.Column("input_path",   sa.String(512), nullable=True),
        sa.Column("input_size",   sa.Integer,     nullable=True),
        sa.Column("image_w",      sa.Integer,     nullable=True),
        sa.Column("image_h",      sa.Integer,     nullable=True),
        sa.Column("glb_path",     sa.String(512), nullable=True),
        sa.Column("obj_path",     sa.String(512), nullable=True),
        sa.Column("thumb_path",   sa.String(512), nullable=True),
        sa.Column("face_count",   sa.Integer,     nullable=True),
        sa.Column("vertex_count", sa.Integer,     nullable=True),
        sa.Column("output_size",  sa.Integer,     nullable=True),
        sa.Column("queue_time",   sa.Float,       nullable=True),
        sa.Column("gen_time",     sa.Float,       nullable=True),
        sa.Column("stage_times",  sa.JSON,        nullable=True),
        sa.Column("error_code",   sa.String(64),  nullable=True),
        sa.Column("error_msg",    sa.Text,        nullable=True),
        sa.Column("celery_id",    sa.String(36),  nullable=True),
    )
    op.create_table(
        "settings",
        sa.Column("key",   sa.String(64), primary_key=True),
        sa.Column("value", sa.Text,       nullable=True),
        sa.Column("type",  sa.String(16), default="str"),
    )


def downgrade() -> None:
    op.drop_table("settings")
    op.drop_table("tasks")

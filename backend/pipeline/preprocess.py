"""
Stage 1 & 2 — input validation, resizing, SHA-256 hashing, background removal.
All CPU work; no GPU required.
"""
from __future__ import annotations
import hashlib
import io
import logging
import mimetypes
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, UnidentifiedImageError

from backend.config import settings

logger = logging.getLogger(__name__)

# rembg session is module-level so it loads the model once per worker process
_rembg_session = None


def _get_rembg_session():
    global _rembg_session
    if _rembg_session is None:
        try:
            from rembg import new_session
            logger.info(f"Loading rembg model: {settings.rembg_model}")
            _rembg_session = new_session(
                settings.rembg_model,
                providers=["CUDAExecutionProvider", "CPUExecutionProvider"]
            )
            logger.info("rembg model loaded (GPU/CPU)")
        except ImportError:
            logger.warning("rembg not installed — background removal disabled")
    return _rembg_session


class ValidationError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def _sniff_image_type(data: bytes) -> str | None:
    """Detect image type from magic bytes. Returns 'jpeg', 'png', 'webp', or None."""
    if data[:3] == b'\xff\xd8\xff':
        return "jpeg"
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return "png"
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return "webp"
    return None


def validate_and_load(file_bytes: bytes, filename: str) -> Image.Image:
    """
    Validate upload: size, MIME type, decodable image.
    Returns a PIL Image in RGB or RGBA mode.
    """
    # Size check
    size = len(file_bytes)
    if size > settings.max_upload_bytes:
        raise ValidationError(
            "FILE_TOO_LARGE",
            f"File is {size / 1e6:.1f} MB; limit is {settings.max_upload_mb} MB"
        )

    # MIME type check (from content, not filename)
    mime, _ = mimetypes.guess_type(filename)
    if mime not in settings.allowed_mime_types:
        # Sniff from magic bytes (imghdr removed in Python 3.13)
        kind = _sniff_image_type(file_bytes)
        mime = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}.get(kind or "", mime or "")
        if mime not in settings.allowed_mime_types:
            raise ValidationError("INVALID_TYPE", f"File type not allowed: {mime}")

    # Decode
    try:
        img = Image.open(io.BytesIO(file_bytes))
        img.verify()
        img = Image.open(io.BytesIO(file_bytes))  # re-open after verify()
    except UnidentifiedImageError as exc:
        raise ValidationError("CORRUPT_IMAGE", f"Cannot decode image: {exc}") from exc

    return img


def resize_if_needed(img: Image.Image) -> Image.Image:
    """Lanczos-downsample if either dimension exceeds max_image_dim."""
    w, h = img.size
    max_dim = settings.max_image_dim
    if w <= max_dim and h <= max_dim:
        return img
    scale = max_dim / max(w, h)
    new_w, new_h = int(w * scale), int(h * scale)
    logger.info(f"Resizing image {w}x{h} -> {new_w}x{new_h}")
    return img.resize((new_w, new_h), Image.LANCZOS)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def has_transparency(img: Image.Image) -> bool:
    """Return True if the image already has a meaningful alpha channel."""
    if img.mode not in ("RGBA", "LA"):
        return False
    extrema = img.getextrema()
    alpha_min = extrema[-1][0]
    return alpha_min < 250  # at least some non-opaque pixels


def remove_background(img: Image.Image) -> Image.Image:
    """
    Run rembg background removal and return an RGBA image.
    Falls back to a white-background RGBA if rembg is unavailable.
    """
    session = _get_rembg_session()

    if session is None:
        logger.warning("rembg unavailable — converting to RGBA without BG removal")
        return img.convert("RGBA")

    if has_transparency(img):
        logger.info("Image already has alpha channel — skipping BG removal")
        return img.convert("RGBA")

    logger.info("Running background removal (CPU)…")
    try:
        from rembg import remove
        result = remove(
            img,
            session=session,
        )
        logger.info("Background removal complete")
        return result.convert("RGBA")
    except Exception as exc:
        logger.error(f"rembg failed: {exc} — returning original as RGBA")
        return img.convert("RGBA")


def save_input(img: Image.Image, task_id: str) -> Path:
    """Save the preprocessed RGBA image to disk and return its path."""
    settings.input_dir.mkdir(parents=True, exist_ok=True)
    path = settings.input_dir / f"{task_id}.png"
    img.save(path, format="PNG")
    logger.info(f"Saved preprocessed input: {path}")
    return path


def preprocess(file_bytes: bytes, filename: str, task_id: str) -> Tuple[Image.Image, str, dict]:
    """
    Full preprocessing pipeline.
    Returns: (rgba_image, file_hash, metadata_dict)
    """
    file_hash = sha256(file_bytes)
    img = validate_and_load(file_bytes, filename)
    img = resize_if_needed(img)
    w, h = img.size
    rgba = remove_background(img)
    saved_path = save_input(rgba, task_id)
    meta = {
        "input_hash": file_hash,
        "input_path": str(saved_path),
        "input_size": len(file_bytes),
        "image_w": w,
        "image_h": h,
    }
    return rgba, file_hash, meta

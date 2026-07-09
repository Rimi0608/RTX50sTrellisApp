"""
TRELLIS model lifecycle and inference runner.
The TrellisRunner is a singleton owned by the FastAPI worker process.
It loads models once on first use and keeps them alive between tasks.
"""
from __future__ import annotations
import logging
import time
from pathlib import Path
from typing import Callable, Optional, Any

import torch
from PIL import Image

from backend.config import settings
from backend.pipeline.memory import flush_vram, free_vram_gb

logger = logging.getLogger(__name__)

# Progress callback type: (stage_name, pct, extra_dict) -> None
ProgressCB = Callable[[str, int, dict], None]


class TrellisRunner:
    """
    Wraps the TRELLIS pipeline with:
    - Lazy model loading (first inference call)
    - Per-step progress callbacks
    - OOM recovery (reduced quality fallback)
    """

    def __init__(self):
        self._pipeline = None
        self._loaded = False

    # -- Model loading ---------------------------------------------------------

    def _load_models(self) -> None:
        if self._loaded and self._pipeline is not None:
            return
        import os
        from pathlib import Path

        # ── Force all model downloads into the project-local cache dir ──
        cache_root = Path(settings.model_cache_dir).resolve()
        hf_cache = str(cache_root / "huggingface")
        torch_cache = str(cache_root / "torch")
        os.environ['HF_HOME'] = hf_cache
        os.environ['HF_HUB_CACHE'] = str(cache_root / "huggingface" / "hub")
        os.environ['TORCH_HOME'] = torch_cache
        os.environ['HF_HUB_DISABLE_SYMLINKS_WARNING'] = '1'

        # ── Ensure CUDA 12.x DLLs are discoverable for cumm/spconv ──
        # cumm-cu126 is linked against CUDA 12 runtime (cudart64_12.dll),
        # but PyTorch may ship with CUDA 13 (cudart64_13.dll).
        # Register the system CUDA toolkit's bin dir so Windows can find
        # the correct DLLs at import time.
        cuda_path = os.environ.get('CUDA_PATH', '')
        if cuda_path:
            cuda_bin = Path(cuda_path) / 'bin'
            if cuda_bin.exists():
                os.add_dll_directory(str(cuda_bin))
                logger.info(f"Added CUDA DLL directory: {cuda_bin}")

        os.environ['SPCONV_ALGO'] = 'native'
        if settings.use_xformers:
            os.environ['ATTN_BACKEND'] = 'xformers'
        else:
            os.environ['ATTN_BACKEND'] = 'sdpa'
        # Use xformers for sparse attention on Windows
        os.environ['SPARSE_ATTN_BACKEND'] = 'xformers'
        
        # Disable xFormers for DINOv2 because it lacks RTX 5000 (compute capability 12.0) support
        os.environ['XFORMERS_DISABLED'] = '1'

        logger.info(f"Loading TRELLIS pipeline: {settings.trellis_model_id}")
        t0 = time.time()

        import sys
        _root = Path(__file__).resolve().parent.parent.parent
        for _sub in ["trellis_src", "kaolin"]:
            _p = str(_root / _sub)
            if _p not in sys.path and (_root / _sub).exists():
                sys.path.insert(0, _p)
        while "" in sys.path:
            sys.path.remove("")
        while str(_root) in sys.path:
            sys.path.remove(str(_root))
        sys.path.append(str(_root))

        try:
            from trellis.pipelines import TrellisImageTo3DPipeline
        except ImportError as exc:
            self._loaded = False
            self._pipeline = None
            raise RuntimeError(
                "TRELLIS not installed. Check that kaolin and trellis_src are present."
            ) from exc

        try:
            pipeline = TrellisImageTo3DPipeline.from_pretrained(
                settings.trellis_model_id,
            )
            if pipeline is None:
                raise RuntimeError(
                    f"TrellisImageTo3DPipeline.from_pretrained({settings.trellis_model_id}) returned None."
                )

            # Move entire pipeline to CUDA for inference
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA is required but not available. CPU execution is disabled to prevent system lockups.")
            logger.info("Moving TRELLIS pipeline models to CUDA VRAM (~15GB)...")
            pipeline.cuda()
            logger.info("TRELLIS pipeline moved to CUDA successfully")

            self._pipeline = pipeline
            self._loaded = True
            logger.info(f"TRELLIS loaded in {time.time() - t0:.1f}s")
        except Exception as exc:
            self._loaded = False
            self._pipeline = None
            logger.error(f"Failed to load TRELLIS pipeline: {exc}", exc_info=True)
            raise

    # -- Public API ------------------------------------------------------------

    def generate(
        self,
        rgba: Image.Image,
        progress_cb: ProgressCB,
        seed: int = 42,
    ) -> dict:
        """
        Run the full TRELLIS inference pipeline.
        Returns dict with key 'outputs' containing decoded mesh/gaussian/rf.
        """
        self._load_models()
        if self._pipeline is None:
            raise RuntimeError("TRELLIS pipeline is None after _load_models(). Check logs for model loading errors.")

        progress_cb("loading_pipeline", 5, {})

        # Use TRELLIS's built-in run() which handles the full pipeline:
        #   preprocess -> encode_image -> sample_sparse_structure
        #   -> sample_slat -> decode_slat
        progress_cb("generating", 10, {})

        try:
            outputs = self._pipeline.run(
                rgba,
                seed=seed,
                formats=["mesh", "gaussian"],
                preprocess_image=True,  # Let TRELLIS handle cropping/resizing to 518x518
                sparse_structure_sampler_params={
                    "steps": settings.slat_steps,
                    "cfg_strength": settings.slat_cfg,
                },
                slat_sampler_params={
                    "steps": settings.slat_decode_steps,
                    "cfg_strength": settings.slat_decode_cfg,
                },
            )
        except torch.cuda.OutOfMemoryError:
            logger.warning("CUDA OOM - retrying with reduced quality")
            flush_vram()
            progress_cb("generating", 10, {"oom_degraded": True})
            outputs = self._pipeline.run(
                rgba,
                seed=seed,
                formats=["mesh"],
                preprocess_image=True,
                sparse_structure_sampler_params={
                    "steps": settings.slat_steps_degraded,
                    "cfg_strength": settings.slat_cfg_degraded,
                },
                slat_sampler_params={
                    "steps": settings.slat_steps_degraded,
                    "cfg_strength": settings.slat_decode_cfg,
                },
            )

        progress_cb("generating", 80, {})
        flush_vram()

        return {"outputs": outputs, "oom_degraded": False, "oom_level": 0}


# Module-level singleton
_runner: Optional[TrellisRunner] = None


def get_runner() -> TrellisRunner:
    global _runner
    if _runner is None:
        _runner = TrellisRunner()
    return _runner

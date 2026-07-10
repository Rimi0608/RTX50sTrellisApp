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
            
            logger.info("Setting default dtype to float16 to prevent System RAM spikes...")
            original_dtype = torch.get_default_dtype()
            torch.set_default_dtype(torch.float16)
            
            # Initialize Pipeline directly into FP16 (takes ~5.6GB System RAM max instead of ~11.2GB)
            pipeline = TrellisImageTo3DPipeline.from_pretrained(
                settings.trellis_model_id,
            )
            
            torch.set_default_dtype(original_dtype)
            
            if pipeline is None:
                raise RuntimeError(
                    f"TrellisImageTo3DPipeline.from_pretrained({settings.trellis_model_id}) returned None."
                )

            # Check GPU VRAM and load dynamically in FP16 to keep models 100% in VRAM
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA is required but not available. CPU execution is disabled to prevent system lockups.")
            
            total_vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
            logger.info("Casting all TRELLIS models to FP16 (torch.float16)...")
            
            # Convert models to FP16 to fit 100% inside 8GB VRAM (takes ~5.6GB total)
            for name, model in pipeline.models.items():
                pipeline.models[name] = model.half()
                # TRELLIS LayerNorm32/GroupNorm32 force input to float32, so their weights must also be float32
                # We only target these custom classes by name, leaving standard nn.LayerNorm (like in DINOv2) as FP16
                for module in pipeline.models[name].modules():
                    if type(module).__name__ in ["LayerNorm32", "GroupNorm32", "ChannelLayerNorm32", "SparseLayerNorm32", "SparseGroupNorm32"]:
                        module.float()
            
            if total_vram_gb >= 7.5 or not settings.low_vram_mode:
                logger.info(f"GPU VRAM ({total_vram_gb:.1f} GB) >= 7.5GB. Moving models to GPU VRAM permanently (~5.6 GB)...")
            else:
                logger.warning(f"GPU VRAM ({total_vram_gb:.1f} GB) < 7.5GB. Moving models to GPU VRAM in FP16. May cause OOM if too low.")
            
            pipeline.cuda()
            
            # Aggressively force Python to garbage collect the original 5.6GB CPU parameters
            import gc
            gc.collect()
            logger.info("TRELLIS pipeline loaded 100% into GPU VRAM (FP16) successfully!")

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
        images: list[Image.Image],
        progress_cb: ProgressCB,
        seed: int = 42,
        ss_steps: int = 12,
        ss_cfg: float = 7.5,
        slat_steps: int = 12,
        slat_cfg: float = 3.0,
        multi_image_mode: str = "stochastic"
    ) -> dict:
        """
        Run the full TRELLIS inference pipeline (single or multi-image).
        Returns dict with key 'outputs' containing decoded mesh/gaussian/rf.
        """
        self._load_models()
        if self._pipeline is None:
            raise RuntimeError("TRELLIS pipeline is None after _load_models(). Check logs for model loading errors.")

        progress_cb("loading_pipeline", 5, {})
        progress_cb("generating", 10, {})

        ss_params = {"steps": ss_steps, "cfg_strength": ss_cfg}
        slat_params = {"steps": slat_steps, "cfg_strength": slat_cfg}

        try:
            if len(images) > 1:
                logger.info(f"Running Multi-Image Conditioning ({len(images)} images) mode={multi_image_mode}")
                outputs = self._pipeline.run_multi_image(
                    images,
                    seed=seed,
                    formats=["mesh", "gaussian"],
                    preprocess_image=True, # We preprocess centrally before passing here
                    sparse_structure_sampler_params=ss_params,
                    slat_sampler_params=slat_params,
                    mode=multi_image_mode
                )
            else:
                logger.info("Running Single-Image Conditioning")
                outputs = self._pipeline.run(
                    images[0],
                    seed=seed,
                    formats=["mesh", "gaussian"],
                    preprocess_image=True, # We preprocess centrally before passing here
                    sparse_structure_sampler_params=ss_params,
                    slat_sampler_params=slat_params,
                )
        except torch.cuda.OutOfMemoryError:
            logger.warning("CUDA OOM - retrying with reduced quality")
            flush_vram()
            progress_cb("generating", 10, {"oom_degraded": True})
            
            degraded_ss = {"steps": settings.slat_steps_degraded, "cfg_strength": settings.slat_cfg_degraded}
            degraded_slat = {"steps": settings.slat_steps_degraded, "cfg_strength": settings.slat_decode_cfg}
            
            if len(images) > 1:
                outputs = self._pipeline.run_multi_image(
                    images,
                    seed=seed,
                    formats=["mesh"],
                    preprocess_image=True,
                    sparse_structure_sampler_params=degraded_ss,
                    slat_sampler_params=degraded_slat,
                    mode=multi_image_mode
                )
            else:
                outputs = self._pipeline.run(
                    images[0],
                    seed=seed,
                    formats=["mesh"],
                    preprocess_image=True,
                    sparse_structure_sampler_params=degraded_ss,
                    slat_sampler_params=degraded_slat,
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

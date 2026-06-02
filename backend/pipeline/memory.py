"""
VRAM management utilities.
VRAMManager is a singleton that tracks which model components are resident on
GPU and handles safe eviction + loading between pipeline stages.
"""
from __future__ import annotations
import gc
import logging
from contextlib import contextmanager
from typing import Dict, List, Optional

import torch

logger = logging.getLogger(__name__)


class OOMError(RuntimeError):
    """Raised when a pipeline stage hits CUDA out-of-memory."""
    def __init__(self, stage: str, level: int = 0):
        self.stage = stage
        self.level = level
        super().__init__(f"CUDA OOM in stage '{stage}' at recovery level {level}")


def vram_stats() -> dict:
    if not torch.cuda.is_available():
        return {"available": False}
    props = torch.cuda.get_device_properties(0)
    alloc = torch.cuda.memory_allocated(0)
    reserved = torch.cuda.memory_reserved(0)
    total = props.total_memory
    return {
        "available": True,
        "total_gb":    round(total / 1e9, 2),
        "allocated_gb": round(alloc / 1e9, 2),
        "reserved_gb":  round(reserved / 1e9, 2),
        "free_gb":      round((total - reserved) / 1e9, 2),
        "device_name":  props.name,
    }


def free_vram_gb() -> float:
    if not torch.cuda.is_available():
        return 0.0
    props = torch.cuda.get_device_properties(0)
    reserved = torch.cuda.memory_reserved(0)
    return (props.total_memory - reserved) / 1e9


def flush_vram() -> None:
    """Aggressively free VRAM — call between pipeline stages."""
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.synchronize()


class VRAMManager:
    """
    Tracks model components by name.
    Call stage() to ensure exactly the needed components are on GPU.
    All others are offloaded to CPU RAM automatically.
    """

    def __init__(self):
        self._registry: Dict[str, torch.nn.Module] = {}
        self._resident: set[str] = set()

    def register(self, name: str, module: torch.nn.Module) -> None:
        """Register a model component. Starts on CPU."""
        self._registry[name] = module.cpu()
        logger.debug(f"VRAMManager: registered '{name}'")

    def offload_all(self) -> None:
        for name in list(self._resident):
            self._registry[name].cpu()
            self._resident.discard(name)
        flush_vram()

    def _load(self, name: str) -> None:
        if name not in self._registry:
            raise KeyError(f"Component '{name}' not registered")
        self._registry[name].cuda()
        self._resident.add(name)

    def _evict(self, name: str) -> None:
        self._registry[name].cpu()
        self._resident.discard(name)

    @contextmanager
    def stage(self, stage_name: str, requires: List[str]):
        """
        Context manager for a pipeline stage.
        Evicts all GPU components not in `requires`, then loads `requires`.
        Raises OOMError on torch.cuda.OutOfMemoryError.
        """
        # Evict components not needed by this stage
        to_evict = self._resident - set(requires)
        for name in to_evict:
            logger.debug(f"  [{stage_name}] evicting '{name}'")
            self._evict(name)
        flush_vram()

        before = vram_stats()
        logger.info(
            f"[{stage_name}] VRAM before load: "
            f"{before.get('allocated_gb', 0):.2f} GB alloc / "
            f"{before.get('free_gb', 0):.2f} GB free"
        )

        # Load required components
        for name in requires:
            if name not in self._resident:
                logger.debug(f"  [{stage_name}] loading '{name}' → GPU")
                self._load(name)

        after = vram_stats()
        logger.info(
            f"[{stage_name}] VRAM after load:  "
            f"{after.get('allocated_gb', 0):.2f} GB alloc / "
            f"{after.get('free_gb', 0):.2f} GB free"
        )

        try:
            yield
        except torch.cuda.OutOfMemoryError as exc:
            logger.error(f"[{stage_name}] CUDA OOM: {exc}")
            flush_vram()
            raise OOMError(stage=stage_name) from exc
        finally:
            flush_vram()


# Module-level singleton — imported by trellis_runner
vram_mgr = VRAMManager()

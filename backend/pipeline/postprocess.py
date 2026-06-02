"""
Stage 6 & 7 — mesh simplification, GLB/OBJ export, thumbnail generation.
All CPU work; runs after GPU stages complete.
"""
from __future__ import annotations
import io
import logging
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image

from backend.config import settings
from backend.pipeline.texture_gen import generate_pbr_materials

logger = logging.getLogger(__name__)


def _make_output_dir(task_id: str) -> Path:
    d = settings.output_dir / task_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def export_mesh(trellis_outputs: dict, task_id: str, progress_cb, texture_prompt: str = None, texture_resolution: int = 1024) -> dict:
    """
    Convert TRELLIS raw outputs → GLB + OBJ + thumbnail.
    Uses TRELLIS's own postprocessing_utils for conversion then trimesh for export.
    Returns dict with file paths and mesh stats.
    """
    try:
        from trellis.utils import postprocessing_utils
    except ImportError:
        logger.warning("TRELLIS postprocessing_utils not found — using trimesh fallback")
        postprocessing_utils = None

    out_dir = _make_output_dir(task_id)
    outputs = trellis_outputs.get("outputs")
    result = {}

    progress_cb("mesh_export", 83, {})

    # ── GLB export ─────────────────────────────────────────────────────────
    if settings.export_glb and outputs:
        glb_path = out_dir / f"{task_id}.glb"
        glb_exported = False

        # Method 1: TRELLIS postprocessing_utils (requires diff_gaussian_rasterization)
        if postprocessing_utils and outputs.get("gaussian"):
            logger.info("Generating GLB with texture baking...")
            try:
                glb = postprocessing_utils.to_glb(
                    outputs["gaussian"][0],
                    outputs["mesh"][0],
                    simplify=1 - (settings.target_face_count / 500_000),
                    texture_size=settings.texture_size,
                    debug=False,
                )
                glb.export(str(glb_path))
                glb_exported = True
            except Exception as exc:
                logger.warning(f"TRELLIS GLB export failed ({exc}), trying trimesh fallback")

        # Method 2: Trimesh fallback (no Gaussian splatting needed)
        if not glb_exported and outputs.get("mesh"):
            logger.info("Generating GLB via trimesh fallback...")
            try:
                import trimesh
                mesh_obj = outputs["mesh"][0]
                verts = mesh_obj.vertices.cpu().numpy()
                faces = mesh_obj.faces.cpu().numpy()
                tri_mesh = trimesh.Trimesh(vertices=verts, faces=faces)
                tri_mesh.fix_normals()
                tri_mesh.export(str(glb_path))
                glb_exported = True
            except Exception as exc:
                logger.error(f"Trimesh GLB export also failed: {exc}")

        if glb_exported:
            result["glb_path"] = str(glb_path)
            result["output_size"] = glb_path.stat().st_size
            logger.info(f"GLB exported: {glb_path} ({result['output_size'] / 1e6:.1f} MB)")

            # Extract stats from the mesh
            try:
                import trimesh
                loaded = trimesh.load(str(glb_path))
                if hasattr(loaded, "vertices"):
                    result["vertex_count"] = len(loaded.vertices)
                    result["face_count"] = len(loaded.faces)
                elif hasattr(loaded, "geometry"):
                    geom = list(loaded.geometry.values())
                    if geom:
                        result["vertex_count"] = sum(len(g.vertices) for g in geom)
                        result["face_count"] = sum(len(g.faces) for g in geom)
            except Exception as e:
                logger.warning(f"Could not read mesh stats: {e}")
                
        # ── Apply AI Textures if requested ──────────────────────────────────────
        if glb_exported and texture_prompt:
            logger.info(f"Applying AI Texture from prompt: {texture_prompt}")
            try:
                import trimesh
                
                # 1. Generate Textures
                pbr_maps = generate_pbr_materials(texture_prompt, texture_resolution)
                
                # Save maps to disk for GLB referencing
                albedo_path = out_dir / "albedo.jpg"
                normal_path = out_dir / "normal.jpg"
                roughness_path = out_dir / "roughness.jpg"
                metallic_path = out_dir / "metallic.jpg"
                
                pbr_maps["albedo"].save(albedo_path)
                pbr_maps["normal"].save(normal_path)
                pbr_maps["roughness"].save(roughness_path)
                pbr_maps["metallic"].save(metallic_path)
                
                # 2. Load the exported GLB
                scene = trimesh.load(str(glb_path))
                
                # Setup material
                mat = trimesh.visual.material.PBRMaterial(
                    name="AI_Material",
                    baseColorTexture=trimesh.visual.texture.Texture(Image.open(albedo_path)),
                    normalTexture=trimesh.visual.texture.Texture(Image.open(normal_path)),
                    metallicRoughnessTexture=trimesh.visual.texture.Texture(Image.open(roughness_path)) # Trimesh combines them if needed, or we just pass roughness
                )
                
                # 3. Apply material and UVs
                if hasattr(scene, 'geometry'):
                    for geom_name, geom in scene.geometry.items():
                        # If mesh has no UVs, generate them
                        if not hasattr(geom.visual, 'uv') or geom.visual.uv is None or len(geom.visual.uv) == 0:
                            import xatlas
                            vmap, faces, uv = xatlas.parametrize(geom.vertices, geom.faces)
                            geom = trimesh.Trimesh(geom.vertices[vmap], faces, visual=trimesh.visual.TextureVisuals(uv=uv, material=mat))
                            scene.geometry[geom_name] = geom
                        else:
                            geom.visual.material = mat
                            
                # Re-export GLB with new materials
                scene.export(str(glb_path))
                logger.info("Successfully applied AI generated PBR material to GLB.")
                
            except Exception as exc:
                logger.error(f"Failed to apply AI textures: {exc}")

    progress_cb("mesh_export", 90, {})

    # ── OBJ export ─────────────────────────────────────────────────────────
    if settings.export_obj and postprocessing_utils and outputs:
        logger.info("Generating OBJ…")
        try:
            import trimesh
            # Load from GLB if available, otherwise convert mesh directly
            if result.get("glb_path"):
                scene = trimesh.load(result["glb_path"])
            else:
                # Fallback: convert TRELLIS mesh output directly
                mesh_obj = outputs["mesh"][0]
                verts = mesh_obj.vertices.cpu().numpy()
                faces = mesh_obj.faces.cpu().numpy()
                scene = trimesh.Trimesh(vertices=verts, faces=faces)

            obj_path = out_dir / f"{task_id}.obj"
            if isinstance(scene, trimesh.Scene):
                combined = trimesh.util.concatenate(list(scene.geometry.values()))
                combined.export(str(obj_path))
            else:
                scene.export(str(obj_path))
            result["obj_path"] = str(obj_path)
            logger.info(f"OBJ exported: {obj_path}")
        except Exception as exc:
            logger.error(f"OBJ export failed: {exc}")

    progress_cb("mesh_export", 94, {})

    # ── Thumbnail ────────────────────────────────────────────────────────
    thumb_path = _render_thumbnail(trellis_outputs, out_dir, task_id)
    if thumb_path:
        result["thumb_path"] = str(thumb_path)

    progress_cb("mesh_export", 100, {})
    return result


def _render_thumbnail(trellis_outputs: dict, out_dir: Path, task_id: str) -> Optional[Path]:
    """Render a preview thumbnail using pyrender (CPU software renderer)."""
    outputs = trellis_outputs.get("outputs")
    if not outputs:
        return None

    thumb_path = out_dir / f"{task_id}_thumb.jpg"

    # Try TRELLIS render_utils first
    try:
        from trellis.utils import render_utils
        video = render_utils.render_video(outputs["gaussian"][0])
        if video and len(video) > 0:
            frame = video[0]
            img = Image.fromarray(frame)
            img = img.resize(
                (settings.thumbnail_size, settings.thumbnail_size), Image.LANCZOS
            )
            img.convert("RGB").save(str(thumb_path), format="JPEG", quality=85)
            logger.info(f"Thumbnail saved: {thumb_path}")
            return thumb_path
    except Exception as exc:
        logger.warning(f"render_utils thumbnail failed: {exc}")

    # Disabled pyrender fallback to prevent severe CPU load and lockups (CLOCK_WATCHDOG_TIMEOUT)
    logger.warning("pyrender fallback disabled to prevent CPU lockups. Ensure render_utils is working if thumbnails are missing.")

    return None

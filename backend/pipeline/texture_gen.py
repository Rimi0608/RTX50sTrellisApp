import logging
import gc
import torch
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance
from backend.config import settings
from backend.pipeline.memory import flush_vram

logger = logging.getLogger(__name__)

def generate_pbr_materials(prompt: str, resolution: int = 1024, seed: int = 42) -> dict:
    """
    Generates a seamless PBR material set (Albedo, Normal, Roughness, Metallic) 
    from a text prompt using a lightweight SD 1.5 pipeline, and procedural generation
    for maps to save VRAM (max 8GB constraint).
    """
    logger.info(f"Generating texture for prompt: '{prompt}' at {resolution}x{resolution}")
    
    # 1. Generate Base Color (Albedo) using Diffusers
    albedo_img = _generate_albedo(prompt, resolution, seed)
    
    # 2. Procedurally generate other PBR maps to save VRAM
    logger.info("Procedurally generating PBR maps from Albedo...")
    normal_img = _generate_normal_map(albedo_img)
    roughness_img = _generate_roughness_map(albedo_img, prompt)
    metallic_img = _generate_metallic_map(albedo_img, prompt)
    
    return {
        "albedo": albedo_img,
        "normal": normal_img,
        "roughness": roughness_img,
        "metallic": metallic_img
    }

def _generate_albedo(prompt: str, resolution: int, seed: int) -> Image.Image:
    try:
        from diffusers import StableDiffusionPipeline
    except ImportError:
        logger.warning("Diffusers not installed. Returning a procedural noise texture instead.")
        return _procedural_noise_fallback(resolution)
        
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for texture generation. CPU fallback disabled.")
    device = "cuda"    
    # Ensure VRAM is empty before loading SD
    flush_vram()
    
    # Using SD 1.5 as it's lightweight and fits well within 8GB VRAM alongside OS overhead
    model_id = "runwayml/stable-diffusion-v1-5"
    
    logger.info(f"Loading {model_id} for texture generation...")
    pipe = StableDiffusionPipeline.from_pretrained(
        model_id, 
        torch_dtype=torch.float16 if device == "cuda" else torch.float32,
        safety_checker=None
    )
    
    if device == "cuda":
        pipe = pipe.to("cuda")
        pipe.enable_attention_slicing() # Saves VRAM
    
    # Modify prompt for texture generation
    full_prompt = f"{prompt}, seamless texture, flat lighting, high resolution, detailed material, top down view"
    neg_prompt = "shadows, highlights, perspective, 3d, out of frame, watermark, text"
    
    generator = torch.Generator(device).manual_seed(seed)
    
    # Resolution for SD1.5 is typically 512, we can upsample later
    gen_res = min(resolution, 512) 
    
    logger.info("Running SD inference...")
    result = pipe(
        prompt=full_prompt,
        negative_prompt=neg_prompt,
        num_inference_steps=25,
        guidance_scale=7.5,
        height=gen_res,
        width=gen_res,
        generator=generator
    ).images[0]
    
    # Unload pipeline and free VRAM immediately!
    del pipe
    flush_vram()
    
    # Resize to target resolution if needed
    if result.width != resolution:
        result = result.resize((resolution, resolution), Image.LANCZOS)
        
    return _make_seamless(result)

def _procedural_noise_fallback(res: int) -> Image.Image:
    # Fallback if diffusers fails or OOM
    noise = np.random.randint(50, 200, (res, res, 3), dtype=np.uint8)
    return Image.fromarray(noise)

def _make_seamless(img: Image.Image) -> Image.Image:
    # Simple cross-fade blending to make the texture tileable
    # For a robust implementation, a proper patch-match or FFT approach is better,
    # but this is a lightweight approximation.
    arr = np.array(img).astype(np.float32)
    h, w, c = arr.shape
    
    blend_size = int(min(h, w) * 0.1)
    
    # Left/Right blending
    left_edge = arr[:, :blend_size]
    right_edge = arr[:, -blend_size:]
    
    # Create mask
    x = np.linspace(0, 1, blend_size)
    mask = np.tile(x, (h, 1))
    mask = np.expand_dims(mask, axis=2)
    
    blended_edge = right_edge * (1 - mask) + left_edge * mask
    arr[:, :blend_size] = blended_edge
    arr[:, -blend_size:] = blended_edge
    
    # Top/Bottom blending
    top_edge = arr[:blend_size, :]
    bottom_edge = arr[-blend_size:, :]
    
    y = np.linspace(0, 1, blend_size).reshape(-1, 1)
    mask_y = np.tile(y, (1, w))
    mask_y = np.expand_dims(mask_y, axis=2)
    
    blended_edge_y = bottom_edge * (1 - mask_y) + top_edge * mask_y
    arr[:blend_size, :] = blended_edge_y
    arr[-blend_size:, :] = blended_edge_y
    
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

def _generate_normal_map(albedo: Image.Image) -> Image.Image:
    """Procedurally generates a normal map from an albedo image using Sobel filters on the GPU."""
    import torch.nn.functional as F
    
    gray = np.array(albedo.convert('L'), dtype=np.float32) / 255.0
    # Move to GPU and format as (1, 1, H, W)
    gray_t = torch.from_numpy(gray).unsqueeze(0).unsqueeze(0).cuda()
    
    # Sobel filters on GPU
    sobel_x = torch.tensor([[-1., 0., 1.], [-2., 0., 2.], [-1., 0., 1.]], device='cuda').view(1, 1, 3, 3)
    sobel_y = torch.tensor([[-1., -2., -1.], [0., 0., 0.], [1., 2., 1.]], device='cuda').view(1, 1, 3, 3)
    
    # Pad to simulate mode='same', boundary='wrap'
    gray_padded = F.pad(gray_t, (1, 1, 1, 1), mode='circular')
    
    dx = F.conv2d(gray_padded, sobel_x).squeeze()
    dy = F.conv2d(gray_padded, sobel_y).squeeze()
    
    strength = 2.0
    dz = torch.ones_like(dx) / strength
    
    # Normalize vectors
    length = torch.sqrt(dx**2 + dy**2 + dz**2)
    nx = dx / length
    ny = dy / length
    nz = dz / length
    
    # Map to RGB [0, 255]
    n_img_t = torch.stack([
        (nx * 0.5 + 0.5) * 255,
        (ny * 0.5 + 0.5) * 255,
        (nz * 0.5 + 0.5) * 255
    ], dim=-1).byte()
    
    # Bring back to CPU just for PIL Image creation
    n_img = n_img_t.cpu().numpy()
    
    return Image.fromarray(n_img)

def _generate_roughness_map(albedo: Image.Image, prompt: str) -> Image.Image:
    """Invert grayscale and adjust contrast based on semantic prompt hints."""
    gray = albedo.convert('L')
    
    # Basic logic: darker areas usually deeper/rougher, lighter areas protrude/smoother
    # But usually roughness is inversely correlated with albedo for non-metals
    from PIL.ImageOps import invert
    rough = invert(gray)
    
    # Adjust based on keywords
    prompt_lower = prompt.lower()
    enhancer = ImageEnhance.Brightness(rough)
    
    if "wet" in prompt_lower or "glossy" in prompt_lower or "shiny" in prompt_lower:
        rough = enhancer.enhance(0.4) # Darker = smoother
    elif "rough" in prompt_lower or "matte" in prompt_lower or "stone" in prompt_lower:
        rough = enhancer.enhance(1.5) # Lighter = rougher
        
    return rough

def _generate_metallic_map(albedo: Image.Image, prompt: str) -> Image.Image:
    """Generate a metallic map based on semantic prompt hints."""
    w, h = albedo.size
    
    prompt_lower = prompt.lower()
    if "metal" in prompt_lower or "iron" in prompt_lower or "steel" in prompt_lower or "gold" in prompt_lower:
        # Metallic object: mostly white map, use albedo for variation
        gray = albedo.convert('L')
        enhancer = ImageEnhance.Contrast(gray)
        metal = enhancer.enhance(1.5)
        # Shift towards white
        metal = ImageEnhance.Brightness(metal).enhance(1.2)
        return metal
    else:
        # Non-metallic object: pitch black
        return Image.new('L', (w, h), 0)

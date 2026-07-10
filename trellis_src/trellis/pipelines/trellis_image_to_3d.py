from typing import *
from contextlib import contextmanager
import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
from torchvision import transforms
from PIL import Image
import rembg
from .base import Pipeline
from . import samplers
from ..modules import sparse as sp


class TrellisImageTo3DPipeline(Pipeline):
    """
    Pipeline for inferring Trellis image-to-3D models.

    Args:
        models (dict[str, nn.Module]): The models to use in the pipeline.
        sparse_structure_sampler: The sampler for the sparse structure.
        slat_sampler: The sampler for the structured latent.
        slat_normalization (dict): The normalization parameters for the structured latent.
        image_cond_model (str): The name of the image conditioning model.
    """
    sparse_structure_sampler: Any
    slat_sampler: Any
    sparse_structure_sampler_params: dict
    slat_sampler_params: dict
    slat_normalization: Optional[dict]
    rembg_session: Any
    image_cond_model_transform: Any

    def __init__(
        self,
        models: Optional[dict[str, nn.Module]] = None,
        sparse_structure_sampler: Any = None,
        slat_sampler: Any = None,
        slat_normalization: Optional[dict] = None,
        image_cond_model: Optional[str] = None,
    ):
        super().__init__(models)
        self.sparse_structure_sampler = sparse_structure_sampler
        self.slat_sampler = slat_sampler
        self.sparse_structure_sampler_params = {}
        self.slat_sampler_params = {}
        self.slat_normalization = slat_normalization
        self.rembg_session = None
        if image_cond_model is not None:
            self._init_image_cond_model(image_cond_model)

    @staticmethod
    def from_pretrained(path: str) -> "TrellisImageTo3DPipeline":
        """
        Load a pretrained model.

        Args:
            path (str): The path to the model. Can be either local path or a Hugging Face repository.
        """
        pipeline = super(TrellisImageTo3DPipeline, TrellisImageTo3DPipeline).from_pretrained(path)
        new_pipeline = TrellisImageTo3DPipeline(models=pipeline.models)
        new_pipeline._pretrained_args = pipeline._pretrained_args
        args = pipeline._pretrained_args

        new_pipeline.sparse_structure_sampler = getattr(samplers, args['sparse_structure_sampler']['name'])(**args['sparse_structure_sampler']['args'])
        new_pipeline.sparse_structure_sampler_params = args['sparse_structure_sampler']['params']

        new_pipeline.slat_sampler = getattr(samplers, args['slat_sampler']['name'])(**args['slat_sampler']['args'])
        new_pipeline.slat_sampler_params = args['slat_sampler']['params']

        new_pipeline.slat_normalization = args.get('slat_normalization')

        new_pipeline._init_image_cond_model(args['image_cond_model'])

        return new_pipeline
    
    def _init_image_cond_model(self, name: str):
        """
        Initialize the image conditioning model.
        """
        print(f"[TRELLIS] Loading image conditioning model (DINOv2: {name})...", flush=True)
        dinov2_model = cast(nn.Module, torch.hub.load('facebookresearch/dinov2', name, pretrained=True))
        dinov2_model.eval()
        self.models['image_cond_model'] = dinov2_model
        transform = transforms.Compose([
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])
        self.image_cond_model_transform = transform

    def preprocess_image(self, input: Image.Image) -> Image.Image:
        """
        Preprocess the input image.
        """
        # if has alpha channel, use it directly; otherwise, remove background
        has_alpha = False
        if input.mode == 'RGBA':
            alpha = np.array(input)[:, :, 3]
            if not np.all(alpha == 255):
                has_alpha = True
        if has_alpha:
            output_img = input
        else:
            rgb_input = input.convert('RGB')
            max_size = max(rgb_input.size)
            scale = min(1, 1024 / max_size)
            if scale < 1:
                rgb_input = rgb_input.resize((int(rgb_input.width * scale), int(rgb_input.height * scale)), Image.Resampling.LANCZOS)
            if getattr(self, 'rembg_session', None) is None:
                self.rembg_session = rembg.new_session('u2net')
            output_img = rembg.remove(rgb_input, session=self.rembg_session)
            assert isinstance(output_img, Image.Image)
        output_np = np.array(output_img)
        alpha = output_np[:, :, 3]
        coords = np.argwhere(alpha > 0.8 * 255)
        if coords.shape[0] > 0:
            min_y, min_x = int(np.min(coords[:, 0])), int(np.min(coords[:, 1]))
            max_y, max_x = int(np.max(coords[:, 0])), int(np.max(coords[:, 1]))
            center_x = (min_x + max_x) / 2.0
            center_y = (min_y + max_y) / 2.0
            size = max(max_x - min_x, max_y - min_y)
            size = int(size * 1.2)
            crop_box = (
                int(center_x - size // 2),
                int(center_y - size // 2),
                int(center_x + size // 2),
                int(center_y + size // 2),
            )
            cropped_img = output_img.crop(crop_box)
        else:
            cropped_img = output_img
        resized_img = cropped_img.resize((518, 518), Image.Resampling.LANCZOS)
        img_arr = np.array(resized_img).astype(np.float32) / 255.0
        fg_arr = img_arr[:, :, :3] * img_arr[:, :, 3:4]
        final_img = Image.fromarray((fg_arr * 255).astype(np.uint8))
        return final_img

    @torch.no_grad()
    def encode_image(self, image: Union[torch.Tensor, list[Image.Image]]) -> torch.Tensor:
        """
        Encode the image.

        Args:
            image (Union[torch.Tensor, list[Image.Image]]): The image to encode

        Returns:
            torch.Tensor: The encoded features.
        """
        if isinstance(image, torch.Tensor):
            assert image.ndim == 4, "Image tensor should be batched (B, C, H, W)"
        elif isinstance(image, list):
            assert all(isinstance(i, Image.Image) for i in image), "Image list should be list of PIL images"
            resized_imgs = [i.resize((518, 518), Image.Resampling.LANCZOS) for i in image]
            np_imgs = [np.array(i.convert('RGB')).astype(np.float32) / 255 for i in resized_imgs]
            tensor_imgs = [torch.from_numpy(i).permute(2, 0, 1).float() for i in np_imgs]
            image_tensor = torch.stack(tensor_imgs).to(self.device)
            image = image_tensor
        else:
            raise ValueError(f"Unsupported type of image: {type(image)}")
        
        target_dtype = next(self.models['image_cond_model'].parameters()).dtype
        image = self.image_cond_model_transform(image).to(device=self.device, dtype=target_dtype)
        features = self.models['image_cond_model'](image, is_training=True)['x_prenorm']
        patchtokens = F.layer_norm(features, features.shape[-1:])
        return patchtokens
        
    def get_cond(self, image: Union[torch.Tensor, list[Image.Image]]) -> dict:
        """
        Get the conditioning information for the model.

        Args:
            image (Union[torch.Tensor, list[Image.Image]]): The image prompts.

        Returns:
            dict: The conditioning information
        """
        cond = self.encode_image(image)
        neg_cond = torch.zeros_like(cond)
        return {
            'cond': cond,
            'neg_cond': neg_cond,
        }

    def sample_sparse_structure(
        self,
        cond: dict,
        num_samples: int = 1,
        sampler_params: dict = {},
    ) -> torch.Tensor:
        """
        Sample sparse structures with the given conditioning.
        
        Args:
            cond (dict): The conditioning information.
            num_samples (int): The number of samples to generate.
            sampler_params (dict): Additional parameters for the sampler.
        """
        # Sample occupancy latent
        flow_model: Any = self.models['sparse_structure_flow_model']
        reso = int(flow_model.resolution)
        in_channels = int(flow_model.in_channels)
        target_dtype = next(flow_model.parameters()).dtype
        noise = torch.randn(num_samples, in_channels, reso, reso, reso).to(device=self.device, dtype=target_dtype)
        sampler_params = {**self.sparse_structure_sampler_params, **sampler_params}
        sampler_out: Any = self.sparse_structure_sampler.sample(
            flow_model,
            noise,
            **cond,
            **sampler_params,
            verbose=True
        )
        if isinstance(sampler_out, dict) and 'samples' in sampler_out:
            z_s: Any = sampler_out['samples']
        elif hasattr(sampler_out, 'samples'):
            z_s: Any = getattr(sampler_out, 'samples')
        else:
            z_s: Any = sampler_out
        if z_s is None:
            raise RuntimeError(
                "sparse_structure_sampler.sample() returned None. Ensure the sampler is correctly initialized and configured."
            )
        
        # Decode occupancy latent
        decoder = self.models['sparse_structure_decoder']
        coords = torch.argwhere(decoder(z_s)>0)[:, [0, 2, 3, 4]].int()

        return coords

    def decode_slat(
        self,
        slat: sp.SparseTensor,
        formats: List[str] = ['mesh', 'gaussian', 'radiance_field'],
    ) -> dict:
        """
        Decode the structured latent.

        Args:
            slat (sp.SparseTensor): The structured latent.
            formats (List[str]): The formats to decode the structured latent to.

        Returns:
            dict: The decoded structured latent.
        """
        ret = {}
        if 'mesh' in formats:
            ret['mesh'] = self.models['slat_decoder_mesh'](slat)
        if 'gaussian' in formats:
            ret['gaussian'] = self.models['slat_decoder_gs'](slat)
        if 'radiance_field' in formats:
            ret['radiance_field'] = self.models['slat_decoder_rf'](slat)
        return ret
    
    def sample_slat(
        self,
        cond: dict,
        coords: torch.Tensor,
        sampler_params: dict = {},
    ) -> sp.SparseTensor:
        """
        Sample structured latent with the given conditioning.
        
        Args:
            cond (dict): The conditioning information.
            coords (torch.Tensor): The coordinates of the sparse structure.
            sampler_params (dict): Additional parameters for the sampler.
        """
        # Sample structured latent
        flow_model: Any = self.models['slat_flow_model']
        in_channels = int(flow_model.in_channels)
        target_dtype = next(flow_model.parameters()).dtype
        noise = sp.SparseTensor(
            feats=torch.randn(coords.shape[0], in_channels).to(device=self.device, dtype=target_dtype),
            coords=coords,
        )
        sampler_params = {**self.slat_sampler_params, **sampler_params}
        sampler_out: Any = self.slat_sampler.sample(
            flow_model,
            noise,
            **cond,
            **sampler_params,
            verbose=True
        )
        if isinstance(sampler_out, dict) and 'samples' in sampler_out:
            slat: Any = sampler_out['samples']
        elif hasattr(sampler_out, 'samples'):
            slat: Any = getattr(sampler_out, 'samples')
        else:
            slat: Any = sampler_out
        if slat is None:
            raise RuntimeError(
                "slat_sampler.sample() returned None. Ensure self.slat_sampler is correctly initialized (e.g., via TrellisImageTo3DPipeline.from_pretrained) and returns an output with 'samples'."
            )

        if self.slat_normalization is not None:
            norm_std = self.slat_normalization['std']
            norm_mean = self.slat_normalization['mean']
            std = torch.tensor(norm_std)[None].to(slat.device)
            mean = torch.tensor(norm_mean)[None].to(slat.device)
            slat = slat * std + mean
        
        return slat

    @torch.no_grad()
    def run(
        self,
        image: Image.Image,
        num_samples: int = 1,
        seed: int = 42,
        sparse_structure_sampler_params: dict = {},
        slat_sampler_params: dict = {},
        formats: List[str] = ['mesh', 'gaussian', 'radiance_field'],
        preprocess_image: bool = True,
    ) -> dict:
        """
        Run the pipeline.

        Args:
            image (Image.Image): The image prompt.
            num_samples (int): The number of samples to generate.
            seed (int): The random seed.
            sparse_structure_sampler_params (dict): Additional parameters for the sparse structure sampler.
            slat_sampler_params (dict): Additional parameters for the structured latent sampler.
            formats (List[str]): The formats to decode the structured latent to.
            preprocess_image (bool): Whether to preprocess the image.
        """
        if preprocess_image:
            image = self.preprocess_image(image)
        cond = self.get_cond([image])
        torch.manual_seed(seed)
        coords = self.sample_sparse_structure(cond, num_samples, sparse_structure_sampler_params)
        slat = self.sample_slat(cond, coords, slat_sampler_params)
        return self.decode_slat(slat, formats)

    @contextmanager
    def inject_sampler_multi_image(
        self,
        sampler_name: str,
        num_images: int,
        num_steps: int,
        mode: Literal['stochastic', 'multidiffusion'] = 'stochastic',
    ):
        """
        Inject a sampler with multiple images as condition.
        
        Args:
            sampler_name (str): The name of the sampler to inject.
            num_images (int): The number of images to condition on.
            num_steps (int): The number of steps to run the sampler for.
        """
        sampler = getattr(self, sampler_name)
        setattr(sampler, f'_old_inference_model', sampler._inference_model)

        if mode == 'stochastic':
            if num_images > num_steps:
                print(f"\033[93mWarning: number of conditioning images is greater than number of steps for {sampler_name}. "
                    "This may lead to performance degradation.\033[0m")

            cond_indices = (np.arange(num_steps) % num_images).tolist()
            def _new_inference_model(self, model, x_t, t, cond, **kwargs):
                cond_idx = cond_indices.pop(0)
                cond_i = cond[cond_idx:cond_idx+1]
                return self._old_inference_model(model, x_t, t, cond=cond_i, **kwargs)
        
        elif mode =='multidiffusion':
            from .samplers import FlowEulerSampler
            def _new_inference_model(self, model, x_t, t, cond, neg_cond, cfg_strength, cfg_interval, **kwargs):
                if cfg_interval[0] <= t <= cfg_interval[1]:
                    preds = []
                    for i in range(len(cond)):
                        preds.append(FlowEulerSampler._inference_model(self, model, x_t, t, cond[i:i+1], **kwargs))
                    pred = sum(preds) / len(preds)
                    neg_pred = FlowEulerSampler._inference_model(self, model, x_t, t, neg_cond, **kwargs)
                    return (1 + cfg_strength) * pred - cfg_strength * neg_pred
                else:
                    preds = []
                    for i in range(len(cond)):
                        preds.append(FlowEulerSampler._inference_model(self, model, x_t, t, cond[i:i+1], **kwargs))
                    pred = sum(preds) / len(preds)
                    return pred
            
        else:
            raise ValueError(f"Unsupported mode: {mode}")
            
        sampler._inference_model = _new_inference_model.__get__(sampler, type(sampler))

        yield

        sampler._inference_model = sampler._old_inference_model
        delattr(sampler, f'_old_inference_model')

    @torch.no_grad()
    def run_multi_image(
        self,
        images: List[Image.Image],
        num_samples: int = 1,
        seed: int = 42,
        sparse_structure_sampler_params: dict = {},
        slat_sampler_params: dict = {},
        formats: List[str] = ['mesh', 'gaussian', 'radiance_field'],
        preprocess_image: bool = True,
        mode: Literal['stochastic', 'multidiffusion'] = 'stochastic',
    ) -> dict:
        """
        Run the pipeline with multiple images as condition

        Args:
            images (List[Image.Image]): The multi-view images of the assets
            num_samples (int): The number of samples to generate.
            sparse_structure_sampler_params (dict): Additional parameters for the sparse structure sampler.
            slat_sampler_params (dict): Additional parameters for the structured latent sampler.
            preprocess_image (bool): Whether to preprocess the image.
        """
        if preprocess_image:
            images = [self.preprocess_image(image) for image in images]
        cond = self.get_cond(images)
        cond['neg_cond'] = cond['neg_cond'][:1]
        torch.manual_seed(seed)
        ss_steps = int({**self.sparse_structure_sampler_params, **sparse_structure_sampler_params}.get('steps', 12))
        with self.inject_sampler_multi_image('sparse_structure_sampler', len(images), ss_steps, mode=mode):
            coords = self.sample_sparse_structure(cond, num_samples, sparse_structure_sampler_params)
        slat_steps = int({**self.slat_sampler_params, **slat_sampler_params}.get('steps', 12))
        with self.inject_sampler_multi_image('slat_sampler', len(images), slat_steps, mode=mode):
            slat = self.sample_slat(cond, coords, slat_sampler_params)
        return self.decode_slat(slat, formats)

"""Orient Anything (v1) azimuth estimator for label.py.

Re-implements the small inference path of Orient Anything
(https://github.com/SpatialVision/Orient-Anything, code and weights CC BY 4.0,
Wang et al. 2024, "Orient Anything: Learning Robust Object Orientation
Estimation from Rendering 3D Models"): a DINOv2-large backbone (Apache-2.0)
whose CLS token goes through a two-layer MLP head with 360 azimuth bins, 180
polar bins, 360 rotation bins and a 2-way "has an orientation" output. The
checkpoint `ronormsigma1/dino_weight.pt` from the Hugging Face repo
`Viglong/Orient-Anything` holds both the fine-tuned backbone and the head.

The upstream demo removes the background with rembg and pads the object to a
square at 85 % fill. label.py passes the SAM 2 mask instead, so no rembg is
needed.

Azimuth convention (checked on the dev sample): 0 deg = the camera sees the
car's front, 180 deg = its rear, 90 / 270 deg = a side.
"""
from __future__ import annotations

import numpy as np
import torch
from PIL import Image
from torch import nn

OA_REPO = "Viglong/Orient-Anything"
OA_FILE = "ronormsigma1/dino_weight.pt"
DINO = "facebook/dinov2-large"


class _Head(nn.Module):
    def __init__(self, in_dim: int = 1024, out_dim: int = 902):
        super().__init__()
        self.net1 = nn.Sequential(nn.Linear(in_dim, out_dim), nn.BatchNorm1d(out_dim), nn.ReLU(inplace=True))
        self.net2 = nn.Sequential(nn.Linear(out_dim, out_dim), nn.BatchNorm1d(out_dim))

    def forward(self, x):
        return self.net2(self.net1(x))


class OrientAnything:
    """Batch azimuth / polar estimation for masked object crops."""

    def __init__(self, device: str = "cuda", dtype=torch.float16):
        from huggingface_hub import hf_hub_download
        from transformers import AutoImageProcessor, Dinov2Config, Dinov2Model

        ckpt = hf_hub_download(OA_REPO, OA_FILE)
        sd = torch.load(ckpt, map_location="cpu", weights_only=True)
        self.backbone = Dinov2Model(Dinov2Config.from_pretrained(DINO))
        self.head = _Head()
        bb = {k[len("dinov2."):]: v for k, v in sd.items() if k.startswith("dinov2.")}
        hd = {k[len("down_sampler."):]: v for k, v in sd.items() if k.startswith("down_sampler.")}
        # The checkpoint uses the transformers 4.x DINOv2 names; 5.x renamed the attention layers.
        target = set(self.backbone.state_dict())
        if not set(bb) <= target:
            renames = [(".attention.attention.query.", ".attention.q_proj."),
                       (".attention.attention.key.", ".attention.k_proj."),
                       (".attention.attention.value.", ".attention.v_proj."),
                       (".attention.output.dense.", ".attention.o_proj.")]
            fixed = {}
            for k, v in bb.items():
                if k not in target:
                    for old, new in renames:
                        k = k.replace(old, new)
                fixed[k] = v
            bb = fixed
        missing, unexpected = self.backbone.load_state_dict(bb, strict=False)
        # mask_token is unused at inference; anything else missing means a broken load
        missing = [k for k in missing if "mask_token" not in k]
        if missing or [k for k in unexpected if "mask_token" not in k]:
            raise RuntimeError(f"Orient Anything backbone load mismatch: missing={missing[:5]} unexpected={unexpected[:5]}")
        self.head.load_state_dict(hd, strict=True)
        self.backbone.to(device, dtype).eval()
        self.head.to(device, dtype).eval()
        self.proc = AutoImageProcessor.from_pretrained(DINO)
        self.device, self.dtype = device, dtype

    @staticmethod
    def prepare(image: Image.Image, mask: np.ndarray | None, box, fill: float = 0.85,
                background=(255, 255, 255)) -> Image.Image:
        """Cut the object out (mask, or the box if no mask), pad it square at `fill`."""
        x1, y1, x2, y2 = [int(round(v)) for v in box]
        crop = np.asarray(image.crop((x1, y1, x2, y2)).convert("RGB")).copy()
        if mask is not None:
            m = mask[y1:y2, x1:x2]
            crop[~m] = background
        h, w = crop.shape[:2]
        size = int(max(h, w) / fill)
        canvas = np.empty((size, size, 3), np.uint8)
        canvas[:] = background
        oy, ox = (size - h) // 2, (size - w) // 2
        canvas[oy:oy + h, ox:ox + w] = crop
        return Image.fromarray(canvas)

    @torch.inference_mode()
    def predict(self, images: list[Image.Image]) -> list[dict]:
        """Per image: azimuth argmax, folded azimuth distribution, polar, has-orientation conf."""
        inputs = self.proc(images=images, return_tensors="pt")
        px = inputs["pixel_values"].to(self.device, self.dtype)
        cls = self.backbone(pixel_values=px).last_hidden_state[:, 0, :]
        out = self.head(cls).float()
        az_p = torch.softmax(out[:, 0:360], dim=-1).cpu().numpy()
        pol = (torch.argmax(out[:, 360:540], dim=-1) - 90).cpu().numpy()
        conf = torch.softmax(out[:, -2:], dim=-1)[:, 0].cpu().numpy()
        res = []
        for i in range(len(images)):
            p = az_p[i]
            res.append({
                "azimuth": float(np.argmax(p)),
                "az_probs": p,
                "polar": float(pol[i]),
                "orient_conf": float(conf[i]),
            })
        return res

    def close(self):
        del self.backbone, self.head
        torch.cuda.empty_cache()

"""Model wrappers for label.py: Grounding DINO detector, SAM 2.1 segmenter, SigLIP 2.

All run locally in fp16 on the GPU (or fp32 on CPU). label.py loads them one at
a time and calls close() before loading the next, to stay well under 4 GB VRAM.
"""
from __future__ import annotations

import numpy as np
import torch
from PIL import Image

DETECTOR = "IDEA-Research/grounding-dino-tiny"  # Apache-2.0
SEGMENTER = "facebook/sam2.1-hiera-small"  # Apache-2.0
SIGLIP = "google/siglip2-so400m-patch16-384"  # Apache-2.0


def _dtype(device: str):
    return torch.float16 if device.startswith("cuda") else torch.float32


def free(device: str) -> None:
    if device.startswith("cuda"):
        torch.cuda.empty_cache()


def box_iou(a, b) -> float:
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def box_contain(small, big) -> float:
    """Fraction of `small` inside `big`."""
    ix1, iy1, ix2, iy2 = max(small[0], big[0]), max(small[1], big[1]), min(small[2], big[2]), min(small[3], big[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area = (small[2] - small[0]) * (small[3] - small[1])
    return inter / area if area > 0 else 0.0


def nms(boxes: np.ndarray, scores: np.ndarray, iou: float = 0.5) -> list[int]:
    order = list(np.argsort(-scores))
    keep = []
    while order:
        i = order.pop(0)
        keep.append(i)
        order = [j for j in order if box_iou(boxes[i], boxes[j]) < iou]
    return keep


class Detector:
    """Grounding DINO open-vocabulary car detector.

    OWLv2 was tried first, but on close, large cars it often returned two half-car
    boxes and no whole-car box; Grounding DINO gives whole-car boxes.
    """

    PROMPT = "a car."

    def __init__(self, device: str = "cuda"):
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

        self.device, self.dtype = device, _dtype(device)
        self.proc = AutoProcessor.from_pretrained(DETECTOR)
        self.model = AutoModelForZeroShotObjectDetection.from_pretrained(DETECTOR, dtype=self.dtype).to(device).eval()
        # cars are large objects: 640 px instead of the default 800 gives the same main boxes
        # (mean IoU 0.99 on the dev sample) at 60 % of the time
        self.proc.image_processor.size = {"shortest_edge": 640, "longest_edge": 1066}

    @torch.inference_mode()
    def detect(self, images: list[Image.Image], threshold: float = 0.2) -> list[dict]:
        inputs = self.proc(images=images, text=[self.PROMPT] * len(images), return_tensors="pt").to(self.device)
        inputs["pixel_values"] = inputs["pixel_values"].to(self.dtype)
        out = self.model(**inputs)
        out.logits = out.logits.float()
        out.pred_boxes = out.pred_boxes.float()
        res = self.proc.post_process_grounded_object_detection(
            out, inputs["input_ids"], threshold=threshold, text_threshold=threshold,
            target_sizes=[(im.height, im.width) for im in images])
        dets = []
        for im, r in zip(images, res):
            W, H = im.size
            b = r["boxes"].cpu().numpy().reshape(-1, 4)
            s = r["scores"].cpu().numpy().reshape(-1)
            b[:, [0, 2]] = b[:, [0, 2]].clip(0, W)
            b[:, [1, 3]] = b[:, [1, 3]].clip(0, H)
            ok = ((b[:, 2] - b[:, 0]) > 4) & ((b[:, 3] - b[:, 1]) > 4)
            b, s = b[ok], s[ok]
            keep = nms(b, s, 0.5)
            dets.append({"boxes": b[keep], "scores": s[keep]})
        return dets

    def close(self):
        del self.model
        free(self.device)


class Segmenter:
    """SAM 2.1 with a box prompt."""

    def __init__(self, device: str = "cuda"):
        from transformers import Sam2Model, Sam2Processor

        self.device, self.dtype = device, _dtype(device)
        self.proc = Sam2Processor.from_pretrained(SEGMENTER)
        self.model = Sam2Model.from_pretrained(SEGMENTER, dtype=self.dtype).to(device).eval()

    @torch.inference_mode()
    def segment(self, images: list[Image.Image], boxes: list[list[float]]) -> list[tuple[np.ndarray, float]]:
        inputs = self.proc(images=images, input_boxes=[[list(map(float, b))] for b in boxes],
                           return_tensors="pt").to(self.device)
        inputs["pixel_values"] = inputs["pixel_values"].to(self.dtype)
        out = self.model(**inputs, multimask_output=False)
        masks = self.proc.post_process_masks(out.pred_masks.float().cpu(), inputs["original_sizes"].cpu())
        ious = out.iou_scores.float().cpu().numpy().reshape(len(images), -1)
        return [(masks[i][0, 0].numpy().astype(bool), float(ious[i, 0])) for i in range(len(images))]

    def close(self):
        del self.model
        free(self.device)


class SigLIP:
    """SigLIP 2 image/text embeddings and zero-shot scoring."""

    def __init__(self, device: str = "cuda", name: str = SIGLIP):
        from transformers import AutoModel, AutoProcessor

        self.device, self.dtype = device, _dtype(device)
        self.name = name
        self.proc = AutoProcessor.from_pretrained(name)
        self.model = AutoModel.from_pretrained(name, dtype=self.dtype).to(device).eval()
        self.scale = float(self.model.logit_scale.exp().item())
        self.bias = float(self.model.logit_bias.item())

    @staticmethod
    def _pooled(x):
        return x if torch.is_tensor(x) else x.pooler_output

    @torch.inference_mode()
    def embed_text(self, texts: list[str]) -> np.ndarray:
        out = []
        for i in range(0, len(texts), 64):
            t = self.proc(text=[s.lower() for s in texts[i:i + 64]], padding="max_length", max_length=64,
                          truncation=True, return_tensors="pt").to(self.device)
            f = self._pooled(self.model.get_text_features(**t)).float()
            out.append(torch.nn.functional.normalize(f, dim=-1).cpu().numpy())
        return np.concatenate(out)

    @torch.inference_mode()
    def embed_images(self, images: list[Image.Image]) -> np.ndarray:
        px = self.proc(images=images, return_tensors="pt")["pixel_values"].to(self.device, self.dtype)
        f = self._pooled(self.model.get_image_features(pixel_values=px)).float()
        return torch.nn.functional.normalize(f, dim=-1).cpu().numpy()

    def logits(self, img_emb: np.ndarray, txt_emb: np.ndarray) -> np.ndarray:
        return img_emb @ txt_emb.T * self.scale + self.bias

    def close(self):
        del self.model
        free(self.device)


class PromptGroup:
    """A category -> prompts mapping with precomputed text embeddings."""

    def __init__(self, siglip: SigLIP, groups: dict[str, list[str]], mode: str = "lme"):
        self.cats = list(groups)
        self.mode = mode
        texts, owner = [], []
        for i, c in enumerate(self.cats):
            for t in groups[c]:
                texts.append(t)
                owner.append(i)
        self.owner = np.array(owner)
        emb = siglip.embed_text(texts)
        if mode == "mean":  # classic prompt ensemble: mean of normalised embeddings
            m = np.stack([emb[self.owner == i].mean(0) for i in range(len(self.cats))])
            self.emb = m / np.linalg.norm(m, axis=1, keepdims=True)
        else:
            self.emb = emb
        self.siglip = siglip

    def logits(self, img_emb: np.ndarray) -> np.ndarray:
        """[N, n_categories] category logits (log-mean-exp over each category's prompts)."""
        lg = self.siglip.logits(img_emb, self.emb)
        if self.mode == "mean":
            return lg
        out = np.empty((lg.shape[0], len(self.cats)))
        for i in range(len(self.cats)):
            x = lg[:, self.owner == i]
            mx = x.max(1, keepdims=True)
            out[:, i] = (mx + np.log(np.exp(x - mx).mean(1, keepdims=True)))[:, 0]
        return out


def softmax(x: np.ndarray, t: float = 1.0) -> np.ndarray:
    z = x / t
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)

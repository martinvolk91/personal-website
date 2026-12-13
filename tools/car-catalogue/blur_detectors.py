"""Licence-plate, face and text detectors for blur.py (stage 2).

Everything runs locally. Model weights are downloaded once from their public
release locations (GitHub releases, Hugging Face); images never leave this
machine.

All detectors return boxes as float32 arrays of shape (N, 5):
[x1, y1, x2, y2, score] in pixel coordinates of the image they were given.

Detectors and licences:
- open-image-models YOLOv9 plate detector (code MIT; weights are GitHub
  release assets of that MIT repository, no separate weights licence)
- OWLv2 base, open-vocabulary detector, google/owlv2-base-patch16-ensemble
  (Apache-2.0), queried for licence plates, faces and people
- YuNet face detector from the OpenCV Zoo (MIT)
- PP-OCRv3 DB text detector from the OpenCV Zoo (Apache-2.0), leak check
- fast-plate-ocr plate OCR (MIT), leak check
"""
from __future__ import annotations

import logging
import math
import os
from importlib import metadata
from pathlib import Path

import cv2
import numpy as np

LOG = logging.getLogger("blur")


def quiet_libraries() -> None:
    """Silence progress bars and chatty warnings of the model libraries."""
    try:
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    except AttributeError:
        pass
    try:
        from huggingface_hub.utils import disable_progress_bars
        from huggingface_hub.utils import logging as hf_logging

        disable_progress_bars()
        hf_logging.set_verbosity_error()
    except ImportError:
        pass
    try:
        from transformers.utils import logging as tf_logging

        tf_logging.set_verbosity_error()
        tf_logging.disable_progress_bar()
    except ImportError:
        pass

# Pinned Hugging Face revisions, so a rerun uses exactly the same weights.
YUNET_REPO = ("opencv/face_detection_yunet", "3cc26e7f1014a5ee5d74a42acee58bafc9d0a310",
              "face_detection_yunet_2023mar.onnx")
PPOCR_REPO = ("opencv/text_detection_ppocr", "c299e81aedeaf5d4f741fccccea491fb32db005f",
              "text_detection_en_ppocrv3_2023may.onnx")
OWL_REPO = ("google/owlv2-base-patch16-ensemble", "cfd3195ba4ea9592eec887ded089f4c08eff231d")

EMPTY = np.zeros((0, 5), np.float32)


def _version(pkg: str) -> str:
    try:
        return metadata.version(pkg)
    except metadata.PackageNotFoundError:
        return "?"


def _hf_file(repo: str, revision: str, filename: str) -> str:
    from huggingface_hub import hf_hub_download

    return hf_hub_download(repo, filename, revision=revision)


# --------------------------------------------------------------------------- box helpers


def as_boxes(rows) -> np.ndarray:
    a = np.asarray(rows, np.float32)
    return a.reshape(-1, 5) if a.size else EMPTY.copy()


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if not len(a) or not len(b):
        return np.zeros((len(a), len(b)), np.float32)
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / np.maximum(area_a[:, None] + area_b[None, :] - inter, 1e-6)


def coverage(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Fraction of each box in a that is covered by the union of boxes b (approx: max single box)."""
    if not len(a) or not len(b):
        return np.zeros(len(a), np.float32)
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = np.maximum((a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]), 1e-6)
    return (inter / area_a[:, None]).max(axis=1)


def nms(boxes: np.ndarray, iou: float = 0.5) -> np.ndarray:
    if len(boxes) < 2:
        return boxes
    order = np.argsort(-boxes[:, 4])
    boxes = boxes[order]
    keep = []
    suppressed = np.zeros(len(boxes), bool)
    ious = iou_matrix(boxes, boxes)
    for i in range(len(boxes)):
        if suppressed[i]:
            continue
        keep.append(i)
        suppressed |= ious[i] > iou
    return boxes[keep]


def merge_overlapping(boxes: np.ndarray, iou: float = 0.3, contain: float = 0.7) -> np.ndarray:
    """Merge boxes that overlap (IoU > iou, or one mostly inside the other) into their union.

    Used for the final blur boxes: a union never blurs less than its parts.
    """
    boxes = boxes.copy()
    changed = True
    while changed and len(boxes) > 1:
        changed = False
        ious = iou_matrix(boxes, boxes)
        n = len(boxes)
        for i in range(n):
            for j in range(i + 1, n):
                ai = (boxes[i, 2] - boxes[i, 0]) * (boxes[i, 3] - boxes[i, 1])
                aj = (boxes[j, 2] - boxes[j, 0]) * (boxes[j, 3] - boxes[j, 1])
                inter = ious[i, j] * (ai + aj) / (1 + ious[i, j]) if ious[i, j] > 0 else 0.0
                if ious[i, j] > iou or inter > contain * min(ai, aj):
                    u = np.array([min(boxes[i, 0], boxes[j, 0]), min(boxes[i, 1], boxes[j, 1]),
                                  max(boxes[i, 2], boxes[j, 2]), max(boxes[i, 3], boxes[j, 3]),
                                  max(boxes[i, 4], boxes[j, 4])], np.float32)
                    boxes = np.vstack([np.delete(boxes, [i, j], axis=0), u[None]])
                    changed = True
                    break
            if changed:
                break
    return boxes


def tile_windows(w: int, h: int, tile: int, overlap: float = 0.25) -> list[tuple[int, int, int, int]]:
    """Overlapping square-ish windows of about `tile` px that cover the image.

    Returns [] if the image is not much larger than one tile.
    """
    if max(w, h) <= tile * 1.15:
        return []
    step = tile * (1 - overlap)
    nx = max(1, math.ceil((w - tile * overlap) / step)) if w > tile else 1
    ny = max(1, math.ceil((h - tile * overlap) / step)) if h > tile else 1
    tw, th = min(tile, w), min(tile, h)
    xs = np.linspace(0, w - tw, nx).round().astype(int) if nx > 1 else [max(0, (w - tw) // 2)]
    ys = np.linspace(0, h - th, ny).round().astype(int) if ny > 1 else [max(0, (h - th) // 2)]
    return [(int(x), int(y), int(x) + tw, int(y) + th) for y in ys for x in xs]


def clip_boxes(boxes: np.ndarray, w: int, h: int) -> np.ndarray:
    b = boxes.copy()
    b[:, [0, 2]] = b[:, [0, 2]].clip(0, w)
    b[:, [1, 3]] = b[:, [1, 3]].clip(0, h)
    keep = (b[:, 2] - b[:, 0] >= 1) & (b[:, 3] - b[:, 1] >= 1)
    return b[keep]


# --------------------------------------------------------------------------- onnxruntime


def ort_session(path: str):
    """CPU-or-CUDA onnxruntime session. Falls back to CPU silently if the CUDA
    provider cannot load (onnxruntime-gpu 1.32 needs CUDA 13 libraries, while the
    venv's torch ships CUDA 12.8)."""
    import onnxruntime as ort

    ort.set_default_logger_severity(4)
    opts = ort.SessionOptions()
    opts.log_severity_level = 4
    providers = ["CPUExecutionProvider"]
    if os.environ.get("BLUR_ORT_CUDA", "1") != "0" and "CUDAExecutionProvider" in ort.get_available_providers():
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    sess = ort.InferenceSession(path, sess_options=opts, providers=providers)
    return sess


# --------------------------------------------------------------------------- plates: YOLOv9


class YoloPlateDetector:
    """open-image-models YOLOv9 plate detector, run on the whole image and on
    overlapping tiles so that small plates on background cars are seen at a
    higher resolution."""

    def __init__(self, model: str = "yolo-v9-s-608-license-plate-end2end", conf: float = 0.10,
                 tile: int = 960):
        from open_image_models.detection.core.hub import download_model

        path = download_model(model)
        self.sess = ort_session(str(path))
        inp = self.sess.get_inputs()[0]
        self.input_name = inp.name
        self.size = int(inp.shape[2])
        self.conf = conf
        self.tile = tile
        self.name = f"open-image-models {_version('open-image-models')} {model} " \
                    f"[{self.sess.get_providers()[0].replace('ExecutionProvider', '')}]"

    def _run(self, img: np.ndarray) -> np.ndarray:
        h, w = img.shape[:2]
        s = self.size
        r = min(s / h, s / w)
        nw, nh = int(round(w * r)), int(round(h * r))
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if r < 1 else cv2.INTER_LINEAR)
        dw, dh = (s - nw) / 2, (s - nh) / 2
        top, left = int(round(dh - 0.1)), int(round(dw - 0.1))
        canvas = np.full((s, s, 3), 114, np.uint8)
        canvas[top:top + nh, left:left + nw] = resized
        x = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        out = self.sess.run(None, {self.input_name: np.ascontiguousarray(x)})[0]
        if not len(out):
            return EMPTY.copy()
        b = out[:, 1:5].copy()
        b[:, [0, 2]] = (b[:, [0, 2]] - left) / r
        b[:, [1, 3]] = (b[:, [1, 3]] - top) / r
        boxes = np.hstack([b, out[:, 6:7]]).astype(np.float32)
        return boxes[boxes[:, 4] >= self.conf]

    def detect(self, img: np.ndarray, tiles: bool = True) -> np.ndarray:
        h, w = img.shape[:2]
        found = [self._run(img)]
        if tiles:
            for x0, y0, x1, y1 in tile_windows(w, h, self.tile):
                b = self._run(img[y0:y1, x0:x1])
                b[:, [0, 2]] += x0
                b[:, [1, 3]] += y0
                found.append(b)
        boxes = clip_boxes(np.vstack(found), w, h)
        return nms(boxes, 0.5)

    def detect_in_regions(self, img: np.ndarray, regions: np.ndarray, min_side: int = 480,
                          max_upscale: float = 3.0, max_frac: float = 0.25) -> np.ndarray:
        """Run on crops (e.g. car boxes), upscaled (at most max_upscale) so the
        crop's long side is at least min_side. Boxes covering more than max_frac
        of their crop are dropped: a plate is small relative to a car, and on
        blurry upscaled crops the model sometimes boxes the whole crop."""
        h, w = img.shape[:2]
        found = []
        for x1, y1, x2, y2 in regions[:, :4].astype(int):
            crop = img[y1:y2, x1:x2]
            ch, cw = crop.shape[:2]
            if ch < 8 or cw < 8:
                continue
            f = min(max_upscale, max(1.0, min_side / max(ch, cw)))
            if f > 1:
                crop = cv2.resize(crop, (int(cw * f), int(ch * f)), interpolation=cv2.INTER_CUBIC)
            b = self._run(crop)
            b[:, :4] /= f
            b = b[(b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) <= max_frac * cw * ch]
            b[:, [0, 2]] += x1
            b[:, [1, 3]] += y1
            found.append(b)
        if not found:
            return EMPTY.copy()
        return nms(clip_boxes(np.vstack(found), w, h), 0.5)


# --------------------------------------------------------------------------- OWLv2


class OwlDetector:
    """OWLv2 open-vocabulary detector on the GPU (fp16), with fp32 CPU fallback.

    One forward pass answers several text queries; each label may have several
    prompt wordings, and a box's score for a label is the max over its prompts.
    The image is run whole and as overlapping tiles (batched together).
    """

    def __init__(self, queries: dict[str, list[str]], device: str | None = None, tile: int = 1000):
        import torch
        from transformers import Owlv2ForObjectDetection, Owlv2Processor

        self.torch = torch
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        self.dtype = torch.float16 if device == "cuda" else torch.float32
        repo, rev = OWL_REPO
        self.processor = Owlv2Processor.from_pretrained(repo, revision=rev)
        self.model = Owlv2ForObjectDetection.from_pretrained(repo, revision=rev, dtype=self.dtype)
        self.model.to(device).eval()
        self.labels = list(queries)
        prompts, owner = [], []
        for label, texts in queries.items():
            for t in texts:
                prompts.append(t)
                owner.append(self.labels.index(label))
        self.owner = np.array(owner)
        tok = self.processor.tokenizer(prompts, padding="max_length", max_length=16, return_tensors="pt")
        self.input_ids = tok["input_ids"].to(device)
        self.attention_mask = tok["attention_mask"].to(device)
        self.n_prompts = len(prompts)
        self.size = 960
        self.tile = tile
        self.mean = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
        self.std = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
        self.name = f"OWLv2 {repo}@{rev[:7]} (transformers {_version('transformers')}, {device}, " \
                    f"{'fp16' if self.dtype == torch.float16 else 'fp32'})"

    def _prep(self, img: np.ndarray) -> tuple[np.ndarray, float]:
        # same as Owlv2ImageProcessor: pad bottom/right to a square with grey
        # 0.5, resize to 960x960; done as resize-then-pad on uint8 for speed
        h, w = img.shape[:2]
        side = max(h, w)
        s = self.size / side
        nw, nh = max(1, round(w * s)), max(1, round(h * s))
        small = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        x = np.full((self.size, self.size, 3), 0.5, np.float32)
        x[:nh, :nw] = small[:, :, ::-1].astype(np.float32) / 255.0
        x = (x - self.mean) / self.std
        return x.transpose(2, 0, 1), side

    def detect(self, img: np.ndarray, tiles: bool = True, min_score: float = 0.02) -> dict[str, np.ndarray]:
        torch = self.torch
        h, w = img.shape[:2]
        windows = [(0, 0, w, h)] + (tile_windows(w, h, self.tile, 0.25) if tiles else [])
        xs, sides = [], []
        for x0, y0, x1, y1 in windows:
            x, side = self._prep(img[y0:y1, x0:x1])
            xs.append(x)
            sides.append(side)
        results = {label: [] for label in self.labels}
        bs = 4
        for i in range(0, len(xs), bs):
            batch = torch.from_numpy(np.stack(xs[i:i + bs])).to(self.device, self.dtype)
            n = batch.shape[0]
            with torch.inference_mode():
                out = self.model(input_ids=self.input_ids.repeat(n, 1),
                                 attention_mask=self.attention_mask.repeat(n, 1),
                                 pixel_values=batch)
            logits = torch.sigmoid(out.logits.float()).cpu().numpy()  # (n, P, prompts)
            pred = out.pred_boxes.float().cpu().numpy()  # (n, P, 4) cx cy w h, relative to padded square
            for k in range(n):
                x0, y0, x1, y1 = windows[i + k]
                side = sides[i + k]
                cx, cy, bw, bh = pred[k].T
                boxes = np.stack([(cx - bw / 2) * side + x0, (cy - bh / 2) * side + y0,
                                  (cx + bw / 2) * side + x0, (cy + bh / 2) * side + y0], 1)
                for li, label in enumerate(self.labels):
                    s = logits[k][:, self.owner == li].max(axis=1)
                    m = s >= min_score
                    if m.any():
                        results[label].append(np.hstack([boxes[m], s[m, None]]).astype(np.float32))
        out_d = {}
        for label, parts in results.items():
            b = clip_boxes(np.vstack(parts), w, h) if parts else EMPTY.copy()
            out_d[label] = nms(b, 0.5)
        return out_d

    def close(self):
        del self.model
        if self.device == "cuda":
            self.torch.cuda.empty_cache()


# --------------------------------------------------------------------------- faces: YuNet


class YuNetFaceDetector:
    """OpenCV Zoo YuNet. It finds faces of about 10-300 px, so it is run at
    several scales: downscaled for close-up faces, full size, and on 2x upscaled
    tiles for small faces (drivers behind windscreens, passers-by)."""

    def __init__(self, conf: float = 0.5, upscale_tiles: bool = True):
        repo, rev, fn = YUNET_REPO
        self.path = _hf_file(repo, rev, fn)
        self.conf = conf
        self.upscale_tiles = upscale_tiles
        self.det = cv2.FaceDetectorYN.create(self.path, "", (320, 320), conf, 0.3, 5000)
        self.name = f"YuNet {fn} (OpenCV {cv2.__version__})"

    def _run(self, img: np.ndarray, scale: float) -> np.ndarray:
        h, w = img.shape[:2]
        nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        im = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC) \
            if scale != 1 else img
        self.det.setInputSize((nw, nh))
        _, faces = self.det.detect(im)
        if faces is None or not len(faces):
            return EMPTY.copy()
        b = np.stack([faces[:, 0], faces[:, 1], faces[:, 0] + faces[:, 2], faces[:, 1] + faces[:, 3],
                      faces[:, 14]], 1) / np.array([scale, scale, scale, scale, 1], np.float32)
        return b.astype(np.float32)

    def detect(self, img: np.ndarray) -> np.ndarray:
        h, w = img.shape[:2]
        # mirror the borders: a face cut by the frame edge becomes a whole
        # (mirrored) face that YuNet can find
        m = int(min(100, max(16, 0.04 * max(h, w))))
        padded = cv2.copyMakeBorder(img, m, m, m, m, cv2.BORDER_REFLECT)
        ph, pw = padded.shape[:2]
        long = max(ph, pw)
        found = []
        for target in (320, 640):
            if long > target * 1.2:
                found.append(self._run(padded, target / long))
        found.append(self._run(padded, 1.0 if long <= 2400 else 2400 / long))
        if self.upscale_tiles:
            for x0, y0, x1, y1 in tile_windows(pw, ph, 640, 0.2) or [(0, 0, pw, ph)]:
                b = self._run(padded[y0:y1, x0:x1], 2.0)
                b[:, [0, 2]] += x0
                b[:, [1, 3]] += y0
                found.append(b)
        boxes = np.vstack(found)
        boxes[:, :4] -= m
        boxes = clip_boxes(boxes, w, h)
        boxes = boxes[(boxes[:, 2] - boxes[:, 0] >= 3) & (boxes[:, 3] - boxes[:, 1] >= 3)]
        return nms(boxes, 0.4)

    def detect_in_regions(self, img: np.ndarray, regions: np.ndarray, min_side: int = 160) -> np.ndarray:
        h, w = img.shape[:2]
        found = []
        for x1, y1, x2, y2 in regions[:, :4].astype(int):
            crop = img[y1:y2, x1:x2]
            ch, cw = crop.shape[:2]
            if ch < 6 or cw < 6:
                continue
            f = max(1.0, min_side / max(ch, cw))
            b = self._run(crop, f)
            b[:, [0, 2]] += x1
            b[:, [1, 3]] += y1
            found.append(b)
        if not found:
            return EMPTY.copy()
        return nms(clip_boxes(np.vstack(found), w, h), 0.4)


# --------------------------------------------------------------------------- text: PP-OCRv3 DB


class TextDetector:
    """PP-OCRv3 DB text detector (OpenCV Zoo ONNX), run with onnxruntime.
    Returns axis-aligned boxes of text regions with their mean probability."""

    def __init__(self, bin_thresh: float = 0.3, box_thresh: float = 0.5, unclip: float = 1.6, side: int = 1280):
        repo, rev, fn = PPOCR_REPO
        self.sess = ort_session(_hf_file(repo, rev, fn))
        self.input_name = self.sess.get_inputs()[0].name
        self.bin_thresh, self.box_thresh, self.unclip, self.side = bin_thresh, box_thresh, unclip, side
        self.name = f"PP-OCRv3 DB {fn} (onnxruntime {_version('onnxruntime-gpu')})"

    def detect(self, img: np.ndarray) -> np.ndarray:
        h, w = img.shape[:2]
        r = min(1.0, self.side / max(h, w)) if max(h, w) > self.side else self.side / max(h, w)
        nw, nh = max(32, int(round(w * r / 32)) * 32), max(32, int(round(h * r / 32)) * 32)
        x = cv2.resize(img, (nw, nh)).astype(np.float32)
        # PP-OCR normalisation (BGR input, ImageNet mean/std on 0..1)
        x = (x / 255.0 - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
        x = x.transpose(2, 0, 1)[None]
        prob = np.squeeze(self.sess.run(None, {self.input_name: np.ascontiguousarray(x, np.float32)})[0])
        prob = prob.reshape(nh, nw)
        mask = (prob > self.bin_thresh).astype(np.uint8)
        n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
        rows = []
        sx, sy = w / nw, h / nh
        for i in range(1, n):
            x0, y0, bw, bh, area = stats[i]
            if area < 6:
                continue
            score = float(prob[lab == i].mean())
            if score < self.box_thresh:
                continue
            # unclip (DB shrinks text regions during training)
            d = area * self.unclip / max(2 * (bw + bh), 1)
            rows.append([(x0 - d) * sx, (y0 - d) * sy, (x0 + bw + d) * sx, (y0 + bh + d) * sy, score])
        return clip_boxes(as_boxes(rows), w, h)


# --------------------------------------------------------------------------- plate OCR


class PlateOCR:
    """fast-plate-ocr recogniser, used on the blurred image to test whether a
    region still reads as a licence plate."""

    def __init__(self, model: str = "cct-s-v2-global-model"):
        from fast_plate_ocr import LicensePlateRecognizer

        import onnxruntime as ort

        ort.set_default_logger_severity(4)
        self.rec = LicensePlateRecognizer(model, device="cpu")
        self.rgb = getattr(self.rec.config, "image_color_mode", "grayscale") == "rgb"
        self.name = f"fast-plate-ocr {_version('fast-plate-ocr')} {model}"

    def read(self, crops: list[np.ndarray]) -> list[tuple[str, float, float]]:
        """Returns (text, mean char prob, min char prob) per crop."""
        if not crops:
            return []
        if self.rgb:
            src = [cv2.cvtColor(c, cv2.COLOR_BGR2RGB) for c in crops]
        else:
            src = [cv2.cvtColor(c, cv2.COLOR_BGR2GRAY) for c in crops]
        preds = self.rec.run(src, return_confidence=True)
        out = []
        for p in preds:
            text = p.plate or ""
            probs = np.asarray(p.char_probs if p.char_probs is not None else [], np.float32)
            probs = probs[: len(text)] if len(text) else probs[:0]
            out.append((text, float(probs.mean()) if len(probs) else 0.0, float(probs.min()) if len(probs) else 0.0))
        return out

"""Leak check for blur.py: look for plate-like text left in a blurred image.

Three tests, all on the blurred output:
1. Text detection (PP-OCRv3 DB) over the whole image; every text region that is
   not inside a blur box is read with plate OCR (fast-plate-ocr). Text that
   reads like a plate (letters and digits, confident) flags the image.
2. Weak plate candidates that were not blurred (below the blur threshold or
   rejected by the shape filter) are read with plate OCR; a plate-like reading
   flags the image.
3. Every blurred plate box is read with plate OCR; a confident plate-like
   reading means the blur is too weak there.
Text detected inside a blur box also flags the image.
"""
from __future__ import annotations

import re

import cv2
import numpy as np

from blur_detectors import PlateOCR, TextDetector, coverage

PLATE_CHARS = re.compile(r"[A-Z0-9ÄÖÜ]")


def plate_like(text: str, mean_p: float, min_p: float, mean_min: float = 0.7, min_min: float = 0.35,
               digits_only: bool = False) -> bool:
    """Letters and digits like a registration: 4-10 characters, at least one
    letter, and two digits (or one digit in a string of 6+ characters, e.g.
    personalised plates). With digits_only, 4+ digits alone also count (e.g.
    Luxembourg plates); only used on blurred plate boxes, because model badges
    such as "320d" read as digits."""
    t = "".join(PLATE_CHARS.findall(text.upper()))
    if len(t) < 4 or len(t) > 10:
        return False
    digits = len(re.findall(r"\d", t))
    letters = bool(re.search(r"[A-ZÄÖÜ]", t))
    if not letters and not (digits_only and digits == len(t)):
        return False
    if letters and (digits == 0 or (digits < 2 and len(t) < 6)):
        return False
    return mean_p >= mean_min and min_p >= min_min


def _crop(img: np.ndarray, box, margin: float = 0.08) -> np.ndarray | None:
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box[:4]
    mx, my = (x2 - x1) * margin, (y2 - y1) * margin
    x1, y1 = int(max(0, x1 - mx)), int(max(0, y1 - my))
    x2, y2 = int(min(w, x2 + mx)), int(min(h, y2 + my))
    if x2 - x1 < 6 or y2 - y1 < 4:
        return None
    return img[y1:y2, x1:x2]


def _fmt(box) -> str:
    return "[" + ",".join(str(int(round(v))) for v in box[:4]) + "]"


class LeakChecker:
    def __init__(self, text_min_height: int = 7):
        self.text = TextDetector()
        self.ocr = PlateOCR()
        self.text_min_height = text_min_height
        self.names = [self.text.name, self.ocr.name]

    def check(self, blurred: np.ndarray, plates: np.ndarray, faces: np.ndarray,
              weak_plates: np.ndarray, cars: np.ndarray | None = None) -> tuple[str, list[str]]:
        """cars: vehicle boxes. Text on a vehicle is tested with the normal
        plate-likeness thresholds, text elsewhere (shop signs, posters) only
        flags when the OCR is very confident."""
        notes: list[str] = []
        flagged = False
        blur_boxes = np.vstack([plates[:, :4], faces[:, :4]]) if len(plates) or len(faces) else np.zeros((0, 4))

        # 1. text anywhere in the image
        texts = self.text.detect(blurred)
        if len(texts):
            cov = coverage(texts, blur_boxes) if len(blur_boxes) else np.zeros(len(texts))
            inside = texts[cov > 0.6]
            for t in inside:
                if t[3] - t[1] >= self.text_min_height:
                    notes.append(f"text detected inside a blur box {_fmt(t)}")
                    flagged = True
            outside = texts[cov <= 0.6]
            cand = [t for t in outside
                    if t[3] - t[1] >= self.text_min_height and 1.2 <= (t[2] - t[0]) / max(t[3] - t[1], 1) <= 12]
            crops, keep = [], []
            for t in cand:
                c = _crop(blurred, t)
                if c is not None:
                    crops.append(c)
                    keep.append(t)
            if cars is None:
                on_car = np.ones(len(keep), bool)
            elif keep and len(cars):
                on_car = coverage(np.array(keep), cars) > 0.5
            else:
                on_car = np.zeros(len(keep), bool)
            for t, car, (txt, mp, mn) in zip(keep, on_car, self.ocr.read(crops)):
                if plate_like(txt, mp, mn) if car else plate_like(txt, mp, mn, 0.9, 0.6):
                    notes.append(f"plate-like text '{txt}' ({mp:.2f}) at {_fmt(t)}"
                                 + ("" if car else " (not on a detected vehicle)"))
                    flagged = True

        # 2. weak plate candidates that were not blurred
        if len(weak_plates):
            crops, keep = [], []
            for b in weak_plates:
                c = _crop(blurred, b, 0.15)
                if c is not None:
                    crops.append(c)
                    keep.append(b)
            for b, (txt, mp, mn) in zip(keep, self.ocr.read(crops)):
                if plate_like(txt, mp, mn, 0.6, 0.3):
                    notes.append(f"unblurred weak plate candidate reads '{txt}' ({mp:.2f}) at {_fmt(b)}")
                    flagged = True

        # 3. blurred plate boxes must not be readable
        if len(plates):
            crops, keep = [], []
            for b in plates:
                c = _crop(blurred, b, 0.0)
                if c is not None:
                    crops.append(c)
                    keep.append(b)
            for b, (txt, mp, mn) in zip(keep, self.ocr.read(crops)):
                if plate_like(txt, mp, mn, 0.85, 0.6, digits_only=True):
                    notes.append(f"blurred plate box still reads '{txt}' ({mp:.2f}) at {_fmt(b)}")
                    flagged = True

        return ("needs_review" if flagged else "ok"), notes

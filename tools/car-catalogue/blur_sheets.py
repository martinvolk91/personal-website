"""Contact sheets of blurred images for human review (blur.py --sheets-only).

data/review/blur/<class_id>-NN.jpg: grids of 12 blurred images (3 x 4), each
labelled with its id and with the blur boxes outlined (plates orange, faces
magenta). Images flagged needs_review get a red label.
"""
from __future__ import annotations

import re
from pathlib import Path

import cv2
import numpy as np

from common import REVIEW, data_path

SHEET_DIR = REVIEW / "blur"
COLS, ROWS = 3, 4
CELL_W, CELL_H = 800, 560
LABEL_H = 30
PLATE_COLOUR = (0, 165, 255)  # BGR orange
FACE_COLOUR = (255, 0, 255)  # magenta


def _cell(rec: dict) -> np.ndarray:
    cell = np.full((CELL_H + LABEL_H, CELL_W, 3), 40, np.uint8)
    blur = rec["blur"]
    img = cv2.imread(str(data_path(blur["path"])), cv2.IMREAD_COLOR)
    if img is not None:
        h, w = img.shape[:2]
        s = min(CELL_W / w, CELL_H / h)
        nw, nh = int(w * s), int(h * s)
        small = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
        ox, oy = (CELL_W - nw) // 2, LABEL_H + (CELL_H - nh) // 2
        cell[oy:oy + nh, ox:ox + nw] = small
        for key, colour in (("plates", PLATE_COLOUR), ("faces", FACE_COLOUR)):
            for b in blur.get(key, []):
                x1, y1, x2, y2 = (int(round(v * s)) for v in b[:4])
                cv2.rectangle(cell, (ox + x1, oy + y1), (ox + x2, oy + y2), colour, 1, cv2.LINE_AA)
    review = blur.get("check") == "needs_review"
    cv2.rectangle(cell, (0, 0), (CELL_W, LABEL_H), (0, 0, 170) if review else (0, 0, 0), -1)
    label = rec["id"] + (f"  P{len(blur.get('plates', []))} F{len(blur.get('faces', []))}")
    if review:
        label += "  NEEDS REVIEW"
    cv2.putText(cell, label, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return cell


def write_sheets(manifest: dict[str, dict], classes: set[str] | None = None) -> list[Path]:
    """Writes the sheets for the given classes (all if None); returns the paths written."""
    SHEET_DIR.mkdir(parents=True, exist_ok=True)
    by_class: dict[str, list[dict]] = {}
    for rec in manifest.values():
        if rec.get("blur") and (classes is None or rec.get("class_id") in classes):
            by_class.setdefault(rec["class_id"], []).append(rec)
    written = []
    per = COLS * ROWS
    for cid, recs in sorted(by_class.items()):
        for old in SHEET_DIR.glob(f"{cid}-*.jpg"):
            if re.fullmatch(re.escape(cid) + r"-\d{2,}\.jpg", old.name):
                old.unlink()
        # flagged images first, so a reviewer sees them on the first sheets
        recs.sort(key=lambda r: (r["blur"].get("check") != "needs_review", r["id"]))
        for n, start in enumerate(range(0, len(recs), per), 1):
            chunk = recs[start:start + per]
            sheet = np.full((ROWS * (CELL_H + LABEL_H + 6), COLS * (CELL_W + 6), 3), 20, np.uint8)
            for i, rec in enumerate(chunk):
                r, c = divmod(i, COLS)
                y, x = r * (CELL_H + LABEL_H + 6), c * (CELL_W + 6)
                sheet[y:y + CELL_H + LABEL_H, x:x + CELL_W] = _cell(rec)
            used_rows = (len(chunk) + COLS - 1) // COLS
            sheet = sheet[: used_rows * (CELL_H + LABEL_H + 6)]
            path = SHEET_DIR / f"{cid}-{n:02d}.jpg"
            cv2.imwrite(str(path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])
            written.append(path)
    return written

#!/usr/bin/env python3
"""Stage 2: blur licence plates and faces.

For each manifest record with `raw` and no `blur` (every record with --force),
detect licence plates and faces in the raw image, write an irreversibly
blurred copy to data/blurred/<class_id>/<id>.jpg (JPEG q92, original size,
upright, no EXIF, the raw file's RGB ICC profile copied over),
run a leak check on the result and record everything under `blur`.

Plates: union of two independent detectors at low thresholds,
  - open-image-models YOLOv9 plate detector, run on the whole image, on
    overlapping tiles and on upscaled crops of the small cars OWLv2 finds;
  - OWLv2 (open-vocabulary) queried for licence plates.
  Confident boxes of either detector are blurred directly; weak ones are
  blurred when the other detector agrees or a YOLO pass on a zoomed crop
  confirms them, and otherwise go to the leak check's OCR.
Faces: union of
  - YuNet at several scales (borders mirrored, 2x upscaled tiles, upscaled
    head regions of the people OWLv2 finds);
  - OWLv2 queried for faces;
  - the head region of every clear person without a detected face.
  Weak candidates need a supporting person/face box; faces inside wheels or
  headlights are vetoed.
Plate boxes are enlarged by 20 %, face boxes by 30 % (and 10 % more below the
chin), then pixelated to about 5 blocks along the long side, Gaussian-blurred
and noised: local colours stay, no character or facial detail does.

Usage:
  python blur.py [--classes id1,id2] [--force] [--sheets-only] [--limit N]

Nothing leaves this machine: all models run locally.
"""
from __future__ import annotations

import argparse
import sys
import time

import cv2
import numpy as np
from PIL import Image

from common import BLURRED, class_ids, data_path, load_manifest, rel, save_manifest

# --------------------------------------------------------------------------- tuning
# Tuned on a 17-image sample and checked on 13 held-out images (see the stage report).
# Plates:
YOLO_MODEL = "yolo-v9-s-608-license-plate-end2end"
YOLO_CONF = 0.10  # YOLO boxes at or above this are blurred if OWLv2 agrees or a zoomed pass confirms...
YOLO_DIRECT = 0.35  # ...and at or above this without further support
YOLO_SURE = 0.50  # above this the plate shape filter is skipped (plates cut by the frame edge)
YOLO_WEAK = 0.03  # weaker YOLO boxes are only OCR-checked in the leak check
YOLO_TILE = 960  # tile size in raw pixels for the tiled YOLO pass
YOLO_ZOOM_CONF = 0.35  # YOLO on a zoomed crop around a mid-score candidate confirms it
OWL_PLATE_CONF = 0.40  # OWLv2 plate boxes at or above this are blurred without YOLO support
OWL_PLATE_VERIFY = 0.12  # OWLv2 plate boxes between this and OWL_PLATE_CONF get a zoomed YOLO pass
CAR_CONF = 0.15  # OWLv2 "car" boxes whose crops get an upscaled YOLO pass...
CAR_CROP_MAX_W = 0.35  # ...if narrower than this fraction of a YOLO tile
CAR_CROPS_MAX = 10
ZOOM_CROPS_MAX = 10
PLATE_ASPECT = (0.8, 8.0)  # width / height of an acceptable plate box
PLATE_MAX_AREA = 0.04  # fraction of the image; YOLO plate boxes above it are rejected
OWL_PLATE_ASPECT = (1.0, 7.0)
OWL_PLATE_MAX_AREA = 0.03
# Faces
YUNET_MIN = 0.45  # YuNet candidates below this are ignored
YUNET_ALONE = 0.60  # YuNet faces at or above this are blurred without other support
OWL_FACE_MIN = 0.15  # OWLv2 face candidates below this are ignored
OWL_FACE_ALONE = 0.35  # OWLv2 faces at or above this are blurred without other support
PERSON_CONF = 0.12  # OWLv2 person boxes whose head region gets an upscaled YuNet pass
PERSON_SUPPORT = 0.20  # OWLv2 person boxes that confirm weaker face candidates
PERSON_HEAD_BLUR = 0.30  # OWLv2 person boxes whose head region is blurred even if no face was found
PERSON_HEAD_MIN_H = 60  # ...if the person is at least this tall (px)
PART_CONF = 0.25  # OWLv2 wheel / headlight boxes: faces inside them are false positives
PART_OVERRIDE = 0.90  # ...unless YuNet is this sure
CROWD_FACES = 5  # with this many confident faces, YuNet faces >= YUNET_MIN are blurred without support,
# and the image is flagged needs_review (missed faces concentrate in crowds)
FACE_ASPECT = (0.4, 2.5)
FACE_MAX_AREA = 0.25
# Blurring
PAD = 0.20  # enlarge each plate box by this fraction of its width and height (half on each side)
FACE_PAD = 0.30  # faces: YuNet boxes are tight (brow to mouth), so a little more...
FACE_PAD_CHIN = 0.10  # ...plus this much of the height at the bottom, for chins of faces looking down
PAD_MIN_PX = 3
PLATE_BLOCKS = 5  # pixel blocks along the long side of a plate box
FACE_BLOCKS = 5
JPEG_QUALITY = 92

OWL_QUERIES = {
    "plate": ["a license plate", "a car number plate", "a vehicle registration plate"],
    "face": ["a human face", "a face of a person"],
    "person": ["a person", "a pedestrian", "a driver"],
    "car": ["a car", "a vehicle"],
    "part": ["a car wheel", "a tire", "a car headlight"],
}


# --------------------------------------------------------------------------- helpers


def _shape_filter(boxes: np.ndarray, w: int, h: int, aspect: tuple[float, float], max_area: float):
    """Split boxes into (acceptable shape, rejected). Boxes cut by the image
    border skip the aspect test (their visible part can be any shape)."""
    if not len(boxes):
        return boxes, boxes
    bw, bh = boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1]
    ar = bw / np.maximum(bh, 1e-3)
    edge = (boxes[:, 0] <= 1) | (boxes[:, 1] <= 1) | (boxes[:, 2] >= w - 1) | (boxes[:, 3] >= h - 1)
    ok = (((ar >= aspect[0]) & (ar <= aspect[1])) | edge) & (bw * bh <= max_area * w * h) & (bw >= 3) & (bh >= 2)
    return boxes[ok], boxes[~ok]


def plate_shape_simple(b: np.ndarray, w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
    """Plate shape filter without exceptions (for boxes found on crops)."""
    if not len(b):
        return b, b
    bw, bh = b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]
    ar = bw / np.maximum(bh, 1e-3)
    ok = (bw >= 6) & (bh >= 3) & (ar >= PLATE_ASPECT[0]) & (ar <= PLATE_ASPECT[1]) & (bw * bh <= PLATE_MAX_AREA * w * h)
    return b[ok], b[~ok]


def pad_boxes(boxes: np.ndarray, w: int, h: int, pad: float = PAD, extra_bottom: float = 0.0) -> np.ndarray:
    """Enlarge boxes by `pad` of their width and height (half on each side, at
    least PAD_MIN_PX) plus `extra_bottom` of the height at the bottom, rounded
    outwards to whole pixels and clipped to the image."""
    if not len(boxes):
        return boxes
    b = boxes.copy()
    bw, bh = b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]
    dx = np.maximum(bw * pad / 2, PAD_MIN_PX)
    dy = np.maximum(bh * pad / 2, PAD_MIN_PX)
    b[:, 0] = np.floor(b[:, 0] - dx).clip(0, w)
    b[:, 1] = np.floor(b[:, 1] - dy).clip(0, h)
    b[:, 2] = np.ceil(b[:, 2] + dx).clip(0, w)
    b[:, 3] = np.ceil(b[:, 3] + dy + bh * extra_bottom).clip(0, h)
    return b


def anonymize(img: np.ndarray, boxes: np.ndarray, blocks: int, rng: np.random.Generator) -> None:
    """In place: pixelate each box to about `blocks` cells along its long side,
    Gaussian-blur the cells into a smooth patch and add a little noise. Each cell
    averages more than one plate character, so no character survives, and the
    noise defeats matching a candidate text against the coarse cells."""
    H, W = img.shape[:2]
    for x1, y1, x2, y2 in boxes[:, :4].astype(int):
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(W, x2), min(H, y2)
        w, h = x2 - x1, y2 - y1
        if w < 2 or h < 2:
            continue
        roi = img[y1:y2, x1:x2].astype(np.float32)
        cell = max(3.0, max(w, h) / blocks)
        sw, sh = max(1, int(round(w / cell))), max(1, int(round(h / cell)))
        small = cv2.resize(roi, (sw, sh), interpolation=cv2.INTER_AREA)
        patch = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)
        patch = cv2.GaussianBlur(patch, (0, 0), sigmaX=max(1.0, cell * 0.6), borderType=cv2.BORDER_REPLICATE)
        patch += rng.normal(0, 4.0, patch.shape).astype(np.float32)
        # feather only the outermost few pixels (inside the padded box) so the
        # patch blends into the bumper; the detected box itself is fully replaced
        f = max(1, int(min(w, h) * 0.06))
        mask = np.ones((h, w), np.float32)
        if w > 2 * f and h > 2 * f:
            ramp = (np.arange(f, dtype=np.float32) + 1) / (f + 1)
            mx = np.ones(w, np.float32)
            my = np.ones(h, np.float32)
            mx[:f], mx[-f:] = ramp, ramp[::-1]
            my[:f], my[-f:] = ramp, ramp[::-1]
            mask = np.minimum(my[:, None], mx[None, :])
        out = patch * mask[..., None] + roi * (1 - mask[..., None])
        img[y1:y2, x1:x2] = np.clip(out, 0, 255).astype(np.uint8)


def raw_icc_profile(raw_path) -> tuple[bytes | None, str]:
    """The raw file's embedded ICC profile if it is an RGB profile (the blurred
    image is always 3-channel RGB), plus a note when a profile had to be dropped."""
    try:
        with Image.open(raw_path) as im:
            icc = im.info.get("icc_profile")
    except OSError:
        return None, ""
    if not icc:
        return None, ""
    if len(icc) >= 20 and icc[16:20] == b"RGB ":
        return icc, ""
    space = icc[16:20].decode("ascii", "replace").strip() if len(icc) >= 20 else "?"
    return None, f"raw ICC profile ({space}) is not RGB and was not copied"


def write_jpeg(dest, bgr: np.ndarray, raw_path) -> str:
    """Write the blurred image as JPEG (quality JPEG_QUALITY) with Pillow, carrying
    over the raw image's RGB ICC profile so wide-gamut originals keep their colours.
    No EXIF is written; pixels are already upright (cv2.imread applied the
    orientation). Returns a note for check_notes, or ""."""
    icc, note = raw_icc_profile(raw_path)
    kwargs = {"quality": JPEG_QUALITY, "optimize": True}
    if icc:
        kwargs["icc_profile"] = icc
    Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).save(dest, "JPEG", **kwargs)
    return note


def _rows(boxes: np.ndarray) -> list[list]:
    return [[int(b[0]), int(b[1]), int(b[2]), int(b[3]), round(float(b[4]), 3)] for b in boxes]


# --------------------------------------------------------------------------- pipeline


class Blurrer:
    def __init__(self):
        import blur_detectors as D
        from blur_check import LeakChecker

        self.D = D
        D.quiet_libraries()
        t = time.time()
        self.yolo = D.YoloPlateDetector(YOLO_MODEL, conf=YOLO_WEAK, tile=YOLO_TILE)
        self.yunet = D.YuNetFaceDetector(conf=YUNET_MIN)
        self.owl = D.OwlDetector(OWL_QUERIES)
        self.check = LeakChecker()
        self.detectors = [
            f"{self.yolo.name}: plates >= {YOLO_DIRECT} (>= {YOLO_CONF} if OWLv2 agrees or a zoomed pass "
            f"confirms with >= {YOLO_ZOOM_CONF}) on whole image, {YOLO_TILE}px tiles and upscaled car crops",
            f"{self.owl.name}: plates >= {OWL_PLATE_CONF} (>= {OWL_PLATE_VERIFY} if a zoomed YOLO pass confirms), "
            f"faces >= {OWL_FACE_ALONE} (>= {OWL_FACE_MIN} inside a person), cars >= {CAR_CONF}, "
            f"persons >= {PERSON_CONF} (head blurred if >= {PERSON_HEAD_BLUR} and no face), "
            f"wheels/headlights >= {PART_CONF} veto faces",
            f"{self.yunet.name}: faces >= {YUNET_ALONE} (>= {YUNET_MIN} with person/face support or in a "
            f"crowd), multi-scale, mirrored borders, 2x tiles, person head crops",
            f"leak check: {' + '.join(self.check.names)}",
            f"blur: plate boxes enlarged {PAD:.0%}, face boxes {FACE_PAD:.0%} (+{FACE_PAD_CHIN:.0%} below); "
            f"pixelated to "
            f"{PLATE_BLOCKS} blocks along the long side, gaussian, noise",
        ]
        self.timing: dict[str, float] = {}
        print(f"models loaded in {time.time() - t:.1f}s", file=sys.stderr)

    def _t(self, key: str, t0: float) -> float:
        now = time.time()
        self.timing[key] = self.timing.get(key, 0.0) + now - t0
        return now

    def _plates(self, img, owl) -> tuple[np.ndarray, np.ndarray, dict]:
        D = self.D
        h, w = img.shape[:2]
        t = time.time()
        yolo = self.yolo.detect(img)
        t = self._t("yolo", t)
        # cars that are small in the frame: YOLO on an upscaled crop of each
        cars = owl["car"][owl["car"][:, 4] >= CAR_CONF]
        if len(cars):
            # at the tile scale a car narrower than this has a plate of < ~20 px
            cw, ch = cars[:, 2] - cars[:, 0], cars[:, 3] - cars[:, 1]
            cars = cars[(cw < CAR_CROP_MAX_W * YOLO_TILE) & (cw >= 24) & (ch >= 16)]
            cars = D.clip_boxes(pad_boxes(cars, w, h, 0.1), w, h)
            if len(cars) > CAR_CROPS_MAX:
                cars = cars[np.argsort(-cars[:, 4])[:CAR_CROPS_MAX]]
        yolo_cars = self.yolo.detect_in_regions(img, cars) if len(cars) else D.EMPTY
        yolo_cars, _ = plate_shape_simple(yolo_cars, w, h)
        yolo_all = D.nms(np.vstack([yolo, yolo_cars]), 0.5)
        t = self._t("yolo_cars", t)

        def plate_shape(b, aspect, max_area, sure=None):
            if not len(b):
                return b, b
            bw, bh = b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]
            ar = bw / np.maximum(bh, 1e-3)
            ok = (bw >= 6) & (bh >= 3) & (bw * bh <= max_area * w * h)
            shape_ok = (ar >= aspect[0]) & (ar <= aspect[1])
            if sure is not None:
                shape_ok |= b[:, 4] >= sure
            ok &= shape_ok
            return b[ok], b[~ok]

        y_acc, y_rej = plate_shape(yolo_all[yolo_all[:, 4] >= YOLO_CONF], PLATE_ASPECT, PLATE_MAX_AREA, YOLO_SURE)
        y_weak = yolo_all[yolo_all[:, 4] < YOLO_CONF]
        # OWLv2 plate candidates: drop context boxes that contain a YOLO plate
        owl_p, _ = plate_shape(owl["plate"][owl["plate"][:, 4] >= OWL_PLATE_VERIFY],
                               OWL_PLATE_ASPECT, OWL_PLATE_MAX_AREA)
        sure_y = yolo_all[yolo_all[:, 4] >= 0.3]
        if len(owl_p) and len(sure_y):
            area_o = (owl_p[:, 2] - owl_p[:, 0]) * (owl_p[:, 3] - owl_p[:, 1])
            keep = np.ones(len(owl_p), bool)
            for i, o in enumerate(owl_p):
                cov = D.coverage(sure_y, o[None])
                big = area_o[i] > 2.5 * (sure_y[:, 2] - sure_y[:, 0]) * (sure_y[:, 3] - sure_y[:, 1])
                if np.any((cov > 0.8) & big):
                    keep[i] = False
            owl_p = owl_p[keep]
        o_acc = owl_p[owl_p[:, 4] >= OWL_PLATE_CONF]
        # weak YOLO boxes need OWLv2 support, else they join the zoom check
        if len(y_acc):
            sup = y_acc[:, 4] >= YOLO_DIRECT
            if len(owl_p):
                sup |= D.iou_matrix(y_acc, owl_p).max(axis=1) > 0.25
            y_mid, y_acc = y_acc[~sup], y_acc[sup]
        else:
            y_mid = D.EMPTY
        mid = owl_p[owl_p[:, 4] < OWL_PLATE_CONF]
        if len(mid) and len(y_acc):
            mid = mid[D.coverage(mid, y_acc) < 0.5]
        mid = np.vstack([mid, y_mid])
        # zoomed YOLO pass around the remaining mid-score candidates
        zoom = D.EMPTY
        if len(mid):
            ctx = mid.copy()
            bw, bh = ctx[:, 2] - ctx[:, 0], ctx[:, 3] - ctx[:, 1]
            m = np.maximum(np.maximum(bw, bh) * 1.0, 48)
            ctx[:, 0] -= m
            ctx[:, 1] -= m
            ctx[:, 2] += m
            ctx[:, 3] += m
            ctx = D.clip_boxes(ctx, w, h)
            order = np.argsort(-mid[:, 4])[:ZOOM_CROPS_MAX]
            zoom = self.yolo.detect_in_regions(img, ctx[order], min_side=608, max_frac=0.5)
            zoom, _ = plate_shape(zoom[zoom[:, 4] >= YOLO_ZOOM_CONF], PLATE_ASPECT, PLATE_MAX_AREA)
            if len(zoom):
                # the zoomed plate must be the OWLv2 candidate (its centre inside it, enlarged by half)
                cand = mid[order].copy()
                cw, ch = cand[:, 2] - cand[:, 0], cand[:, 3] - cand[:, 1]
                cand[:, 0] -= cw / 4
                cand[:, 2] += cw / 4
                cand[:, 1] -= ch / 4
                cand[:, 3] += ch / 4
                cx, cy = (zoom[:, 0] + zoom[:, 2]) / 2, (zoom[:, 1] + zoom[:, 3]) / 2
                hit = ((cx[:, None] >= cand[None, :, 0]) & (cx[:, None] <= cand[None, :, 2])
                       & (cy[:, None] >= cand[None, :, 1]) & (cy[:, None] <= cand[None, :, 3])).any(axis=1)
                zoom = zoom[hit]
        t = self._t("zoom", t)
        mid_unverified = mid[D.coverage(mid, zoom) < 0.5] if len(zoom) and len(mid) else mid
        plates = np.vstack([y_acc, o_acc, zoom])
        weak = np.vstack([y_weak, y_rej, mid_unverified])
        if len(weak):
            weak = weak[(weak[:, 2] - weak[:, 0]) * (weak[:, 3] - weak[:, 1]) <= OWL_PLATE_MAX_AREA * w * h]
            if len(plates):
                weak = weak[D.coverage(weak, plates) < 0.5]
        return plates, weak, {"yolo": yolo_all, "owl_plate": owl["plate"], "zoom": zoom, "cars": cars}

    def _faces(self, img, owl) -> tuple[np.ndarray, np.ndarray, dict]:
        D = self.D
        h, w = img.shape[:2]
        t = time.time()
        yun = self.yunet.detect(img)
        t = self._t("yunet", t)
        persons = owl["person"][owl["person"][:, 4] >= PERSON_CONF]
        yun_p = D.EMPTY
        if len(persons):
            # head region: top 40 % of the person box, a bit wider
            heads = persons.copy()
            ph, pw = heads[:, 3] - heads[:, 1], heads[:, 2] - heads[:, 0]
            heads[:, 3] = heads[:, 1] + 0.4 * ph
            heads[:, 0] -= 0.15 * pw
            heads[:, 2] += 0.15 * pw
            heads[:, 1] -= 0.05 * ph
            heads = D.clip_boxes(heads, w, h)
            if len(heads) > 20:
                heads = heads[np.argsort(-heads[:, 4])[:20]]
            yun_p = self.yunet.detect_in_regions(img, heads)
        t = self._t("yunet_persons", t)
        yun_all = D.nms(np.vstack([yun, yun_p]), 0.4)
        yun_all, _ = _shape_filter(yun_all, w, h, FACE_ASPECT, FACE_MAX_AREA)
        owl_f, _ = _shape_filter(owl["face"][owl["face"][:, 4] >= OWL_FACE_MIN], w, h, FACE_ASPECT, FACE_MAX_AREA)
        parts = owl["part"][owl["part"][:, 4] >= PART_CONF]
        support_f = owl_f

        def in_part(b):
            return D.coverage(b, parts) > 0.6 if len(parts) else np.zeros(len(b), bool)

        def in_person(b):
            """Face-sized box in the upper half of a person box."""
            strong = persons[persons[:, 4] >= PERSON_SUPPORT]
            if not len(strong) or not len(b):
                return np.zeros(len(b), bool)
            ok = np.zeros(len(b), bool)
            for p in strong:
                ph = p[3] - p[1]
                cov = D.coverage(b, p[None])
                small = (b[:, 3] - b[:, 1]) <= 0.45 * ph
                upper = b[:, 1] <= p[1] + 0.5 * ph
                ok |= (cov > 0.7) & small & upper
            return ok

        accepted, suppressed = [], []
        if len(yun_all):
            part = in_part(yun_all)
            sup = in_person(yun_all)
            if len(support_f):
                sup |= D.coverage(yun_all, support_f) > 0.3
            alone = YUNET_ALONE
            if ((yun_all[:, 4] >= YUNET_ALONE) & ~part).sum() >= CROWD_FACES:
                alone = YUNET_MIN  # a crowd: weaker face candidates are almost always people too
            ok = ((yun_all[:, 4] >= alone) & ~part) | ((yun_all[:, 4] >= YUNET_MIN) & sup) \
                | (yun_all[:, 4] >= PART_OVERRIDE)
            accepted.append(yun_all[ok])
            suppressed.append(yun_all[~ok])
        if len(owl_f):
            part = in_part(owl_f)
            ok = ((owl_f[:, 4] >= OWL_FACE_ALONE) | in_person(owl_f)) & ~part
            accepted.append(owl_f[ok])
            suppressed.append(owl_f[~ok & (owl_f[:, 4] >= 0.2)])
        faces = np.vstack(accepted) if accepted else D.EMPTY
        suppressed = np.vstack(suppressed) if suppressed else D.EMPTY
        # a clear person without a detected face (turned away, cut by the frame,
        # blurry): blur the estimated head region anyway
        heads = []
        for p in persons[persons[:, 4] >= PERSON_HEAD_BLUR]:
            pw, ph = p[2] - p[0], p[3] - p[1]
            if ph < PERSON_HEAD_MIN_H or p[1] <= 2:  # small, or head cut off by the top edge
                continue
            hb = np.array([p[0] + 0.1 * pw, p[1] - 0.02 * ph, p[2] - 0.1 * pw,
                           p[1] + min(0.3 * ph, 1.1 * 0.8 * pw), p[4]], np.float32)
            if len(faces) and D.coverage(faces, hb[None]).max() > 0.5:
                continue
            heads.append(hb)
        if heads:
            faces = np.vstack([faces, D.clip_boxes(np.array(heads, np.float32), w, h)])
        return faces, suppressed, {"yunet": yun_all, "owl_face": owl["face"], "persons": persons, "parts": parts}

    def detect(self, img: np.ndarray) -> dict:
        D = self.D
        h, w = img.shape[:2]
        t = time.time()
        owl = self.owl.detect(img)
        self._t("owl", t)
        plates, weak, dbg_p = self._plates(img, owl)
        faces, suppressed, dbg_f = self._faces(img, owl)
        # merge strongly overlapping boxes into unions, then enlarge
        plates = D.merge_overlapping(plates, iou=0.4, contain=0.9) if len(plates) else D.EMPTY
        faces = D.merge_overlapping(faces, iou=0.4, contain=0.9) if len(faces) else D.EMPTY
        return {
            "plates": pad_boxes(plates, w, h),
            "faces": pad_boxes(faces, w, h, FACE_PAD, FACE_PAD_CHIN),
            "weak": weak,
            "suppressed_faces": suppressed,
            "cars": pad_boxes(owl["car"][owl["car"][:, 4] >= CAR_CONF], w, h, 0.2),
            "debug": {**dbg_p, **dbg_f},
        }

    def process(self, rec: dict, rng: np.random.Generator) -> dict:
        raw = data_path(rec["raw"]["path"])
        img = cv2.imread(str(raw), cv2.IMREAD_COLOR)
        if img is None:
            raise RuntimeError(f"cannot read {raw}")
        h, w = img.shape[:2]
        det = self.detect(img)
        out = img.copy()
        anonymize(out, det["faces"], FACE_BLOCKS, rng)
        anonymize(out, det["plates"], PLATE_BLOCKS, rng)
        dest = BLURRED / rec["class_id"] / f"{rec['id']}.jpg"
        dest.parent.mkdir(parents=True, exist_ok=True)
        icc_note = write_jpeg(dest, out, raw)
        status, notes = self.check.check(out, det["plates"], det["faces"], det["weak"], det["cars"])
        if icc_note:
            notes.append(icc_note)
        if not len(det["plates"]):
            notes.append("no plate detected")
        if len(det["faces"]) >= CROWD_FACES:
            status = "needs_review"
            notes.append(f"crowd ({len(det['faces'])} faces blurred): check for missed, turned or partly hidden faces")
        supp = [b for b in det["suppressed_faces"] if b[3] - b[1] >= 16 and b[4] >= 0.45]
        for b in sorted(supp, key=lambda b: -b[4])[:5]:
            notes.append(f"face-like candidate not blurred (car part or unsupported) at "
                         f"[{int(b[0])},{int(b[1])},{int(b[2])},{int(b[3])}] ({b[4]:.2f})")
        rw, rh = rec["raw"].get("width"), rec["raw"].get("height")
        if rw and rh and (rw, rh) != (w, h):
            notes.append(f"decoded size {w}x{h} differs from manifest raw size {rw}x{rh}")
        return {
            "path": rel(dest),
            "plates": _rows(det["plates"]),
            "faces": _rows(det["faces"]),
            "detectors": self.detectors,
            "check": status,
            "check_notes": "; ".join(notes),
        }

    def peak_vram_mb(self) -> float:
        torch = self.owl.torch
        return torch.cuda.max_memory_allocated() / 2**20 if self.owl.device == "cuda" else 0.0

    def close(self):
        self.owl.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--classes", help="comma-separated class ids (default: all)")
    ap.add_argument("--force", action="store_true", help="reprocess records that already have `blur`")
    ap.add_argument("--sheets-only", action="store_true", help="only (re)write the contact sheets")
    ap.add_argument("--limit", type=int, default=0, help="process at most N images (testing)")
    args = ap.parse_args(argv)

    classes = None
    if args.classes:
        classes = {c.strip() for c in args.classes.split(",") if c.strip()}
        unknown = classes - set(class_ids())
        if unknown:
            ap.error(f"unknown class ids: {', '.join(sorted(unknown))}")

    manifest = load_manifest()
    from blur_sheets import write_sheets

    if not args.sheets_only:
        todo = [r for _, r in sorted(manifest.items())
                if r.get("raw") and (classes is None or r.get("class_id") in classes)
                and (args.force or not r.get("blur"))]
        if args.limit:
            todo = todo[: args.limit]
        print(f"{len(todo)} images to blur", file=sys.stderr)
        if todo:
            blurrer = Blurrer()
            rng = np.random.default_rng()
            n_ok = n_plates = n_faces = n_review = n_fail = 0
            t0 = time.time()
            try:
                for i, rec in enumerate(todo, 1):
                    t = time.time()
                    try:
                        rec["blur"] = blurrer.process(rec, rng)
                    except Exception as e:  # keep going; the record stays without `blur`
                        n_fail += 1
                        print(f"[{i}/{len(todo)}] {rec['id']}: FAILED {e}", file=sys.stderr)
                        continue
                    b = rec["blur"]
                    n_ok += 1
                    n_plates += len(b["plates"])
                    n_faces += len(b["faces"])
                    n_review += b["check"] == "needs_review"
                    print(f"[{i}/{len(todo)}] {rec['id']}: {len(b['plates'])} plates, {len(b['faces'])} faces, "
                          f"{b['check']} ({time.time() - t:.2f}s)" + (f" - {b['check_notes']}" if b["check_notes"] else ""),
                          file=sys.stderr)
                    if i % 20 == 0:
                        save_manifest(manifest)
            finally:
                save_manifest(manifest)
                vram = blurrer.peak_vram_mb()
                timing = dict(blurrer.timing)
                blurrer.close()
            dt = time.time() - t0
            print(f"\nprocessed {n_ok} images ({n_fail} failed) in {dt:.0f}s ({dt / max(n_ok, 1):.2f}s/image, "
                  f"peak GPU memory {vram:.0f} MiB)")
            print("time per stage: " + ", ".join(f"{k} {v / max(n_ok, 1):.2f}s" for k, v in timing.items()),
                  file=sys.stderr)
            print(f"plates found: {n_plates}, faces found: {n_faces}")
            print(f"needs review: {n_review}")
    sheets = write_sheets(manifest, classes)
    print(f"contact sheets: {len(sheets)} in data/review/blur/")
    total = [r for r in manifest.values() if r.get("blur") and (classes is None or r.get("class_id") in classes)]
    print(f"blurred records: {len(total)}, needs review: {sum(r['blur']['check'] == 'needs_review' for r in total)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

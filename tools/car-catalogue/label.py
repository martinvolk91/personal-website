"""Stage 3: propose labels for every raw image (usable, car box, view, colour, class outlier).

    python label.py [--classes id1,id2] [--force] [--debug-out FILE]

Runs locally on the GPU; raw images never leave this machine. Every value is
a proposal for the human review in stage 4, so the scores are meant to be
honest and anything doubtful gets a flag.

Models (all loaded one at a time, fp16):
  * Grounding DINO (IDEA-Research/grounding-dino-tiny, Apache-2.0): car boxes
  * SAM 2.1 (facebook/sam2.1-hiera-small, Apache-2.0): car mask in the box
  * Orient Anything v1 (Viglong/Orient-Anything ronormsigma1, CC BY 4.0, on
    DINOv2-large, Apache-2.0): azimuth of the masked car -> view
  * SigLIP 2 (google/siglip2-so400m-patch16-384, Apache-2.0): zero-shot scene,
    view, colour and class checks, and image embeddings for class outliers

Writes the `labels` key of each manifest record (see README.md) and saves the
manifest once at the end; an interrupted run writes nothing, so just rerun it.
Extra per-image numbers (all scores, colour clusters, both view votes) go to
--debug-out if given. Car cut-out embeddings are cached in data/label-cache/ so
later runs on new records still compare them with the whole class.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps

import common
import label_colour
import label_prompts as P
from label_models import Detector, PromptGroup, Segmenter, SigLIP, box_contain, softmax

WORK_MAX_SIDE = 2048  # images are processed at most this large; boxes are scaled back to raw pixels
CACHE_DIR = common.DATA / "label-cache"

# --- decision parameters ------------------------------------------------------------
T_SCENE = 1.0  # softmax temperature over SigLIP scene-category logits
# log-prior added to scene logits: toys and renders are rare in Commons car categories, and
# SigLIP rates clean, close showroom or studio-like photos almost as "toy" / "render" as "photo"
SCENE_PRIOR = {"toy": -3.5, "render": -2.5}
SCENE_BAD = ("interior", "detail", "toy", "render", "police", "no_car")  # scene categories that reject
T_VIEW = 1.0
T_COLOUR = 1.0
T_CLASS = 1.0
MIN_CAR_AREA = 0.03  # car box below 3 % of the image: unusable ...
GOOD_CAR_AREA = 0.10  # ... rising to fully usable at 10 %
MIN_CAR_PIXELS = 250  # car box's long side below this many raw pixels: unusable ...
GOOD_CAR_PIXELS = 500  # ... rising to fully usable here (flag low_resolution below)
GREYSCALE_CHROMA = 4.0  # 99th percentile of CIELAB chroma in the car crop below this: black-and-white photo
OTHER_CAR_FLAG = 0.35  # second car at least this big relative to the main car: flag other_cars
OTHER_CAR_REJECT = 0.75  # ... this big: no clear main car -> multiple_cars
USABLE_THRESHOLD = 0.5
COLOUR_RULE_WEIGHT = 0.35  # weight of the CIELAB rules vs. the SigLIP colour vote (0.65)
CENTROID_Z = 3.5  # robust z of the distance to the class centroid where the centroid score is 0.5
MIN_POOL = 5  # fewer usable images in a class: no centroid, zero-shot check only
CUTOUT_SIZE = 384  # side of the stored car cutout (SigLIP input size; Orient Anything uses 224)
DET_BATCH = 2  # Grounding DINO needs ~0.75 GB per image in a batch; 2 is as fast as 8
# Folded azimuth (0 = camera sees the front, 180 = the rear) to views. Orient Anything puts
# typical three-quarter photos at 20..40 deg from the axis, so front/rear end at 15 deg.
VIEW_BINS = [(0.0, 15.0, "front"), (15.0, 67.5, "front34"), (67.5, 112.5, "side"),
             (112.5, 165.0, "rear34"), (165.0, 180.01, "rear")]


# --- image loading ---------------------------------------------------------------

def load_work_image(path: Path) -> tuple[Image.Image, float, tuple[int, int]]:
    """RGB image (EXIF orientation applied, as browsers show it) at most WORK_MAX_SIDE; scale; raw size."""
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    W, H = im.size
    s = min(1.0, WORK_MAX_SIDE / max(W, H))
    if s < 1.0:
        im = im.convert("RGB").resize((max(1, round(W * s)), max(1, round(H * s))), Image.BILINEAR, reducing_gap=2.0)
    return im.convert("RGB"), s, (W, H)


def _cutout(st: dict) -> Image.Image:
    return Image.open(io.BytesIO(st["cutout"])).convert("RGB")


def batches(items: list, bs: int, loader, workers: int = 6):
    """Yield (items, loaded) per batch; the next batch loads in background threads."""
    chunks = [items[i:i + bs] for i in range(0, len(items), bs)]
    if not chunks:
        return
    with ThreadPoolExecutor(workers) as ex:
        nxt = [ex.submit(loader, it) for it in chunks[0]]
        for ci, ch in enumerate(chunks):
            cur = nxt
            if ci + 1 < len(chunks):
                nxt = [ex.submit(loader, it) for it in chunks[ci + 1]]
            yield ch, [f.result() for f in cur]


# --- phase A: detection ------------------------------------------------------------

def choose_main(boxes: np.ndarray, scores: np.ndarray, W: int, H: int) -> dict:
    """Pick the main car: big, central, confident. Report competing cars and truncation."""
    if len(boxes) == 0:
        return {"main": None}
    area = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]) / (W * H)
    cx = (boxes[:, 0] + boxes[:, 2]) / 2 / W
    cy = (boxes[:, 1] + boxes[:, 3]) / 2 / H
    central = 1 - np.minimum(1, np.hypot(cx - 0.5, cy - 0.5) / 0.7)
    conf = np.clip(scores / 0.5, 0, 1)  # Grounding DINO: clear cars score 0.5..0.9
    prom = area * (0.6 + 0.4 * central) * (0.3 + 0.7 * conf)
    i = int(np.argmax(prom))
    mb = boxes[i]
    second, n_other = 0.0, 0
    for j in range(len(boxes)):
        if j == i or scores[j] < 0.2:
            continue
        r = area[j] / max(area[i], 1e-9)
        # a box merging the main car with a neighbour does not count; a box inside the main box
        # is part of the main car (front, wheel), unless it is big and about as confident: then
        # the main box itself probably spans two cars
        if box_contain(mb, boxes[j]) > 0.8:
            continue
        if box_contain(boxes[j], mb) > 0.6 and not (r >= 0.25 and scores[j] >= 0.8 * scores[i]):
            continue
        # a weakly detected car cut by the frame (foreground car at the edge of a street photo)
        # competes less for attention than a whole car next to the main one
        b = boxes[j]
        at_edge = b[0] <= 0.01 * W or b[1] <= 0.01 * H or b[2] >= 0.99 * W or b[3] >= 0.99 * H
        if at_edge and scores[j] < 0.35:
            r *= 0.5
        if r >= 0.15:
            n_other += 1
        second = max(second, float(r))
    return {"main": mb.astype(float).tolist(), "main_score": float(scores[i]), "area": float(area[i]),
            "second_ratio": second, "n_other": n_other}


# --- phase B: mask, colour, orientation --------------------------------------------

def crop_region(box, W, H, margin=0.08):
    x1, y1, x2, y2 = box
    mx, my = (x2 - x1) * margin, (y2 - y1) * margin
    return [max(0, int(x1 - mx)), max(0, int(y1 - my)), min(W, int(np.ceil(x2 + mx))), min(H, int(np.ceil(y2 + my)))]


def border_contact(mask: np.ndarray, region, W, H) -> dict:
    """For each image side, the share of the car's extent along that side that touches the image edge.

    A car cut through the middle by the frame touches it over most of its height (~0.8..1);
    a cut-off bumper tip or mirror only over a small part.
    """
    x1, y1, x2, y2 = region
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return {"left": 0.0, "right": 0.0, "top": 0.0, "bottom": 0.0}
    hgt = ys.max() - ys.min() + 1
    wid = xs.max() - xs.min() + 1
    t = max(3, round(0.01 * max(W, H)))  # detector boxes stop a few pixels short of the edge
    rw, rh = x2 - x1, y2 - y1
    out = {}
    out["left"] = float(mask[:, :t].any(axis=1).sum() / hgt) if x1 == 0 and xs.min() < t else 0.0
    out["right"] = float(mask[:, -t:].any(axis=1).sum() / hgt) if x2 >= W and xs.max() >= rw - t else 0.0
    out["top"] = float(mask[:t, :].any(axis=0).sum() / wid) if y1 == 0 and ys.min() < t else 0.0
    out["bottom"] = float(mask[-t:, :].any(axis=0).sum() / wid) if y2 >= H and ys.max() >= rh - t else 0.0
    return {k: round(v, 3) for k, v in out.items()}


def oa_view_probs(az_probs: np.ndarray) -> np.ndarray:
    """Fold the 360-bin azimuth distribution (left/right symmetric) into the 5 views."""
    deg = np.arange(360)
    folded = np.where(deg <= 180, deg, 360 - deg)
    p = np.array([az_probs[(folded >= lo) & (folded < hi)].sum() for lo, hi, _ in VIEW_BINS])
    return p / p.sum()


def square_crop(im: Image.Image, box, margin=0.06) -> Image.Image:
    """Square crop centred on the box, padded with grey where it leaves the image."""
    x1, y1, x2, y2 = box
    side = max(x2 - x1, y2 - y1) * (1 + 2 * margin)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    l, t = int(round(cx - side / 2)), int(round(cy - side / 2))
    side = int(round(side))
    canvas = Image.new("RGB", (side, side), (128, 128, 128))
    canvas.paste(im.crop((max(0, l), max(0, t), min(im.width, l + side), min(im.height, t + side))),
                 (max(0, -l), max(0, -t)))
    return canvas


# --- decisions ------------------------------------------------------------------------

def decide_usable(st: dict) -> tuple[bool, float, str | None, list[str]]:
    flags: list[str] = []
    det = st["det"]
    p = dict(zip(st["scene_cats"], st["p_scene"]))
    if det["main"] is None:
        reason = max((c for c in p if c != P.SCENE_OK), key=lambda c: p[c])
        reason = reason if p[reason] > 0.5 and reason in ("interior", "detail", "toy", "render") else "no_car"
        return False, round(0.05 * p[P.SCENE_OK], 3), reason, ["no_car_detected"]
    factors = {}
    # scene: how much more plausible "an ordinary photo of a car" is than the most plausible
    # problem; "multiple" is judged with the detector geometry below
    ok = p[P.SCENE_OK] + p["commercial"] + p["multiple"]
    bad = max(p[c] for c in SCENE_BAD)
    factors["scene"] = ok / (ok + bad)
    if p["commercial"] >= 0.5:
        flags.append("taxi_or_livery")
    a = det["area"]
    factors["car_too_small"] = float(np.clip((a - MIN_CAR_AREA) / (GOOD_CAR_AREA - MIN_CAR_AREA), 0, 1))
    if a < GOOD_CAR_AREA * 1.5 and factors["car_too_small"] >= 0.5:
        flags.append("car_small")
    sec = det["second_ratio"]
    if sec >= OTHER_CAR_REJECT:
        factors["multiple_cars"] = 0.25
    elif sec >= OTHER_CAR_FLAG:
        factors["multiple_cars"] = 1.0 - 0.5 * (sec - OTHER_CAR_FLAG) / (OTHER_CAR_REJECT - OTHER_CAR_FLAG)
        flags.append("other_cars")
    else:
        factors["multiple_cars"] = 1.0
    # SigLIP's "several cars / car park / traffic" also counts, mildly (detector boxes can merge cars)
    factors["multiple_cars"] *= 1.0 - 0.6 * p["multiple"]
    bc = st.get("border", {"left": 0, "right": 0, "top": 0, "bottom": 0})
    touching = [k for k, v in bc.items() if v > 0.05]
    worst = max(bc.values())
    if len(touching) >= 3 or (bc["left"] > 0.05 and bc["right"] > 0.05):
        factors["car_cut_off"] = 0.2  # wider than the frame or cut on three sides: a close-up
    elif worst > 0.65:
        factors["car_cut_off"] = 0.35  # the frame cuts through the car body
    elif worst > 0.35:
        factors["car_cut_off"] = 0.75  # a bumper, wheels or a corner are cut off
        flags.append("car_cut_off")
    elif worst > 0.15:
        factors["car_cut_off"] = 0.92
        flags.append("car_cut_off")
    else:
        factors["car_cut_off"] = 1.0
    # resolution of the car itself, in raw pixels
    long_side = max(st["det"]["main"][2] - st["det"]["main"][0], st["det"]["main"][3] - st["det"]["main"][1])
    long_side /= st.get("scale", 1.0)
    factors["low_resolution"] = float(np.clip((long_side - MIN_CAR_PIXELS) / (GOOD_CAR_PIXELS - MIN_CAR_PIXELS), 0, 1))
    if long_side < GOOD_CAR_PIXELS:
        flags.append("low_resolution")
    score = float(np.prod(list(factors.values())))
    # name the reason: the weakest geometric factor, or the strongest competing scene category
    reason = None
    if score < USABLE_THRESHOLD:
        geo = min(("car_too_small", "multiple_cars", "car_cut_off", "low_resolution"), key=lambda k: factors[k])
        scene_bad = max(SCENE_BAD, key=lambda c: p[c])
        if factors["scene"] <= factors[geo]:
            reason = scene_bad
            if p["multiple"] > p[scene_bad] and sec >= OTHER_CAR_FLAG:
                reason = "multiple_cars"
        else:
            reason = geo
    for c in ("interior", "detail", "toy", "render", "police"):
        if p[c] >= 0.15 and reason != c:
            flags.append(f"possible_{c}")
    if 0.3 <= score <= 0.7:
        flags.append("low_usable_conf")
    return score >= USABLE_THRESHOLD, round(score, 3), reason, flags


def decide_view(st: dict) -> tuple[str | None, float, float | None, list[str]]:
    flags: list[str] = []
    p_clip = st.get("p_view_clip")
    p_oa = st.get("p_view_oa")
    if p_clip is None:
        return None, 0.0, None, flags
    views = common.VIEWS
    if p_oa is not None:
        # product of experts; a little smoothing so one confident model cannot veto alone
        pc = 0.9 * p_clip + 0.1 / len(views)
        po = 0.9 * p_oa + 0.1 / len(views)
        p = pc * po
        p = p / p.sum()
        if int(np.argmax(p_clip)) != int(np.argmax(p_oa)):
            flags.append("view_disagree")
            # disagreement caps the confidence at 0.2..0.6, lower when either model is unsure
            p_conf = min(float(p.max()), 0.2 + 0.4 * min(float(p_clip.max()), float(p_oa.max())))
        else:
            p_conf = float(p.max())
    else:
        p = p_clip
        p_conf = float(p.max())
    view = views[int(np.argmax(p))]
    conf = round(float(np.clip(p_conf, 0, 0.99)), 3)
    if conf < 0.6:
        flags.append("low_view_conf")
    if st.get("polar") is not None and abs(st["polar"]) >= 35:
        flags.append("high_viewpoint")
    az = st.get("azimuth")
    return view, conf, (round(float(az), 1) if az is not None else None), flags


def decide_colour(st: dict) -> tuple[str | None, float, list[str], list[str]]:
    flags: list[str] = []
    p_clip = st.get("p_colour_clip")
    if p_clip is None:
        return None, 0.0, [], flags
    codes = label_colour.CODES
    rule = st.get("colour_rule")
    if rule is not None and rule["n_pixels"] > 0:
        pr = 0.7 * rule["p"] + 0.3 / len(codes)  # smoothed: reflections can zero out the true code
        pc = 0.85 * p_clip + 0.15 / len(codes)
        # weighted geometric mean: both must support the code; the pixel rules get less weight
        # because reflections, shade and glass move whole clusters across the thresholds
        p = pr ** COLOUR_RULE_WEIGHT * pc ** (1 - COLOUR_RULE_WEIGHT)
        p = p / p.sum()
        r_top, c_top = int(np.argmax(rule["p"])), int(np.argmax(p_clip))
        # disagreement: the pixel rules clearly prefer another code than the SigLIP vote
        # (a near-tie in the rules, e.g. body colour vs. reflections, counts as support)
        if r_top != c_top and rule["p"][r_top] - rule["p"][c_top] > 0.15:
            flags.append("colour_uncertain")
        boundary = rule["boundary"]
    else:
        p, boundary = p_clip, []
        flags.append("colour_uncertain")
    order = np.argsort(-p)
    colour = codes[int(order[0])]
    conf = float(p[order[0]])
    alts = [codes[int(i)] for i in order[1:4] if p[i] >= 0.12]
    for b in boundary:
        if b != colour and b not in alts:
            alts.append(b)
    if boundary:  # the dominant body colour sits near a rule threshold (white/silver, dark blue/black, ...)
        flags.append("colour_uncertain")
    if "colour_uncertain" in flags:
        conf = min(conf, 0.6)
    if conf < 0.5 and "colour_uncertain" not in flags:
        flags.append("colour_uncertain")
    if st.get("greyscale"):
        flags += ["greyscale_photo", "colour_uncertain"]
        conf = min(conf, 0.15)
    return colour, round(min(conf, 0.97), 3), alts[:3], flags


def _sig(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-x)))


def class_outliers(items: list[dict], classes: list[dict], cache: dict[str, np.ndarray],
                   manifest: dict) -> None:
    """class_outlier in 0..1 from a robust class centroid and a zero-shot class check.

    Centroid: trimmed mean (farthest 20 % dropped) of the SigLIP embeddings of the car
    cut-outs (SAM 2 mask on white; whole-crop embeddings mostly measured the setting, not
    the car) of the class's usable images, this run plus cached earlier runs, leave-one-out
    for images in the pool. The distance becomes a robust z-score (median / MAD of the
    pool's own leave-one-out distances). Zero-shot: SigLIP on the square crop over all class
    names and generations plus lookalike models (label_prompts.CONFUSERS).
    """
    ids = [c["id"] for c in classes]
    pool: dict[str, dict[str, np.ndarray]] = {c: {} for c in ids}
    run_ids = {st["id"] for st in items}
    for st in items:
        if st["usable"] and st.get("emb") is not None and st["class_id"] in pool:
            pool[st["class_id"]][st["id"]] = st["emb"]
    for rid, emb in cache.items():
        rec = manifest.get(rid)
        if rid in run_ids or not rec or rec.get("class_id") not in pool:
            continue
        lab = rec.get("labels") or {}
        rv = rec.get("review") or {}
        cid = rv.get("class_id") if rv.get("status") == "accepted" and rv.get("class_id") else rec["class_id"]
        if lab.get("usable") and rv.get("status") != "rejected" and cid in pool:
            pool[cid][rid] = emb
    cent: dict[str, dict] = {}
    for c, members in pool.items():
        if len(members) < MIN_POOL:
            continue
        mids = list(members)
        E = np.stack([members[m] for m in mids])
        keep = np.ones(len(E), bool)
        for _ in range(3):  # trimmed mean: drop the 20 % farthest and re-average
            cen = E[keep].mean(0)
            d = 1 - E @ (cen / np.linalg.norm(cen))
            keep = d <= np.quantile(d, 0.8)
        ksum, kn = E[keep].sum(0), int(keep.sum())
        info = {"sum": ksum, "n": kn, "keep": dict(zip(mids, keep)), "size": len(E)}
        cen = ksum / np.linalg.norm(ksum)
        # leave-one-out distances of the pool members give the spread
        dl = []
        for m, e, k in zip(mids, E, keep):
            c_loo = ksum - e if k else ksum
            dl.append(1 - float(e @ (c_loo / np.linalg.norm(c_loo))))
        dl = np.array(dl)
        med = float(np.median(dl))
        info.update(cen=cen, med=med, mad=max(float(np.median(np.abs(dl - med))) * 1.4826, 0.01))
        cent[c] = info

    def centroid_for(c: str, rid: str) -> np.ndarray:
        info = cent[c]
        if info["keep"].get(rid):
            v = info["sum"] - pool[c][rid]
            return v / np.linalg.norm(v)
        return info["cen"]

    for st in items:
        cid = st["class_id"]
        out = {"n_pool": cent[cid]["size"] if cid in cent else len(pool.get(cid, {}))}
        s_cen = s_near = s_zs = 0.0
        emb = st.get("emb")
        if emb is not None and cid in cent:
            own = centroid_for(cid, st["id"])
            d = 1 - float(emb @ own)
            z = (d - cent[cid]["med"]) / cent[cid]["mad"]
            s_cen = _sig((z - CENTROID_Z) * 1.5)
            others = {c: float(emb @ cent[c]["cen"]) for c in cent if c != cid}
            if others:
                oc = max(others, key=others.get)
                gap = others[oc] - float(emb @ own)  # > 0: closer to another class's centroid
                s_near = _sig(gap / 0.01)
                out.update(nearest_other=oc, centroid_gap=round(gap, 4))
            out.update(dist=round(d, 4), z=round(z, 2))
        pz = st.get("p_class")
        if pz is not None:
            cats = st["class_cats"]
            p_own = float(pz[cats.index(cid)]) if cid in cats else 0.0
            j = int(np.argmax(pz))
            best_other = max(float(pz[i]) for i in range(len(cats)) if cats[i] != cid)
            # 0.5 = another class or lookalike model is as likely as the labelled class
            s_zs = _sig((best_other / (best_other + p_own + 1e-9) - 0.5) * 10)
            out.update(p_own=round(p_own, 3), zs_top=cats[j], zs_top_p=round(float(pz[j]), 3))
        score = 1 - (1 - s_cen) * (1 - s_zs) * (1 - 0.5 * s_near)
        out.update(s_cen=round(s_cen, 3), s_zs=round(s_zs, 3), s_near=round(s_near, 3))
        st["class_outlier"] = round(float(score), 3)
        st["class_dbg"] = out
        st["class_flag"] = score >= 0.5


# --- main -------------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--classes", help="comma-separated class ids (default: all)")
    ap.add_argument("--force", action="store_true", help="relabel records that already have labels")
    ap.add_argument("--batch", type=int, default=8, help="images per GPU batch for SAM 2 and SigLIP (default 8)")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu", help="cuda (default) or cpu")
    ap.add_argument("--no-orient", action="store_true", help="skip Orient Anything (SigLIP-only views)")
    ap.add_argument("--debug-out", type=Path, help="write per-image intermediate scores to this JSON file")
    args = ap.parse_args(argv)
    # the code below indexes view and colour vectors by these orders
    assert list(P.VIEW) == common.VIEWS == [v for _, _, v in VIEW_BINS]
    assert list(P.COLOUR) == label_colour.CODES and set(label_colour.CODES) == set(common.COLOURS)
    import transformers

    transformers.logging.set_verbosity_error()  # e.g. "sam2_video checkpoint into Sam2Model" is expected
    transformers.logging.disable_progress_bar()

    classes = common.load_classes()
    known = [c["id"] for c in classes]
    sel = known
    if args.classes:
        sel = [c.strip() for c in args.classes.split(",") if c.strip()]
        bad = [c for c in sel if c not in known]
        if bad:
            ap.error(f"unknown class ids: {', '.join(bad)} (known: {', '.join(known)})")
    manifest = common.load_manifest()
    todo = []
    for rid, rec in manifest.items():
        if rec.get("class_id") not in sel or not rec.get("raw"):
            continue
        if rec.get("labels") and not args.force:
            continue
        path = common.data_path(rec["raw"]["path"])
        if not path.exists():
            print(f"warning: {rid}: raw file missing: {path}", file=sys.stderr)
            continue
        todo.append({"id": rid, "class_id": rec["class_id"], "path": path})
    print(f"labelling {len(todo)} image(s) in {len(sel)} class(es) on {args.device}")
    if not todo:
        return 0
    dev, bs = args.device, args.batch
    if dev.startswith("cuda"):
        torch.cuda.reset_peak_memory_stats()
    timings: dict[str, float] = {}

    def loader(st):
        return load_work_image(st["path"])

    def safe_loader(st):
        try:
            return load_work_image(st["path"])
        except Exception as e:  # unreadable or truncated file: skip it, keep labelling the rest
            st["error"] = f"{type(e).__name__}: {e}"
            return None

    # Phase A: detect cars
    t0 = time.time()
    det = Detector(dev)
    for chunk, loaded in batches(todo, min(bs, DET_BATCH), safe_loader):
        ok = [(st, x) for st, x in zip(chunk, loaded) if x is not None]
        if not ok:
            continue
        res = det.detect([x[0] for _, x in ok])
        for (st, (im, s, raw_size)), r in zip(ok, res):
            st["scale"], st["raw_size"], st["work_size"] = s, raw_size, im.size
            st["det"] = choose_main(r["boxes"], r["scores"], *im.size)
            st["det_all"] = [[round(float(v), 1) for v in b] + [round(float(sc), 3)]
                             for b, sc in zip(r["boxes"][:8], r["scores"][:8])]
    det.close()
    del det
    timings["detect"] = time.time() - t0
    for st in todo:
        if "error" in st:
            print(f"warning: {st['id']}: cannot read {st['path']} ({st['error']}); not labelled", file=sys.stderr)
    todo = [st for st in todo if "error" not in st]
    if not todo:
        return 1

    # Phase B: SAM 2 mask -> colour pixels, border contact, Orient Anything input
    t0 = time.time()
    seg = Segmenter(dev)
    with_car = [st for st in todo if st["det"]["main"] is not None]
    from label_orient import OrientAnything
    for chunk, loaded in batches(with_car, bs, loader):
        crops, boxes, regions = [], [], []
        for st, (im, _, _) in zip(chunk, loaded):
            reg = crop_region(st["det"]["main"], *im.size)
            x1, y1 = reg[0], reg[1]
            b = st["det"]["main"]
            crops.append(im.crop(reg))
            boxes.append([b[0] - x1, b[1] - y1, b[2] - x1, b[3] - y1])
            regions.append(reg)
        masks = seg.segment(crops, boxes)
        for st, (im, _, _), crop, box, reg, (mask, iou) in zip(chunk, loaded, crops, boxes, regions, masks):
            bx = [int(round(v)) for v in box]
            bmask = np.zeros_like(mask)
            bmask[bx[1]:bx[3], bx[0]:bx[2]] = True
            fill = float((mask & bmask).sum() / max(1, bmask.sum()))
            st["mask_iou"], st["mask_fill"] = round(iou, 3), round(fill, 3)
            if iou < 0.6 or fill < 0.25 or fill > 0.98:
                st["mask_poor"] = True
                # fall back to an ellipse inside the box: mostly body, little background
                yy, xx = np.ogrid[:mask.shape[0], :mask.shape[1]]
                cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                rx, ry = max(1, (box[2] - box[0]) / 2), max(1, (box[3] - box[1]) / 2)
                mask = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1
            else:
                mask = mask & bmask
            st["border"] = border_contact(mask, reg, *im.size)
            crop_arr = np.asarray(crop)
            st["colour_rule"] = label_colour.analyse(crop_arr, mask)
            st["greyscale"] = label_colour.chroma_p99(crop_arr) < GREYSCALE_CHROMA
            # the car cut out on white, square: input for Orient Anything and the class embedding
            cut = OrientAnything.prepare(crop, mask, box)
            cut.thumbnail((CUTOUT_SIZE, CUTOUT_SIZE), Image.BILINEAR)
            buf = io.BytesIO()
            cut.save(buf, "JPEG", quality=92)
            st["cutout"] = buf.getvalue()
    seg.close()
    del seg
    timings["segment+colour"] = time.time() - t0

    t0 = time.time()
    if not args.no_orient and with_car:
        try:
            oa = OrientAnything(dev)
            for i in range(0, len(with_car), 16):
                part = with_car[i:i + 16]
                for st, r in zip(part, oa.predict([_cutout(st) for st in part])):
                    st["azimuth"], st["polar"], st["orient_conf"] = r["azimuth"], r["polar"], r["orient_conf"]
                    st["p_view_oa"] = oa_view_probs(r["az_probs"])
            oa.close()
            del oa
        except Exception as e:  # a broken download must not stop the other labels
            print(f"warning: Orient Anything failed ({e}); views from SigLIP only", file=sys.stderr)
    timings["orient"] = time.time() - t0

    # Phase C: SigLIP 2 zero-shot + embeddings
    t0 = time.time()
    sig = SigLIP(dev)
    scene_g = PromptGroup(sig, P.SCENE, "lme")
    view_g = PromptGroup(sig, P.VIEW, "mean")
    colour_g = PromptGroup(sig, P.colour_prompts(), "lme")
    class_g = PromptGroup(sig, P.class_prompts(classes), "lme")

    def sig_loader(st):
        im, s, raw_size = load_work_image(st["path"])
        crop = square_crop(im, st["det"]["main"]) if st["det"]["main"] is not None else im
        return im, crop, (_cutout(st) if "cutout" in st else crop)

    for chunk, loaded in batches(todo, bs, sig_loader):
        e_full = sig.embed_images([a for a, _, _ in loaded])
        e_crop = sig.embed_images([b for _, b, _ in loaded])
        e_cut = sig.embed_images([c for _, _, c in loaded])
        lg_scene = scene_g.logits(e_full)
        lg_scene_crop = scene_g.logits(e_crop)
        lg_view = view_g.logits(e_crop)
        lg_col = colour_g.logits(e_crop)
        lg_cls = class_g.logits(e_crop)
        for k, st in enumerate(chunk):
            # livery, toys and renders show on the car itself: take the crop where it is stronger
            ls = lg_scene[k].copy()
            for c in ("police", "toy", "render"):
                j = scene_g.cats.index(c)
                ls[j] = max(ls[j], lg_scene_crop[k][j])
            for c, prior in SCENE_PRIOR.items():
                ls[scene_g.cats.index(c)] += prior
            st["scene_cats"] = scene_g.cats
            st["scene_logits"] = ls
            st["p_scene"] = softmax(ls, T_SCENE)
            if st["det"]["main"] is not None:
                st["p_view_clip"] = softmax(lg_view[k], T_VIEW)
                st["p_colour_clip"] = softmax(lg_col[k], T_COLOUR)
            st["class_cats"] = class_g.cats
            st["p_class"] = softmax(lg_cls[k], T_CLASS)
            st["emb"] = e_cut[k].astype(np.float32)
            st.pop("cutout", None)
    sig.close()
    del sig
    timings["siglip"] = time.time() - t0
    vram = (torch.cuda.max_memory_allocated() / 1e9, torch.cuda.max_memory_reserved() / 1e9) \
        if dev.startswith("cuda") else (0.0, 0.0)

    # Decisions
    for st in todo:
        st["usable"], st["usable_score"], st["reject_reason"], st["flags_u"] = decide_usable(st)
    cache_file = CACHE_DIR / "siglip2-cutout-embeddings.npz"
    cache: dict[str, np.ndarray] = {}
    if cache_file.exists():
        z = np.load(cache_file)
        cache = {k: z[k].astype(np.float32) for k in z.files}
    class_outliers(todo, classes, cache, manifest)
    for st in todo:
        cache[st["id"]] = st["emb"]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache_file, **{k: v.astype(np.float16) for k, v in cache.items()})

    debug = {}
    for st in todo:
        view, view_conf, az, f_view = decide_view(st)
        colour, colour_conf, alts, f_col = decide_colour(st)
        flags = list(st["flags_u"])
        if st.get("mask_poor"):
            flags.append("mask_poor")
        flags += f_view + f_col
        if st["class_flag"] and st["usable"]:
            flags.append("class_outlier")
        box = st["det"]["main"]
        car_box = None
        if box is not None:
            s = st["scale"]
            W, H = st["raw_size"]
            car_box = [int(np.clip(round(box[0] / s), 0, W)), int(np.clip(round(box[1] / s), 0, H)),
                       int(np.clip(round(box[2] / s), 0, W)), int(np.clip(round(box[3] / s), 0, H))]
        manifest[st["id"]]["labels"] = {
            "usable": bool(st["usable"]),
            "usable_score": st["usable_score"],
            "reject_reason": None if st["usable"] else st["reject_reason"],
            "car_box": car_box,
            "view": view,
            "view_conf": view_conf,
            "azimuth_deg": az,
            "colour": colour,
            "colour_conf": colour_conf,
            "colour_alternatives": alts,
            "class_outlier": st["class_outlier"],
            "flags": list(dict.fromkeys(flags)),
        }
        raw = manifest[st["id"]]["raw"]
        if (raw.get("width"), raw.get("height")) not in ((None, None), tuple(st["raw_size"])):
            print(f"warning: {st['id']}: manifest size {raw.get('width')}x{raw.get('height')} differs from the "
                  f"EXIF-oriented image {st['raw_size'][0]}x{st['raw_size'][1]}; car_box uses the oriented image",
                  file=sys.stderr)
        if args.debug_out:
            debug[st["id"]] = _debug_record(st)
    common.save_manifest(manifest)
    if args.debug_out:
        args.debug_out.write_text(json.dumps(debug, indent=1, ensure_ascii=False))

    total = sum(timings.values())
    print(f"\ndone: {len(todo)} image(s) in {total:.0f} s ({total / len(todo):.2f} s/image; "
          + ", ".join(f"{k} {v:.0f} s" for k, v in timings.items()) + f"); peak VRAM {vram[0]:.2f} GB allocated, {vram[1]:.2f} GB reserved")
    summarise(manifest, [st["id"] for st in todo], sel)
    return 0


def _debug_record(st: dict) -> dict:
    def r(x, n=3):
        return [round(float(v), n) for v in x]

    d = {"class_id": st["class_id"], "det": st["det"], "det_all": st["det_all"],
         "scene": dict(zip(st["scene_cats"], r(st["p_scene"]))),
         "scene_logits": dict(zip(st["scene_cats"], r(st["scene_logits"], 2))),
         "border": st.get("border"), "mask_iou": st.get("mask_iou"), "mask_fill": st.get("mask_fill"),
         "class": st.get("class_dbg"), "class_outlier": st.get("class_outlier")}
    if st.get("p_view_clip") is not None:
        d["view_clip"] = dict(zip(common.VIEWS, r(st["p_view_clip"])))
    if st.get("p_view_oa") is not None:
        d["view_oa"] = dict(zip(common.VIEWS, r(st["p_view_oa"])))
        d["azimuth"], d["polar"], d["orient_conf"] = st["azimuth"], st["polar"], round(st["orient_conf"], 3)
    if st.get("p_colour_clip") is not None:
        pc = st["p_colour_clip"]
        d["colour_clip"] = {label_colour.CODES[i]: round(float(pc[i]), 3) for i in np.argsort(-pc)[:4]}
    if st.get("colour_rule"):
        cr = st["colour_rule"]
        d["colour_rule"] = {label_colour.CODES[i]: round(float(cr["p"][i]), 3) for i in np.argsort(-cr["p"])[:4]}
        d["colour_clusters"] = cr["clusters"]
        d["colour_boundary"] = cr["boundary"]
    pz = st.get("p_class")
    if pz is not None:
        d["class_zs"] = {st["class_cats"][i]: round(float(pz[i]), 3) for i in np.argsort(-pz)[:4]}
    return d


def summarise(manifest: dict, ids: list[str], sel: list[str]) -> None:
    by_class: dict[str, list[dict]] = {c: [] for c in sel}
    for rid in ids:
        rec = manifest[rid]
        by_class.setdefault(rec["class_id"], []).append(rec["labels"])
    for c, labs in by_class.items():
        if not labs:
            continue
        usable = [lb for lb in labs if lb["usable"]]
        rej = Counter(lb["reject_reason"] for lb in labs if not lb["usable"])
        views = Counter(lb["view"] for lb in usable)
        cols = Counter(lb["colour"] for lb in usable)
        flagged = sum(1 for lb in labs if lb["flags"])
        fl = Counter(f for lb in labs for f in lb["flags"])
        print(f"\n{c}: {len(labs)} labelled, {len(usable)} usable, {flagged} flagged")
        if rej:
            print("  rejected: " + ", ".join(f"{k} {v}" for k, v in rej.most_common()))
        print("  views (usable): " + ", ".join(f"{v} {views.get(v, 0)}" for v in common.VIEWS))
        print("  colours (usable): " + (", ".join(f"{k} {v}" for k, v in cols.most_common()) or "-"))
        if fl:
            print("  flags: " + ", ".join(f"{k} {v}" for k, v in fl.most_common()))


if __name__ == "__main__":
    sys.exit(main())

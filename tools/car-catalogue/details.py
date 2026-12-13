"""Stage 4b: detail regions of the main car (headlight, taillight, wheel, grille).

    python details.py [--ids id1,id2] [--limit N] [--force] [--no-cache]
    python details.py --sheets [N] [--seed S] [--ids id1,id2]

For the quiz's Detail-Zoom mode, which starts zoomed in on a detail and zooms
out after each wrong answer. Runs after review, on every accepted record (the
only ones export.py can publish) that has a blurred image and a car box. Only
the BLURRED image is opened; it never leaves this machine.

Grounding DINO tiny (the model and loading code label.py uses for the car
box) runs on a crop around labels.car_box, upscaled when small: twice on the
whole car with two wordings of "headlight. taillight. wheel. grille. logo."
and, for three-quarter views, once more on the end that faces the camera,
larger, where it otherwise misses small dark headlights. Every box keeps a
score per phrase. The raw detections are cached in data/cache/details-raw.json,
keyed by everything that affects them, so re-running after a change to the
rules in details_rules.py takes seconds and no GPU. The rules keep boxes
inside the main car box that make sense for the view (review.view, else
labels.view, and labels.azimuth_deg), drop badges, fog lights, reflectors and
mirrors, remove duplicates and down-rank boxes on blurred plates.

Writes `details` on each processed record (see README.md). The review UI may
be writing the manifest at the same time, so the slow part runs first, the
manifest is reloaded right before saving and only the `details` key is set.
A record is redone when its blurred file, car box or RULES_VERSION changed,
or with --force.

--sheets writes contact sheets of the quiz's zoom-start crop (the first detail
padded by 35 %, at the image's aspect ratio, at least a quarter of its width)
for about N records (default 48) across views and classes, to
data/review/details/; each tile also shows the exported frame with all boxes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import common
import details_rules as dr
import export_images as ei
from label_models import DETECTOR as MODEL  # Grounding DINO tiny, as in label.py

RAW_CACHE = common.DATA / "cache" / "details-raw.json"
SHEETS_DIR = common.REVIEW / "details"

CROP_MARGIN = 0.06  # detector input: car_box plus this share of its size per side
MIN_LONG_SIDE = 1333  # smaller crops are upscaled (Lanczos, at most UPSCALE_MAX) to this long side
UPSCALE_MAX = 3.0
DET_SIZE = {"shortest_edge": 800, "longest_edge": 1333}  # Grounding DINO input size (its default)
DET_FLOOR = 0.12  # candidates whose best phrase score is below this are not cached
DETECT_VERSION = 1  # bump when the detection changes, to invalidate the raw cache


def blurred_path(rec: dict) -> Path:
    """The record's blurred image; raises if the path points anywhere else (e.g. data/raw/)."""
    return ei.assert_blurred(common.data_path(rec["blur"]["path"]))


def wanted(rec: dict) -> bool:
    """Records export.py may publish: accepted, with a blurred image and a car box."""
    return ((rec.get("review") or {}).get("status") == "accepted"
            and bool((rec.get("blur") or {}).get("path"))
            and bool((rec.get("labels") or {}).get("car_box")))


def car_box_px(rec: dict, size: tuple[int, int]) -> list[float]:
    """labels.car_box (raw-image px) in blurred-image px, scaled like export_images.crop_rect does."""
    return dr.scale_box(rec["labels"]["car_box"], size, dr.raw_size(rec))


def detect_key(rec: dict, blur_sha: str) -> str:
    params = {"src": blur_sha, "car_box": rec["labels"]["car_box"], "raw_size": dr.raw_size(rec),
              "view": dr.view_of(rec), "azimuth": rec["labels"].get("azimuth_deg"),  # for the face region
              "model": MODEL, "face": dr.FACE_VERSION, "passes": dr.PASSES, "margin": CROP_MARGIN, "min_side": MIN_LONG_SIDE,
              "upscale": UPSCALE_MAX, "size": DET_SIZE, "floor": DET_FLOOR, "v": DETECT_VERSION}
    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()


# --- detector ---------------------------------------------------------------------------

class PartDetector:
    """Grounding DINO with several phrases in one prompt; returns a score per phrase for every box.

    Reuses label_models.Detector's loading code and model id. The stock
    post-processing gives each box only its best phrase; here each box keeps
    the max token probability within every phrase, so the rules can tell a
    headlight from a taillight by position when the model hesitates.
    """

    def __init__(self, device: str):
        import transformers

        from label_models import Detector

        transformers.logging.set_verbosity_error()
        transformers.logging.disable_progress_bar()
        self.det = Detector(device)
        self.det.proc.image_processor.size = dict(DET_SIZE)  # parts are small: the default size, not 640
        self.torch = __import__("torch")

    def run(self, im: Image.Image, phrases: list[str]) -> tuple[np.ndarray, np.ndarray]:
        """Boxes [N, 4] in `im` pixels and scores [N, len(phrases)] for all queries."""
        torch, det = self.torch, self.det
        prompt = ". ".join(phrases) + "."
        tok = det.proc.tokenizer(prompt, return_offsets_mapping=True)
        spans, pos = [], 0
        for ph in phrases:
            a = prompt.index(ph, pos)
            b = pos = a + len(ph)
            spans.append([i for i, (s, e) in enumerate(tok["offset_mapping"]) if a <= s < e <= b])
        with torch.inference_mode():
            inputs = det.proc(images=[im], text=[prompt], return_tensors="pt").to(det.device)
            inputs["pixel_values"] = inputs["pixel_values"].to(det.dtype)
            out = det.model(**inputs)
            prob = out.logits.float().sigmoid()[0]  # [queries, tokens]
            cx, cy, w, h = out.pred_boxes.float()[0].unbind(-1)
            W, H = im.size
            boxes = torch.stack([(cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H], -1)
            scores = torch.stack([prob[:, s].max(-1).values for s in spans], -1)
        return boxes.cpu().numpy(), scores.cpu().numpy()

    def close(self):
        self.det.close()


def _crop_for(im: Image.Image, region: list[float]) -> tuple[Image.Image, tuple[int, int, int, int], float]:
    """The region (blurred px) cut out and upscaled when small; returns (image, int rect, scale)."""
    W, H = im.size
    rect = (max(0, int(region[0])), max(0, int(region[1])),
            min(W, int(np.ceil(region[2]))), min(H, int(np.ceil(region[3]))))
    sub = im.crop(rect)
    s = min(UPSCALE_MAX, MIN_LONG_SIDE / max(sub.size))
    if s > 1.05:
        sub = sub.resize((round(sub.width * s), round(sub.height * s)), Image.LANCZOS)
    else:
        s = 1.0
    return sub, rect, s


def detect_one(pd: PartDetector, im: Image.Image, rec: dict) -> dict:
    """Candidates for one blurred image, in blurred-image px.

    Passes on the "car" region see the car box plus CROP_MARGIN; passes on the
    "face" region see the end of a three-quarter view that faces the camera,
    larger, because Grounding DINO misses small dark headlights at car scale.
    """
    W, H = im.size
    x1, y1, x2, y2 = cbox = car_box_px(rec, im.size)
    bw, bh = x2 - x1, y2 - y1
    regions = {"car": [x1 - CROP_MARGIN * bw, y1 - CROP_MARGIN * bh, x2 + CROP_MARGIN * bw, y2 + CROP_MARGIN * bh],
               "face": dr.face_region(rec, cbox)}
    cands, crops = [], {}
    for pname, (region, phrases) in dr.PASSES.items():
        if regions.get(region) is None:
            continue
        sub, rect, s = _crop_for(im, regions[region])
        crops[pname] = list(rect)
        boxes, scores = pd.run(sub, list(phrases))
        kinds = list(phrases.values())
        keep = np.where(scores.max(1) >= DET_FLOOR)[0]
        for i in keep:
            b = boxes[i] / s + np.array([rect[0], rect[1], rect[0], rect[1]])
            b = np.clip(b, [0, 0, 0, 0], [W, H, W, H])
            if b[2] - b[0] < 2 or b[3] - b[1] < 2:
                continue
            sc: dict[str, float] = {}
            for k, v in zip(kinds, scores[i]):
                sc[k] = max(sc.get(k, 0.0), round(float(v), 3))
            cands.append({"b": [round(float(v), 1) for v in b], "s": sc, "p": pname})
    return {"crops": crops, "cands": cands}


# --- stage ------------------------------------------------------------------------------

def load_raw_cache() -> dict:
    if RAW_CACHE.exists():
        return json.loads(RAW_CACHE.read_text(encoding="utf-8"))
    return {}


def save_raw_cache(cache: dict) -> None:
    RAW_CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = RAW_CACHE.with_name(f".{RAW_CACHE.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(cache, sort_keys=True), encoding="utf-8")
    os.replace(tmp, RAW_CACHE)


def is_current(rec: dict, blur_sha: str) -> bool:
    d = rec.get("details") or {}
    return (d.get("version") == dr.RULES_VERSION and d.get("blur_sha256") == blur_sha
            and d.get("car_box") == rec["labels"]["car_box"] and d.get("model") == MODEL)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ids", help="comma-separated record ids (default: every accepted record)")
    ap.add_argument("--limit", type=int, default=0, help="process at most N images (testing)")
    ap.add_argument("--force", action="store_true", help="redo records whose details are up to date")
    ap.add_argument("--no-cache", action="store_true", help="run the detector again even if its output is cached")
    ap.add_argument("--device", default=None, help="cuda (default if available) or cpu")
    ap.add_argument("--sheets", type=int, nargs="?", const=48, default=None,
                    help="only write zoom-start contact sheets for about N records (default 48)")
    ap.add_argument("--seed", type=int, default=1, help="sample seed for --sheets")
    args = ap.parse_args(argv)

    manifest = common.load_manifest()
    if args.sheets is not None:
        write_sheets(manifest, args.sheets, args.seed, args.ids)
        return 0

    if args.ids:
        ids = [i.strip() for i in args.ids.split(",") if i.strip()]
        unknown = [i for i in ids if i not in manifest]
        if unknown:
            ap.error(f"unknown record ids: {', '.join(unknown)}")
        bad = [i for i in ids if not (manifest[i].get("blur") or {}).get("path")
               or not (manifest[i].get("labels") or {}).get("car_box")]
        if bad:
            ap.error(f"no blurred image or car box: {', '.join(bad)}")
    else:
        ids = sorted(i for i, r in manifest.items() if wanted(r))

    todo = []
    for rid in ids:
        rec = manifest[rid]
        path = blurred_path(rec)
        if not path.is_file():
            print(f"warning: {rid}: blurred file missing: {path}", file=sys.stderr)
            continue
        sha = ei.file_sha256(path)
        if not args.force and is_current(rec, sha):
            continue
        todo.append((rid, path, sha))
    if args.limit:
        todo = todo[:args.limit]
    print(f"details for {len(todo)} of {len(ids)} record(s)")
    if not todo:
        return 0

    # 1. slow part: the detector, for every record without a matching cached result
    cache = {} if args.no_cache else load_raw_cache()
    keys = {rid: detect_key(manifest[rid], sha) for rid, _, sha in todo}
    need = [(rid, path) for rid, path, _ in todo if (cache.get(rid) or {}).get("key") != keys[rid]]
    t0 = time.time()
    if need:
        import torch

        device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")
        print(f"running {MODEL} on {len(need)} image(s) on {device}")
        pd = PartDetector(device)

        def load(item):
            im, _ = ei.load_srgb(item[1])  # asserts the path is under data/blurred/
            return im

        with ThreadPoolExecutor(4) as ex:
            for n, ((rid, _), im) in enumerate(zip(need, ex.map(load, need)), 1):
                res = detect_one(pd, im, manifest[rid])
                res.update(key=keys[rid], size=list(im.size))
                cache[rid] = res
                if n % 25 == 0 or n == len(need):
                    print(f"  {n}/{len(need)} ({(time.time() - t0) / n:.2f} s/image)")
                    save_raw_cache(cache)  # an interrupted run keeps what it has
        pd.close()
    save_raw_cache(cache)

    # 2. fast part: the rules
    results = {}
    for rid, _, sha in todo:
        rec, raw = manifest[rid], cache[rid]
        boxes = dr.select_boxes(raw["cands"], rec, tuple(raw["size"]))
        results[rid] = {
            "model": MODEL,
            "prompts": {p: f"{region}: " + ". ".join(ph) + "." for p, (region, ph) in dr.PASSES.items()
                        if p in dr.USE_PASSES},
            "version": dr.RULES_VERSION,
            "blur_sha256": sha,
            "car_box": rec["labels"]["car_box"],
            "boxes": boxes,
        }

    # 3. save: reload the manifest (the review UI may have written it meanwhile), set only `details`
    fresh = common.load_manifest()
    written, changed = 0, []
    for rid, det in results.items():
        rec = fresh.get(rid)
        if rec is None:
            continue
        # inputs changed while we ran (e.g. the view corrected in review): leave it for the next run
        if (rec.get("labels") or {}).get("car_box") != det["car_box"] or dr.view_of(rec) != dr.view_of(manifest[rid]):
            changed.append(rid)
            continue
        rec["details"] = det
        written += 1
    common.save_manifest(fresh)
    if changed:
        print(f"warning: {len(changed)} record(s) changed during the run, not written; run again: "
              + ", ".join(changed), file=sys.stderr)
    print(f"wrote details for {written} record(s) in {time.time() - t0:.0f} s")
    summarise(fresh, [r for r in results if r not in changed and r in fresh])
    return 0


def summarise(manifest: dict, ids: list[str]) -> None:
    """Per view: how many records got a usable box of each kind, and the export's zoom-start kind."""
    from collections import Counter

    per_view: dict[str, Counter] = {}
    first: dict[str, Counter] = {}
    for rid in ids:
        rec = manifest[rid]
        view = dr.view_of(rec)
        c = per_view.setdefault(view, Counter())
        c["records"] += 1
        for k in {b["kind"] for b in rec["details"]["boxes"]}:
            c[k] += 1
        sel = dr.export_order(rec["details"]["boxes"], view)
        f = first.setdefault(view, Counter())
        f[f"{sel[0]['kind']}" if sel else "heuristic"] += 1
    print(f"\n{'view':<8} {'records':>7} " + " ".join(f"{k:>9}" for k in dr.KINDS) + "   zoom start (detected kind / heuristic)")
    for view in common.VIEWS:
        if view not in per_view:
            continue
        c = per_view[view]
        print(f"{view:<8} {c['records']:>7} " + " ".join(f"{c[k]:>9}" for k in dr.KINDS)
              + "   " + ", ".join(f"{k} {n}" for k, n in first[view].most_common()))


# --- contact sheets ---------------------------------------------------------------------

def _sample(manifest: dict, n: int, seed: int) -> list[str]:
    """About n accepted records with details, spread over views first and classes second."""
    rng = random.Random(seed)
    pool: dict[str, dict[str, list[str]]] = {}
    for rid, rec in sorted(manifest.items()):
        if wanted(rec) and rec.get("details"):
            pool.setdefault(dr.view_of(rec), {}).setdefault(rec["review"]["class_id"], []).append(rid)
    for classes in pool.values():
        for lst in classes.values():
            rng.shuffle(lst)
    views = [v for v in common.VIEWS if v in pool]
    total = sum(len(lst) for c in pool.values() for lst in c.values())
    # every view gets at least min(6, all) images; the rest in proportion to its size
    quota = {}
    for v in views:
        size = sum(len(lst) for lst in pool[v].values())
        quota[v] = min(size, max(6, round(n * size / total)))
    out = []
    for v in views:
        classes = pool[v]
        picked: list[str] = []
        while len(picked) < quota[v]:
            for cid in sorted(classes, key=lambda c: rng.random()):
                if classes[cid] and len(picked) < quota[v]:
                    picked.append(classes[cid].pop())
        out += picked
    return out


def write_sheets(manifest: dict, n: int, seed: int, ids: str | None = None, out_dir: Path = SHEETS_DIR,
                 per_sheet: int = 12) -> list[Path]:
    """Zoom-start crop (what the quiz shows first) next to the exported frame with all boxes."""
    import export  # crop geometry exactly as the export uses it

    sel = [i.strip() for i in ids.split(",")] if ids else _sample(manifest, n, seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    font = ImageFont.load_default(13)
    colours = {"headlight": (255, 214, 0), "taillight": (255, 40, 40), "wheel": (0, 190, 255), "grille": (60, 230, 60)}
    tiles = []
    for rid in sel:
        rec = manifest[rid]
        im, rotated = ei.load_srgb(blurred_path(rec))
        rect = export.crop_geometry(rec, True, ei.CROP_MARGIN, im.size, rotated)
        frame = im.crop(rect)
        fields = dr.export_fields(rec, rect, im.size)
        fw, fh = frame.size
        zx1, zy1, zx2, zy2 = dr.zoom_start(fields["details"][0]["box"])
        zoom = frame.crop((round(zx1 * fw), round(zy1 * fh), round(zx2 * fw), round(zy2 * fh)))
        zoom = zoom.resize((360, round(360 * zoom.height / zoom.width)), Image.LANCZOS)
        thumb = frame.copy()
        thumb.thumbnail((360, 360))
        tw, th = thumb.size
        d = ImageDraw.Draw(thumb)
        cb = fields["car_box"]
        d.rectangle([cb[0] * tw, cb[1] * th, cb[2] * tw, cb[3] * th], outline=(255, 255, 255), width=1)
        for j, det in enumerate(fields["details"]):
            b = det["box"]
            d.rectangle([b[0] * tw, b[1] * th, b[2] * tw, b[3] * th], outline=colours[det["kind"]],
                        width=3 if j == 0 else 1)
        d.rectangle([zx1 * tw, zy1 * th, zx2 * tw, zy2 * th], outline=(255, 0, 255), width=1)
        first = fields["details"][0]
        cap = (f"{rid} {rec['review']['class_id']} {dr.view_of(rec)} az={rec['labels'].get('azimuth_deg')}\n"
               f"1st: {first['kind']} {first['source']} {first['score']:.2f}  | "
               + " ".join(f"{x['kind'][:4]}{x['score']:.2f}" for x in fields["details"][1:]))
        tiles.append((zoom, thumb, cap))
    paths = []
    for s in range(0, len(tiles), per_sheet):
        chunk = tiles[s:s + per_sheet]
        cols = 2
        cell_w, cell_h = 360 * 2 + 12, max(max(z.height, t.height) for z, t, _ in chunk) + 36
        rows = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (24, 24, 24))
        d = ImageDraw.Draw(sheet)
        for i, (zoom, thumb, cap) in enumerate(chunk):
            x, y = (i % cols) * cell_w, (i // cols) * cell_h
            sheet.paste(zoom, (x + 2, y + 34))
            sheet.paste(thumb, (x + 366, y + 34))
            d.text((x + 4, y + 2), cap, fill=(230, 230, 230), font=font)
        p = out_dir / f"zoom-start-{s // per_sheet + 1:02d}.jpg"
        sheet.save(p, quality=85)
        paths.append(p)
    print(f"wrote {len(paths)} sheet(s) for {len(tiles)} record(s): " + ", ".join(str(p) for p in paths))
    return paths


if __name__ == "__main__":
    sys.exit(main())

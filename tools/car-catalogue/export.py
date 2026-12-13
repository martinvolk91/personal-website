"""Stage 5: export the reviewed catalogue for the quiz web app.

    python export.py [--no-crop] [--margin 0.12]

Exports every record whose review is accepted with blur_ok true, from the
BLURRED image only, into data/export/:

    img/<sha256-prefix>-<width>.avif|webp   content-addressed, immutable
    catalogue.json                          what the quiz loads
    credits.html                            attribution for every image

Re-running with the same inputs rewrites nothing; files no catalogue entry
references any more are removed. Encoded renditions are remembered in
data/cache/export.json (outside export/, so it is never published), with the
crop rect, so the car box and the detail-zoom regions from details.py (see
details_rules.export_fields) can be mapped onto the exported frame without
re-encoding anything.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import common
import details_rules as dr
import export_credits
import export_images as ei

IMG_DIR = common.EXPORT / "img"
CATALOGUE = common.EXPORT / "catalogue.json"
CREDITS = common.EXPORT / "credits.html"
CACHE = common.DATA / "cache" / "export.json"

SCHEMA_VERSION = 1
SCHEMA_NOTE = (
    "car-catalogue v1. Paths are relative to this file. Every image is a reviewed, blurred photo; "
    "files.<format>.<width> maps each rendition width in px (no upscaling, so the largest can be "
    "below 1280) to its file; width/height are the largest rendition's size. Image files are "
    "content-addressed and never change, so they can be cached forever; content_hash changes "
    "whenever anything in this file does. view is one of views, colour a key of colours "
    "(Austrian registration colour codes). credit must be shown with the image or on credits.html. "
    "Boxes are [x1, y1, x2, y2] as fractions (0..1) of the image's width and height, the same for "
    "every rendition. car_box is the main car. details are zoom regions for a detail-zoom mode, best "
    "zoom start first, 1 to 4 entries: kind is headlight, taillight, wheel or grille; score is the "
    "detector's confidence after plausibility checks (0..1); source is detector, or heuristic for a "
    "guess from view and car_box when nothing usable was detected (score 0)."
)
# Licences that allow modified copies with attribution. NC/ND and anything unknown is skipped.
# UK-style plates ("MJ15 YFH") in Commons file names: export warns, so a
# cleaned source.credit_title can be set before anything is published.
PLATE_IN_TITLE = re.compile(r"\b[A-Z]{2}[0-9]{2} ?[A-Z]{3}\b")
LICENSE_OK = re.compile(r"^(cc[ -]by(-sa)?[ -]\d\.\d\b.*|cc0\b.*|public domain|pd\b.*)$", re.I)
LICENSE_BAD = re.compile(r"\b(nc|nd)\b", re.I)


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def select(manifest: dict, classes: dict) -> tuple[list[dict], list[str]]:
    """Exportable records, plus why other accepted records were skipped.

    Raises ExportSafetyError if any exportable record points outside data/blurred/.
    """
    chosen, skipped = [], []
    for rec_id in sorted(manifest):
        rec = manifest[rec_id]
        review = rec.get("review") or {}
        if review.get("status") != "accepted":
            continue
        if review.get("blur_ok") is not True:
            skipped.append(f"{rec_id}: accepted but blur_ok is not true")
            continue
        blur_rel = (rec.get("blur") or {}).get("path")
        if not blur_rel:
            skipped.append(f"{rec_id}: no blurred image")
            continue
        src = ei.assert_blurred(common.data_path(blur_rel))  # never export raw
        source = rec.get("source") or {}
        problems = []
        if not src.is_file():
            problems.append(f"missing {blur_rel}")
        elif review.get("blur_sha256") != ei.file_sha256(src):
            # Re-blurred (or never fingerprinted) after the person accepted it:
            # what would be exported is not what was reviewed.
            problems.append("blurred image changed since review; review it again")
        if review.get("class_id") not in classes:
            problems.append(f"unknown class {review.get('class_id')!r}")
        if review.get("view") not in common.VIEWS:
            problems.append(f"bad view {review.get('view')!r}")
        if review.get("colour") not in common.COLOURS:
            problems.append(f"bad colour {review.get('colour')!r}")
        for key in ("author", "license", "page_url"):
            if not (source.get(key) or "").strip():
                problems.append(f"no source.{key}")
        lic = (source.get("license") or "").strip()
        if lic and (not LICENSE_OK.match(lic) or LICENSE_BAD.search(lic)):
            problems.append(f"licence {lic!r} not allowed")
        if problems:
            skipped.append(f"{rec_id}: " + ", ".join(problems))
            continue
        chosen.append(rec)
    return chosen, skipped


def crop_geometry(rec: dict, crop: bool, margin: float, size: tuple[int, int], rotated: bool = False,
                  warn: bool = False) -> tuple[int, int, int, int]:
    """The rect build() cuts from the blurred image (as load_srgb returns it), in its px.

    The whole image when it is not cropped. Deterministic, so cached builds get
    the same rect as fresh ones.
    """
    rect = None
    if crop and rotated:
        if warn:
            print(f"WARNING {rec['id']}: blurred image has an EXIF rotation, not cropping", file=sys.stderr)
    elif crop:
        raw = rec.get("raw") or {}
        rect = ei.crop_rect((rec.get("labels") or {}).get("car_box"), size,
                            [raw.get("width"), raw.get("height")], margin)
    return tuple(rect) if rect else (0, 0, size[0], size[1])


def build(rec: dict, crop: bool, margin: float, cache: dict, stats: dict) -> tuple[str, dict]:
    """Encode (or reuse) the renditions of one record; returns (cache key, entry).

    The entry also holds the crop rect and the blurred image's size, which
    export_fields needs to map boxes onto the exported frame.
    """
    src = ei.assert_blurred(common.data_path(rec["blur"]["path"]))
    labels = rec.get("labels") or {}
    raw = rec.get("raw") or {}
    params = {
        "src": ei.file_sha256(src), "crop": crop, "margin": margin,
        "car_box": labels.get("car_box") if crop else None,
        "raw_size": [raw.get("width"), raw.get("height")],
        "widths": ei.WIDTHS, "avif": ei.AVIF_QUALITY, "webp": ei.WEBP_QUALITY, "v": ei.PROCESS_VERSION,
    }
    key = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()
    hit = cache.get(key)
    if hit and all((common.EXPORT / f).is_file() for fmt in hit["files"].values() for f in fmt.values()):
        stats["cached"] += 1
        if "rect" not in hit:  # cached before the rect was stored: recompute it from the header
            size, rotated = ei.source_info(src)
            hit["rect"] = list(crop_geometry(rec, crop, margin, size, rotated))
            hit["source_size"] = list(size)
        return key, hit

    im, rotated = ei.load_srgb(src)
    source_width = im.width
    source_size = im.size
    rect = crop_geometry(rec, crop, margin, im.size, rotated, warn=True)
    cropped = rect != (0, 0, im.width, im.height)
    if cropped:
        im = im.crop(rect)
    rends = ei.renditions(im)
    files: dict[str, dict[str, str]] = {fmt: {} for fmt in ei.FORMATS}
    for r in rends:
        for fmt in ei.FORMATS:
            data = ei.encode(r, fmt)
            rel = f"img/{ei.content_name(data, r.width, fmt)}"
            if not (common.EXPORT / rel).is_file():
                write_atomic(common.EXPORT / rel, data)
            files[fmt][str(r.width)] = rel
    stats["encoded"] += 1
    entry = {"files": files, "width": rends[0].width, "height": rends[0].height,
             "cropped": cropped, "downscaled": rends[-1].width < source_width,
             "rect": list(rect), "source_size": list(source_size)}
    cache[key] = entry
    return key, entry


def check_geometry(rec_id: str, built: dict) -> None:
    """The stored rect must give exactly the largest rendition's size, or boxes would be misplaced."""
    l, t, r, b = built["rect"]
    w = min(max(ei.WIDTHS), r - l)
    h = b - t if w == r - l else max(1, round((b - t) * w / (r - l)))
    sw, sh = built["source_size"]
    if (w, h) != (built["width"], built["height"]) or not (0 <= l < r <= sw and 0 <= t < b <= sh):
        raise RuntimeError(f"{rec_id}: crop rect {built['rect']} of {sw}x{sh} does not match the "
                           f"{built['width']}x{built['height']} rendition; delete {CACHE} and re-run")


def modifications(rec: dict, built: dict) -> str:
    """German description of what was changed, for the licence attribution."""
    blur = rec.get("blur") or {}
    parts = []
    if built["downscaled"]:
        parts.append("verkleinert")
    if built["cropped"]:
        parts.append("zugeschnitten")
    hidden = [name for name, key in (("Kennzeichen", "plates"), ("Gesichter", "faces")) if blur.get(key)]
    if hidden:
        parts.append(" und ".join(hidden) + " unkenntlich gemacht")
    return ", ".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser(description="Export the reviewed catalogue for the quiz web app.")
    ap.add_argument("--no-crop", dest="crop", action="store_false", help="do not crop to labels.car_box")
    ap.add_argument("--margin", type=float, default=ei.CROP_MARGIN,
                    help=f"crop margin per side as a fraction of the car box (default {ei.CROP_MARGIN}, min 0.1)")
    args = ap.parse_args()
    if args.margin < 0.1:
        sys.exit("--margin must be at least 0.1")

    classes = {c["id"]: c for c in common.load_classes()}
    manifest = common.load_manifest()
    try:
        chosen, skipped = select(manifest, classes)
    except ei.ExportSafetyError as exc:
        sys.exit(f"ABORTED, nothing written: {exc}")

    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    used_cache: dict[str, dict] = {}
    stats = {"encoded": 0, "cached": 0}
    detail_stats: Counter = Counter()
    no_details = [r["id"] for r in chosen if not dr.details_current(r)]
    if no_details:
        print(f"WARNING {len(no_details)} record(s) have no up-to-date details (run details.py), "
              f"so they get a heuristic zoom box: {', '.join(no_details[:10])}"
              + (" ..." if len(no_details) > 10 else ""), file=sys.stderr)
    images = []
    class_order = list(classes)
    for rec in chosen:
        review = rec["review"]
        key, built = build(rec, args.crop, args.margin, cache, stats)
        used_cache[key] = built
        check_geometry(rec["id"], built)
        zoom = dr.export_fields(rec if dr.details_current(rec) else {**rec, "details": None},
                                built["rect"], built["source_size"])
        for d in zoom["details"]:
            detail_stats[(review["view"], d["kind"], d["source"])] += 1
        source = rec["source"]
        title, source_url = source.get("title"), source["page_url"]
        if source.get("credit_title"):
            # The Commons file name contains something we must not publish (e.g. a
            # licence plate): show the cleaned title and link to the file page by
            # its page id, so the file name doesn't appear in the link either.
            title = source["credit_title"]
            source_url = f"https://commons.wikimedia.org/w/index.php?curid={rec['id'].removeprefix('commons-')}"
        elif PLATE_IN_TITLE.search(title or ""):
            print(f"WARNING {rec['id']}: title may contain a licence plate ({title!r}); "
                  "set source.credit_title to publish a cleaned title", file=sys.stderr)
        images.append({
            "id": rec["id"], "class_id": review["class_id"], "view": review["view"], "colour": review["colour"],
            "width": built["width"], "height": built["height"],
            # fixed order (format, then width descending), whether fresh or from the cache
            "files": {fmt: {w: built["files"][fmt][w] for w in sorted(built["files"][fmt], key=int, reverse=True)}
                      for fmt in ei.FORMATS},
            "car_box": zoom["car_box"],
            "details": zoom["details"],
            "credit": {
                "title": title,
                "author": source["author"].strip(),
                "license": source["license"].strip(),
                "license_url": source.get("license_url"),
                "source_url": source_url,
                "modifications": modifications(rec, built),
            },
        })
    images.sort(key=lambda i: (class_order.index(i["class_id"]), common.VIEWS.index(i["view"]), i["id"]))

    body = {
        "classes": [{k: c.get(k) for k in ("id", "make", "model", "generation", "years", "aliases")}
                    for c in classes.values()],
        "colours": dict(common.COLOURS),
        "views": list(common.VIEWS),
        "images": images,
    }
    content_hash = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    old = json.loads(CATALOGUE.read_text(encoding="utf-8")) if CATALOGUE.exists() else {}
    generated_at = (old.get("generated_at") if old.get("content_hash") == content_hash
                    else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    catalogue = {"version": SCHEMA_VERSION, "generated_at": generated_at, "content_hash": content_hash,
                 "schema": SCHEMA_NOTE, **body}

    # images are all on disk now; write the files that reference them
    outputs = {
        CATALOGUE: (json.dumps(catalogue, ensure_ascii=False, indent=1) + "\n").encode(),
        CREDITS: export_credits.render(catalogue).encode(),
    }
    for path, data in outputs.items():
        if not path.exists() or path.read_bytes() != data:
            write_atomic(path, data)
    write_atomic(CACHE, json.dumps(used_cache, sort_keys=True, indent=1).encode())

    referenced = {f for img in images for fmt in img["files"].values() for f in fmt.values()}
    removed = 0
    if IMG_DIR.exists():
        for path in sorted(IMG_DIR.iterdir()):
            if f"img/{path.name}" not in referenced and path.is_file():
                path.unlink()
                removed += 1

    # summary
    print(f"exported {len(images)} images to {common.EXPORT} "
          f"({stats['encoded']} encoded, {stats['cached']} unchanged), removed {removed} stale files")
    w = max([len(c) for c in classes] + [5])
    print(f"\n{'class':<{w}} " + " ".join(f"{v:>7}" for v in common.VIEWS) + "   total")
    for cid in classes:
        row = [sum(1 for i in images if i["class_id"] == cid and i["view"] == v) for v in common.VIEWS]
        print(f"{cid:<{w}} " + " ".join(f"{n:>7}" for n in row) + f"   {sum(row):>5}")
    print()
    for fmt in ei.FORMATS:
        paths = [common.EXPORT / f for img in images for f in img["files"][fmt].values()]
        size = sum(p.stat().st_size for p in paths)
        print(f"{fmt:<5} {len(paths):>5} files {size / 1e6:>8.2f} MB")
    print("\ndetails (zoom regions) per view: kind detected/heuristic, all entries and [first entries]")
    for view in common.VIEWS:
        imgs = [i for i in images if i["view"] == view]
        if not imgs:
            continue
        firsts = Counter((i["details"][0]["kind"], i["details"][0]["source"]) for i in imgs)
        parts = []
        for kind in dr.KINDS:
            det, heu = detail_stats[(view, kind, "detector")], detail_stats[(view, kind, "heuristic")]
            if det or heu:
                parts.append(f"{kind} {det}/{heu} [{firsts[(kind, 'detector')]}/{firsts[(kind, 'heuristic')]}]")
        print(f"  {view:<8} {len(imgs):>4} images: " + ", ".join(parts))
    if skipped:
        print(f"\nskipped {len(skipped)} accepted records:")
        for line in skipped:
            print("  " + line)


if __name__ == "__main__":
    main()

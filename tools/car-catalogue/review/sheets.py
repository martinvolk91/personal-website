"""Contact sheets for reviewing by eye (stage 4): python review/sheets.py

Writes data/review/sheets/<class_id>-NN.jpg, grids of the BLURRED images with
a large caption per tile (short index, id, view, colour code with its English
name, flags), and next to
each a <class_id>-NN.json index mapping the short index to the record id.
Decisions written against these indexes are applied with review/apply.py.

By default only pending records are included; regenerating a class replaces
all of its old sheets, so decisions must refer to the latest sheets.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from datetime import datetime, timezone

import reviewlib as rl
from reviewlib import common

from PIL import Image, ImageDraw, ImageFont, ImageOps

TILE_W, TILE_H = 480, 320  # image area per tile
CAPTION_H = 140
PAD = 14
HEADER_H = 64
BG = (245, 245, 245)
COLOUR_RGB = {"WEI": (250, 250, 248), "GEL": (226, 194, 90), "ORA": (239, 138, 36), "ROT": (198, 40, 40),
              "VIO": (123, 63, 160), "BLA": (36, 86, 180), "GRU": (46, 125, 50), "GRA": (158, 162, 168),
              "BRA": (122, 74, 38), "SCH": (21, 21, 21), "BUN": None}
STATUS_RGB = {"accepted": (46, 125, 50), "rejected": (183, 28, 28)}
FONT_DIR = "/usr/share/fonts/truetype/dejavu/"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    try:
        return ImageFont.truetype(FONT_DIR + name, size)
    except OSError:
        return ImageFont.load_default(size)


F_INDEX, F_ID, F_LABEL, F_FLAGS, F_HEAD = font(54, True), font(25, True), font(30, True), font(23), font(34, True)
F_CNAME = font(22)


def fit_text(draw: ImageDraw.ImageDraw, text: str, fnt, width: int) -> str:
    if draw.textlength(text, font=fnt) <= width:
        return text
    while text and draw.textlength(text + "…", font=fnt) > width:
        text = text[:-1]
    return text + "…"


def tile(rec: dict, index: int, boxes: bool) -> Image.Image:
    review = rl.current(rec)
    labels = rec.get("labels") or {}
    out = Image.new("RGB", (TILE_W, TILE_H + CAPTION_H), "white")
    draw = ImageDraw.Draw(out)
    draw.rectangle([0, 0, TILE_W, TILE_H], fill=(30, 30, 30))
    rel = (rec.get("blur") or {}).get("path")
    src = common.data_path(rel) if rel else None
    if src and src.resolve().is_relative_to(common.BLURRED.resolve()) and src.is_file():
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            scale = min(TILE_W / im.width, TILE_H / im.height)
            size = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
            im = im.resize(size, Image.LANCZOS)
            ox, oy = (TILE_W - size[0]) // 2, (TILE_H - size[1]) // 2
            out.paste(im, (ox, oy))
            raw = rec.get("raw") or {}
            if boxes and raw.get("width"):
                k = size[0] / raw["width"]
                blur = rec.get("blur") or {}
                for b, colour in [(b, (0, 229, 255)) for b in blur.get("plates") or []] + \
                                 [(b, (255, 64, 129)) for b in blur.get("faces") or []]:
                    draw.rectangle([ox + b[0] * k, oy + b[1] * k, ox + b[2] * k, oy + b[3] * k],
                                   outline=colour, width=2)
    else:
        draw.text((TILE_W // 2, TILE_H // 2), "no blurred image", font=F_LABEL, fill=(255, 120, 120), anchor="mm")

    # big short index, top left
    label = str(index)
    w = draw.textlength(label, font=F_INDEX)
    draw.rounded_rectangle([0, 0, w + 26, 66], radius=8, fill=(0, 0, 0))
    draw.text((13, 33), label, font=F_INDEX, fill=(255, 255, 255), anchor="lm")
    if review["status"] in STATUS_RGB:
        text = {"accepted": "ACCEPTED", "rejected": "REJECTED"}[review["status"]]
        tw = draw.textlength(text, font=F_ID)
        draw.rectangle([TILE_W - tw - 16, 0, TILE_W, 36], fill=STATUS_RGB[review["status"]])
        draw.text((TILE_W - 8, 18), text, font=F_ID, fill="white", anchor="rm")

    # caption
    y = TILE_H + 6
    draw.text((8, y), fit_text(draw, rec["id"], F_ID, TILE_W - 16), font=F_ID, fill=(20, 20, 20))
    y += 34
    view = review["view"] or "?"
    view_txt = f"{view} {labels.get('view_conf', 0) or 0:.2f}" if labels.get("view_conf") is not None else view
    draw.text((8, y), view_txt, font=F_LABEL, fill=(20, 20, 20))
    x = 8 + draw.textlength(view_txt, font=F_LABEL) + 22
    colour = review["colour"]
    rgb = COLOUR_RGB.get(colour)
    swatch_x = x
    if colour in COLOUR_RGB:
        if rgb is None:  # multicolour
            for i, c in enumerate([(198, 40, 40), (226, 194, 90), (36, 86, 180)]):
                draw.rectangle([x + i * 10, y + 4, x + i * 10 + 10, y + 34], fill=c)
        else:
            draw.rectangle([x, y + 4, x + 30, y + 34], fill=rgb)
        draw.rectangle([x, y + 4, x + 30, y + 34], outline=(90, 90, 90), width=2)
        x += 40
    colour_txt = colour or "?"
    if labels.get("colour_conf") is not None:
        colour_txt += f" {labels['colour_conf']:.2f}"
    draw.text((x, y), colour_txt, font=F_LABEL, fill=(20, 20, 20))
    name = rl.COLOUR_NAMES.get(colour or "")
    if name:  # the English name under the code ("BLA" is blue, not black)
        draw.text((swatch_x, y + 37), fit_text(draw, name, F_CNAME, TILE_W - 8 - int(swatch_x)),
                  font=F_CNAME, fill=(90, 90, 90))
    y += 64
    flags = rl.flags(rec)
    extra = [] if review["class_id"] == rec.get("class_id") else [f"class→{review['class_id']}"]
    if review.get("note"):
        extra.append(review["note"])
    text = ", ".join(flags + extra) if flags or extra else "no flags"
    draw.text((8, y), fit_text(draw, text, F_FLAGS, TILE_W - 16), font=F_FLAGS,
              fill=(190, 20, 20) if flags else (110, 110, 110))
    return out


def sheet(name: str, title: str, recs: list[dict], cols: int, boxes: bool) -> Image.Image:
    rows = math.ceil(len(recs) / cols)
    tw, th = TILE_W, TILE_H + CAPTION_H
    img = Image.new("RGB", (PAD + cols * (tw + PAD), HEADER_H + rows * (th + PAD)), BG)
    draw = ImageDraw.Draw(img)
    draw.text((PAD, HEADER_H // 2), fit_text(draw, f"{name}  ·  {title}", F_HEAD, img.width - 2 * PAD),
              font=F_HEAD, fill=(0, 0, 0), anchor="lm")
    for i, rec in enumerate(recs):
        r, c = divmod(i, cols)
        img.paste(tile(rec, i + 1, boxes), (PAD + c * (tw + PAD), HEADER_H + r * (th + PAD)))
    return img


def main() -> None:
    ap = argparse.ArgumentParser(description="Write contact sheets of the blurred images for review.")
    ap.add_argument("--class", dest="classes", action="append", help="only this class (repeatable)")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="include accepted and rejected records too")
    group.add_argument("--flagged", action="store_true", help="only pending records with flags")
    ap.add_argument("--per-sheet", type=int, default=12)
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--boxes", action="store_true", help="outline the blur boxes")
    args = ap.parse_args()

    manifest = common.load_manifest()
    known = {c["id"]: c for c in rl.classes()}
    by_class: dict[str, list[dict]] = {}
    for rec in manifest.values():
        review = rl.current(rec)
        if not args.all and review["status"] != "pending":
            continue
        if args.flagged and not rl.flags(rec):
            continue
        by_class.setdefault(review["class_id"] or "unknown", []).append(rec)
    targets = args.classes or sorted(set(known) | set(by_class))
    rl.SHEETS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    total = 0
    for cid in targets:
        for old in rl.SHEETS.glob(f"{cid}-[0-9][0-9]*.*"):
            if old.suffix in (".jpg", ".json") and old.stem[len(cid) + 1:].isdigit():
                old.unlink()
        recs = sorted(by_class.get(cid, []), key=rl.sort_key)
        if not recs:
            continue
        cls = known.get(cid, {})
        chunks = [recs[i:i + args.per_sheet] for i in range(0, len(recs), args.per_sheet)]
        for n, chunk in enumerate(chunks, 1):
            name = f"{cid}-{n:02d}"
            title = (f"{cls.get('make', '')} {cls.get('model', '')} {cls.get('generation', '')}".strip()
                     or cid) + f"  ·  sheet {n}/{len(chunks)}  ·  {stamp[:16].replace('T', ' ')} UTC"
            img = sheet(name, title, chunk, args.cols, args.boxes)
            tmp = rl.SHEETS / f".{name}.jpg.tmp"
            img.save(tmp, "JPEG", quality=85)
            os.replace(tmp, rl.SHEETS / f"{name}.jpg")
            index = {
                "sheet": name, "class_id": cid, "generated_at": stamp,
                "ids": {str(i): rec["id"] for i, rec in enumerate(chunk, 1)},
                "tiles": [{"index": i, "id": rec["id"], **{k: rl.current(rec)[k] for k in
                           ("status", "view", "colour")}, "flags": rl.flags(rec)}
                          for i, rec in enumerate(chunk, 1)],
            }
            (rl.SHEETS / f"{name}.json").write_text(json.dumps(index, ensure_ascii=False, indent=1),
                                                     encoding="utf-8")
            total += len(chunk)
        print(f"{cid}: {len(recs)} images on {len(chunks)} sheets")
    print(f"{total} images; sheets in {rl.SHEETS}")


if __name__ == "__main__":
    main()

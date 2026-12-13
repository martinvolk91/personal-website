"""Image processing for export.py: safety check, sRGB, crop, resize, encode.

Only BLURRED images may be exported. assert_blurred() is the gate: it is
called once when records are selected and again right before a file is read,
and it is a real check (it raises even under `python -O`).
"""
from __future__ import annotations

import hashlib
import io
import math
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

import common

WIDTHS = (1280, 640, 320)  # rendition widths; never upscaled
AVIF_QUALITY = 55
WEBP_QUALITY = 80
CROP_MARGIN = 0.12  # crop margin around car_box, as a fraction of the box size per side
MIN_CROP_GAIN = 0.08  # skip the crop if it would remove less than this share of the area
CROP_ASPECT = (4 / 3, 16 / 9)  # crops are grown (never shrunk) into this width/height range
FORMATS = ("avif", "webp")
PROCESS_VERSION = 2  # bump when the processing changes, to invalidate the export cache

_SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))


class ExportSafetyError(AssertionError):
    """A record points at something that is not a blurred image."""


def assert_blurred(path: Path) -> Path:
    """Resolve path and assert it lies under data/blurred/ (and not under data/raw/)."""
    resolved = Path(path).resolve()
    blurred = common.BLURRED.resolve()
    raw = common.RAW.resolve()
    if not resolved.is_relative_to(blurred) or resolved.is_relative_to(raw):
        raise ExportSafetyError(f"refusing to export {path}: source must be under {blurred}")
    return resolved


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_srgb(path: Path) -> tuple[Image.Image, bool]:
    """Open a blurred image as plain 8-bit sRGB RGB. Returns (image, was_rotated)."""
    path = assert_blurred(path)
    with Image.open(path) as im:
        im.load()
        rotated = im.getexif().get(0x0112, 1) not in (1, None)
        if rotated:
            im = ImageOps.exif_transpose(im)
        icc = im.info.get("icc_profile")
        if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
            rgba = im.convert("RGBA")
            flat = Image.new("RGB", rgba.size, (255, 255, 255))
            flat.paste(rgba, mask=rgba.getchannel("A"))
            im = flat  # the ICC profile (if any) still applies to these RGB values
        if icc and im.mode in ("RGB", "CMYK", "L"):
            try:
                src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                if im.mode == "L":
                    im = im.convert("RGB")  # grey profiles cannot map to RGB here; treat as sRGB
                else:
                    im = ImageCms.profileToProfile(im, src, _SRGB, outputMode="RGB")
            except (ImageCms.PyCMSError, OSError):
                im = im.convert("RGB")
        else:
            im = im.convert("RGB")
    clean = Image.new("RGB", im.size)
    clean.paste(im)  # a fresh image carries no info/exif/icc/xmp
    return clean, rotated


def source_info(path: Path) -> tuple[tuple[int, int], bool]:
    """(size, was_rotated) of a blurred image as load_srgb() returns it, from the header only."""
    path = assert_blurred(path)
    with Image.open(path) as im:
        orientation = im.getexif().get(0x0112, 1)
        w, h = im.size
    rotated = orientation not in (1, None)
    if orientation in (5, 6, 7, 8):  # exif_transpose swaps width and height for these
        w, h = h, w
    return (w, h), rotated


def crop_rect(car_box, image_size: tuple[int, int], raw_size: tuple[int, int] | None,
              margin: float = CROP_MARGIN) -> tuple[int, int, int, int] | None:
    """Light crop around the car: car_box plus `margin` of its size on each side.

    car_box is in raw-image pixels; it is scaled if the blurred image has a
    different size. Returns None when there is nothing worth cropping.
    """
    if not car_box or len(car_box) < 4:
        return None
    w, h = image_size
    sx = sy = 1.0
    if raw_size and all(raw_size) and tuple(raw_size) != (w, h):
        sx, sy = w / raw_size[0], h / raw_size[1]
    x1, y1, x2, y2 = (float(v) for v in car_box[:4])
    x1, x2 = sorted((x1 * sx, x2 * sx))
    y1, y2 = sorted((y1 * sy, y2 * sy))
    bw, bh = x2 - x1, y2 - y1
    if bw < 8 or bh < 8:
        return None
    left = max(0, math.floor(x1 - margin * bw))
    top = max(0, math.floor(y1 - margin * bh))
    right = min(w, math.ceil(x2 + margin * bw))
    bottom = min(h, math.ceil(y2 + margin * bh))
    if right - left < 16 or bottom - top < 16:
        return None
    left, top, right, bottom = _grow_to_aspect((left, top, right, bottom), w, h)
    if (right - left) * (bottom - top) > (1 - MIN_CROP_GAIN) * w * h:
        return None
    return (left, top, right, bottom)


def _grow_to_aspect(rect: tuple[int, int, int, int], w: int, h: int) -> tuple[int, int, int, int]:
    """Widen or heighten a crop (never shrink it) towards CROP_ASPECT, as far as the image allows.

    Keeps crops of side views from becoming panoramas and front views from
    becoming portraits, so the quiz frames look alike.
    """
    left, top, right, bottom = rect
    lo, hi = CROP_ASPECT
    cw, ch = right - left, bottom - top
    if cw / ch > hi:  # too wide: add height
        want = min(h, math.ceil(cw / hi))
        top, bottom = _expand(top, bottom, want, h)
    elif cw / ch < lo:  # too tall: add width
        want = min(w, math.ceil(ch * lo))
        left, right = _expand(left, right, want, w)
    return left, top, right, bottom


def _expand(a: int, b: int, want: int, limit: int) -> tuple[int, int]:
    """Grow [a, b) to length `want` around its centre, shifted to stay inside [0, limit)."""
    extra = want - (b - a)
    a -= extra // 2
    b += extra - extra // 2
    if a < 0:
        b, a = b - a, 0
    if b > limit:
        a, b = max(0, a - (b - limit)), limit
    return a, b


def renditions(im: Image.Image) -> list[Image.Image]:
    """The image at each target width, largest first, without upscaling."""
    out = []
    for width in sorted({min(w, im.width) for w in WIDTHS}, reverse=True):
        if width == im.width:
            out.append(im)
        else:
            height = max(1, round(im.height * width / im.width))
            out.append(im.resize((width, height), Image.LANCZOS))
    return out


def encode(im: Image.Image, fmt: str) -> bytes:
    """Encode without any metadata (no EXIF, XMP or ICC; untagged means sRGB)."""
    clean = Image.new("RGB", im.size)
    clean.paste(im)
    buf = io.BytesIO()
    if fmt == "avif":
        clean.save(buf, "AVIF", quality=AVIF_QUALITY, speed=6, subsampling="4:2:0")
    elif fmt == "webp":
        clean.save(buf, "WEBP", quality=WEBP_QUALITY, method=6)
    else:
        raise ValueError(fmt)
    return buf.getvalue()


def content_name(data: bytes, width: int, fmt: str) -> str:
    return f"{hashlib.sha256(data).hexdigest()[:16]}-{width}.{fmt}"

"""Rules for details.py and export.py: which detected detail boxes to keep, how to rank them.

No model code here, only geometry on boxes, so export.py can import it cheaply.

Coordinates: details.py works in blurred-image px. Positions are judged in
car-box units: u runs 0..1 from the car box's left edge to its right edge,
v from its top to its bottom. For side and three-quarter views, f is the
position along the car from its front (0) to its rear (1), from u and the side
the front is on (labels.azimuth_deg, else the detections themselves).
"""
from __future__ import annotations

import math

KINDS = ("headlight", "taillight", "wheel", "grille")
_A = {"headlight": "headlight", "taillight": "taillight", "wheel": "wheel", "grille": "grille", "logo": "logo"}
# Grounding DINO passes: name -> (region, {phrase: kind}); each is one forward run. "car" is the
# car box plus a margin, "face" the end of a three-quarter view that faces the camera (see
# face_region). "logo" is not a kind: it only vetoes badges that look like lights.
PASSES: dict[str, tuple[str, dict[str, str]]] = {
    "a": ("car", _A),
    "b": ("car", {"car headlight": "headlight", "tail light": "taillight", "car wheel": "wheel",
                  "front grille": "grille", "car logo": "logo"}),
    "z": ("face", _A),
}
USE_PASSES = ("a", "b", "z")
FACE_VERSION = 1  # bump when face_region changes (part of details.py's detection cache key)
RULES_VERSION = 1  # bump when the rules change; details.py then redoes every record

# Kinds the quiz may zoom in on, best first, per view (export keeps only these).
VIEW_PREFS = {
    "front": ("headlight", "grille"),
    "front34": ("headlight", "grille", "wheel"),
    "side": ("wheel", "headlight", "taillight"),
    "rear34": ("taillight", "wheel"),
    "rear": ("taillight",),
}
MAX_EXPORT = 4
INSIDE_CAR = 0.85  # a box must lie at least this much inside the main car box
KEEP_MIN = 0.15  # final score below this: not stored
PLATE_HEAVY, PLATE_LIGHT = 0.35, 0.15  # share of a box covered by blurred plates ...
PLATE_HEAVY_F, PLATE_LIGHT_F = 0.25, 0.7  # ... and the score factor for it
LOGO_VETO = 0.25  # a squarish "light" that scores at least this (and nearly its light score) as logo is a badge
DUP_IOU = 0.45  # boxes overlapping this much are duplicates (the better one stays)
DUP_CONTAIN = 0.8  # same kind, one box this much inside another: the worse one goes
# zoom-start crop used by the quiz and the contact sheets (normalised to the exported image)
ZOOM_PAD = 0.35
ZOOM_MIN = 0.25


# --- small helpers ----------------------------------------------------------------------

def raw_size(rec: dict) -> list:
    raw = rec.get("raw") or {}
    return [raw.get("width"), raw.get("height")]


def scale_box(box, image_size, raw_wh) -> list[float]:
    """A raw-image px box in image px, scaled exactly as export_images.crop_rect scales car_box."""
    w, h = image_size
    sx = sy = 1.0
    if raw_wh and all(raw_wh) and tuple(raw_wh) != (w, h):
        sx, sy = w / raw_wh[0], h / raw_wh[1]
    x1, y1, x2, y2 = (float(v) for v in box[:4])
    x1, x2 = sorted((x1 * sx, x2 * sx))
    y1, y2 = sorted((y1 * sy, y2 * sy))
    return [x1, y1, x2, y2]


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def contain(small, big) -> float:
    """Share of `small` inside `big`."""
    ix = max(0.0, min(small[2], big[2]) - max(small[0], big[0]))
    iy = max(0.0, min(small[3], big[3]) - max(small[1], big[1]))
    area = (small[2] - small[0]) * (small[3] - small[1])
    return ix * iy / area if area > 0 else 0.0


def ramp(x: float, lo0: float, lo1: float, hi1: float, hi0: float) -> float:
    """1 on [lo1, hi1], falling linearly to 0 at lo0 and hi0."""
    if x < lo1:
        return 0.0 if x <= lo0 else (x - lo0) / (lo1 - lo0)
    if x > hi1:
        return 0.0 if x >= hi0 else (hi0 - x) / (hi0 - hi1)
    return 1.0


def view_of(rec: dict) -> str:
    return (rec.get("review") or {}).get("view") or (rec.get("labels") or {}).get("view") or "front34"


def folded_azimuth(rec: dict) -> float | None:
    """labels.azimuth_deg folded to 0 (the camera sees the front) .. 180 (the rear)."""
    az = (rec.get("labels") or {}).get("azimuth_deg")
    if az is None:
        return None
    az %= 360
    return az if az <= 180 else 360 - az


def front_on_left(rec: dict) -> bool | None:
    """Whether the car's front is on the left of the image, from labels.azimuth_deg.

    Orient Anything: 0 deg = the camera sees the front, 180 = the rear; checked on
    the catalogue: below 180 the front is on the left. None near 0/180 or when
    the reviewer moved the view to the other end of the car than the azimuth says.
    """
    folded = folded_azimuth(rec)
    if folded is None or folded < 8 or folded > 172:
        return None
    view = view_of(rec)
    if (view == "front34" and folded > 112.5) or (view == "rear34" and folded < 67.5):
        return None  # reviewer disagrees with the azimuth about which end is shown
    return rec["labels"]["azimuth_deg"] % 360 < 180


def infer_front_on_left(cands: list[dict], cb) -> bool | None:
    """Fallback from the detections: where do confident headlights vs. taillights sit?"""
    vote = 0.0
    cw = cb[2] - cb[0]
    for c in cands:
        u = ((c["b"][0] + c["b"][2]) / 2 - cb[0]) / cw
        side = 1 if u < 0.5 else -1  # +1: left half
        d = c["s"].get("headlight", 0) - c["s"].get("taillight", 0)
        if abs(d) > 0.1 and max(c["s"].get("headlight", 0), c["s"].get("taillight", 0)) > 0.35:
            vote += side * d
    if abs(vote) < 0.2:
        return None
    return vote > 0


def face_share(angle: float) -> float:
    """Share of the car box width the facing end (front or rear) takes, `angle` deg off its axis.

    A plain box of 1.8 x 4.5 m seen from far away; good enough to say where
    the near headlight (the corner between end and flank) can be.
    """
    a = math.radians(min(90.0, max(0.0, angle)))
    end, flank = 1.8 * math.cos(a), 4.5 * math.sin(a)
    return end / (end + flank) if end + flank > 0 else 0.0


def end_angle(rec: dict) -> float | None:
    """For front34 the azimuth off the front axis, for rear34 off the rear axis."""
    folded = folded_azimuth(rec)
    if folded is None:
        return None
    return folded if view_of(rec) == "front34" else 180 - folded


def face_region(rec: dict, cb) -> list[float] | None:
    """Region (image px) for the zoomed "face" pass: the facing end of a three-quarter view."""
    view = view_of(rec)
    fl = front_on_left(rec)
    angle = end_angle(rec)
    if view not in ("front34", "rear34") or fl is None or angle is None:
        return None
    cw, ch = cb[2] - cb[0], cb[3] - cb[1]
    share = min(1.0, face_share(max(0.0, angle - 12)) + 0.2)
    end_left = fl if view == "front34" else not fl
    u0, u1 = (-0.04, share) if end_left else (1 - share, 1.04)
    return [cb[0] + u0 * cw, cb[1] + 0.08 * ch, cb[0] + u1 * cw, cb[1] + 0.92 * ch]


# --- plausibility per kind --------------------------------------------------------------

def _light(view: str, u: float, v: float, f: float | None, w: float, h: float, ar: float,
           angle: float | None) -> tuple[str | None, float]:
    """(kind, plausibility) of a light at this place, or (None, 0) where no light belongs.

    f: position from the front (0) to the rear (1) of the car, None if unknown;
    angle: degrees off the axis of the end that faces the camera (3/4 views).
    """
    size = ramp(w, 0.025, 0.05, 0.36, 0.48) * ramp(h, 0.02, 0.035, 0.26, 0.36)
    if view in ("front", "rear"):
        kind = "headlight" if view == "front" else "taillight"
        pos_v = ramp(v, 0.18, 0.3, 0.72, 0.82) if view == "front" else ramp(v, 0.15, 0.22, 0.64, 0.76)
        pos = pos_v * ramp(abs(u - 0.5), 0.02, 0.1, 0.5, 0.6)
        return kind, size * pos * ramp(ar, 0.5, 0.75, 6.0, 9.0)
    # badges and other small blobs are squarish and tiny; far-side lights are rarely below 0.065
    # boxes wider than about a third of the car hold more than one light (or a whole light band)
    size *= ramp(ar, 0.7, 1.0, 6.0, 9.0) * ramp(w, 0.03, 0.065, 0.33, 0.42)
    # taillights sit higher than bumper reflectors; headlights a bit lower than taillights
    pos_v = ramp(v, 0.15, 0.25, 0.74, 0.84) if view == "front34" else ramp(v, 0.15, 0.22, 0.64, 0.76)
    if f is None:  # front side unknown: lights near either end, the detector says which kind
        return "?", size * pos_v * max(ramp(u, -1, 0, 0.45, 0.6), ramp(u, 0.4, 0.55, 1, 2))
    if view in ("front34", "rear34"):
        # the facing end's lights reach from its far corner to the near corner at about
        # face_share; azimuths are good to about 10 deg, hence the slack
        reach = min(0.85, face_share(max(0.0, (angle or 35.0) - 12)) + 0.12)
        e = f if view == "front34" else 1 - f  # 0 at the facing end
        near_kind, far_kind = ("headlight", "taillight") if view == "front34" else ("taillight", "headlight")
        if e < reach + 0.08:
            # the near light is larger and easier to recognise than the far one
            near = 0.75 + 0.25 * min(1.0, w / 0.14)
            return near_kind, size * pos_v * near * ramp(e, -1, 0, reach, reach + 0.08)
        return far_kind, size * pos_v * ramp(e, 0.75, 0.85, 1, 2)
    # side
    if f < 0.5:
        return "headlight", size * pos_v * ramp(f, -1, 0, 0.2, 0.3)
    return "taillight", size * pos_v * ramp(f, 0.7, 0.8, 1, 2)


def _wheel(view: str, u: float, v: float, w: float, h: float, ar: float) -> float:
    if view in ("front", "rear"):
        size = ramp(h, 0.08, 0.12, 0.4, 0.5) * ramp(w, 0.03, 0.05, 0.25, 0.32)
        pos = ramp(v, 0.55, 0.68, 1, 2) * ramp(abs(u - 0.5), 0.2, 0.3, 0.5, 0.6)
    else:
        size = ramp(h, 0.12, 0.18, 0.6, 0.72) * ramp(w, 0.04, 0.06, 0.32, 0.4) * ramp(ar, 0.15, 0.3, 1.3, 1.6)
        pos = ramp(v, 0.45, 0.58, 1, 2)
    return size * pos


def _grille(view: str, u: float, v: float, f: float | None, w: float, h: float, angle: float | None) -> float:
    size = ramp(w, 0.07, 0.12, 0.6, 0.75) * ramp(h, 0.03, 0.05, 0.35, 0.45)
    if view == "front":
        return size * ramp(abs(u - 0.5), -1, 0, 0.16, 0.26) * ramp(v, 0.35, 0.45, 0.88, 0.96)
    if view == "front34":
        share = face_share(max(0.0, (angle or 35.0) - 12))
        pos_f = 1.0 if f is None else ramp(f, -1, 0, share + 0.02, share + 0.12)
        return size * pos_f * ramp(v, 0.35, 0.45, 0.88, 0.96)
    return 0.0  # no grille to see from the side or the rear


# How far (in car heights) a light's centre may sit below (+) or above (-) the top of the
# nearest wheel: (lo0, lo1, hi1, hi0) for ramp(). Keeps fog lights and bumper reflectors
# (low) and mirrors (high) from passing as head- or taillights.
LIGHT_VS_WHEEL = {
    ("front34", "headlight"): (-0.32, -0.18, 0.13, 0.22),
    ("rear34", "taillight"): (-0.42, -0.3, 0.03, 0.1),
    ("side", "headlight"): (-0.3, -0.18, 0.08, 0.18),
    ("side", "taillight"): (-0.42, -0.32, 0.0, 0.1),
}


def _context(scored: list[dict], view: str, cb) -> None:
    """Rules that compare boxes with each other; lowers scores in place."""
    ch = cb[3] - cb[1]
    wheels = [x for x in scored if x["kind"] == "wheel" and x["score"] >= 0.4]
    grilles = [x for x in scored if x["kind"] == "grille" and x["score"] >= 0.3]
    for x in scored:
        if x["kind"] not in ("headlight", "taillight"):
            continue
        band = LIGHT_VS_WHEEL.get((view, x["kind"]))
        if band and wheels:
            near = min(wheels, key=lambda wh: abs(wh["u"] - x["u"]))
            x["score"] *= ramp(x["v"] - (near["box"][1] - cb[1]) / ch, *band)
        if x["kind"] == "headlight":
            for g in grilles:
                gb, gw = g["box"], g["box"][2] - g["box"][0]
                gh = gb[3] - gb[1]
                cx, cy = (x["box"][0] + x["box"][2]) / 2, (x["box"][1] + x["box"][3]) / 2
                # small box at the middle of a grille or just above it: the badge
                if (abs(cx - (gb[0] + gb[2]) / 2) < 0.2 * gw and gb[1] - 0.5 * gh <= cy <= gb[3]
                        and x["box"][2] - x["box"][0] < 0.35 * gw):
                    x["score"] = 0.0


def _duplicate(a: dict, b: dict) -> bool:
    """Same place (any kinds), or one box of a kind mostly inside another of that kind."""
    if iou(a["box"], b["box"]) >= DUP_IOU:
        return True
    return a["kind"] == b["kind"] and max(contain(a["box"], b["box"]), contain(b["box"], a["box"])) >= DUP_CONTAIN


# --- selection --------------------------------------------------------------------------

def select_boxes(cands: list[dict], rec: dict, image_size: tuple[int, int]) -> list[dict]:
    """The plausible detail boxes of the main car, best first, in blurred-image px."""
    rs = raw_size(rec)
    cb = scale_box(rec["labels"]["car_box"], image_size, rs)
    cw, ch = cb[2] - cb[0], cb[3] - cb[1]
    if cw < 8 or ch < 8:
        return []
    plates = [scale_box(p, image_size, rs) for p in (rec.get("blur") or {}).get("plates") or []]
    view = view_of(rec)
    cands = [c for c in cands if c["p"] in USE_PASSES]
    fl = front_on_left(rec)
    if fl is None and view in ("front34", "rear34", "side"):
        fl = infer_front_on_left(cands, cb)
    angle = end_angle(rec) if view in ("front34", "rear34") else None

    inside = [c for c in cands if contain(c["b"], cb) >= INSIDE_CAR]  # not background cars, reflections
    # badge evidence from all passes at the same place: one pass may call a badge a headlight
    # while another calls it a logo
    logo_ev = []
    for c in inside:
        same = [o for o in inside if o is c or iou(c["b"], o["b"]) >= 0.5]
        logo_ev.append((max(o["s"].get("logo", 0.0) for o in same),
                        max(max(o["s"].get("headlight", 0.0), o["s"].get("taillight", 0.0)) for o in same)))
    scored = []
    for c, (lg, light_max) in zip(inside, logo_ev):
        b = c["b"]
        s = c["s"]
        u = ((b[0] + b[2]) / 2 - cb[0]) / cw
        v = ((b[1] + b[3]) / 2 - cb[1]) / ch
        w, h = (b[2] - b[0]) / cw, (b[3] - b[1]) / ch
        ar = (b[2] - b[0]) / max(1e-6, b[3] - b[1])  # pixel aspect
        f = None if fl is None else (u if fl else 1 - u)
        options = []
        hs, ts = s.get("headlight", 0.0), s.get("taillight", 0.0)
        kind, g = _light(view, u, v, f, w, h, ar, angle)
        if lg >= LOGO_VETO and lg > 0.9 * light_max and ar < 1.6:
            g = 0.0  # a badge, not a light
        if kind and g > 0:
            if kind == "?":
                kind = "headlight" if hs >= ts else "taillight"
            # Grounding DINO mixes up head- and taillights; the place decides, a disagreeing
            # label costs a little
            det = max(hs, ts)
            agree = 1.0 if (hs >= ts) == (kind == "headlight") or abs(hs - ts) < 0.05 else 0.85
            options.append((kind, det, det * g * agree))
        if s.get("wheel", 0) > 0:
            options.append(("wheel", s["wheel"], s["wheel"] * _wheel(view, u, v, w, h, ar)))
        if s.get("grille", 0) > 0:
            options.append(("grille", s["grille"], s["grille"] * _grille(view, u, v, f, w, h, angle)))
        if not options:
            continue
        kind, det, score = max(options, key=lambda o: o[2])
        cover = sum(contain(b, p) for p in plates)  # plates rarely overlap each other
        if cover >= PLATE_HEAVY:
            score *= PLATE_HEAVY_F  # a zoom onto a pixelated plate shows nothing
        elif cover >= PLATE_LIGHT:
            score *= PLATE_LIGHT_F
        scored.append({"kind": kind, "box": b, "score": score, "det": det, "u": u, "v": v, "w": w})

    _context(scored, view, cb)
    scored = [x for x in scored if x["score"] >= KEEP_MIN]
    scored.sort(key=lambda x: -x["score"])
    kept: list[dict] = []
    for x in scored:
        if not any(_duplicate(x, k) for k in kept):
            kept.append(x)
    return [{"kind": x["kind"], "box": [round(float(v), 1) for v in x["box"]],
             "score": round(float(x["score"]), 3), "det": round(float(x["det"]), 3)} for x in kept]


# --- export -----------------------------------------------------------------------------

def export_order(boxes: list[dict], view: str) -> list[dict]:
    """Boxes of the view's preferred kinds, best zoom start first: by kind preference, then score."""
    prefs = VIEW_PREFS.get(view, KINDS)
    usable = [b for b in boxes if b["kind"] in prefs]
    return sorted(usable, key=lambda b: (prefs.index(b["kind"]), -b["score"]))


def heuristic_box(view: str, fl: bool | None, angle: float | None = None) -> tuple[str, list[float]]:
    """Where the view's first-choice detail usually is, in car-box units (u1, v1, u2, v2).

    From the median detected boxes in the catalogue; in three-quarter views the
    near light sits at about 0.9 x face_share from the facing end. Front side
    unknown: as if the front were on the left.
    """
    if view == "front":
        return "headlight", [0.06, 0.48, 0.32, 0.66]
    if view == "rear":
        return "taillight", [0.06, 0.34, 0.32, 0.52]
    if view == "side":
        kind, (e1, e2), (v1, v2) = "wheel", (0.10, 0.32), (0.55, 0.97)  # front wheel
    else:
        centre = 0.28 if angle is None else min(0.6, max(0.15, 0.9 * face_share(angle)))
        kind = "headlight" if view == "front34" else "taillight"
        e1, e2 = centre - 0.13, centre + 0.13
        v1, v2 = (0.48, 0.64) if view == "front34" else (0.34, 0.52)
    end_left = fl is not False  # where e = 0 is: the front (front34, side) or the rear (rear34)
    if view == "rear34":
        end_left = fl is False
    box = [e1, v1, e2, v2] if end_left else [1 - e2, v1, 1 - e1, v2]
    return kind, [round(min(1.0, max(0.0, x)), 4) for x in box]


def details_current(rec: dict) -> bool:
    """Whether rec["details"] was made from the blurred file that was reviewed and the current car box."""
    d = rec.get("details") or {}
    return (d.get("boxes") is not None
            and d.get("blur_sha256") == (rec.get("review") or {}).get("blur_sha256")
            and d.get("car_box") == (rec.get("labels") or {}).get("car_box"))


def _norm(box, rect) -> list[float] | None:
    """A box in source px as 0..1 of the crop rect, clamped; None if almost nothing is left."""
    l, t, r, b = rect
    w, h = r - l, b - t
    x1, y1, x2, y2 = ((box[0] - l) / w, (box[1] - t) / h, (box[2] - l) / w, (box[3] - t) / h)
    c = [min(1.0, max(0.0, v)) for v in (x1, y1, x2, y2)]
    full = (x2 - x1) * (y2 - y1)
    if full <= 0 or (c[2] - c[0]) * (c[3] - c[1]) < 0.5 * full:
        return None
    return [round(v, 4) for v in c]


def export_fields(rec: dict, rect: tuple[int, int, int, int], image_size: tuple[int, int]) -> dict:
    """catalogue.json's car_box and details for one image.

    rect is the export's crop of the blurred image in its px (the whole image if
    it was not cropped); image_size is the blurred image's size.
    """
    view = view_of(rec)
    labels = rec.get("labels") or {}
    W, H = image_size
    if labels.get("car_box"):
        cb_px = scale_box(labels["car_box"], image_size, raw_size(rec))
    else:
        cb_px = [0.0, 0.0, float(W), float(H)]
    car_box = _norm(cb_px, rect) or [0.0, 0.0, 1.0, 1.0]
    details = []
    for b in export_order((rec.get("details") or {}).get("boxes") or [], view):
        nb = _norm(b["box"], rect)
        if nb and nb[2] > nb[0] and nb[3] > nb[1]:
            details.append({"kind": b["kind"], "box": nb, "score": round(float(b["score"]), 3),
                            "source": "detector"})
        if len(details) == MAX_EXPORT:
            break
    if not details:
        angle = end_angle(rec) if view in ("front34", "rear34") else None
        kind, (u1, v1, u2, v2) = heuristic_box(view, front_on_left(rec), angle)
        cw, ch = cb_px[2] - cb_px[0], cb_px[3] - cb_px[1]
        px = [cb_px[0] + u1 * cw, cb_px[1] + v1 * ch, cb_px[0] + u2 * cw, cb_px[1] + v2 * ch]
        nb = _norm(px, rect) or [round(v, 4) for v in (0.375, 0.375, 0.625, 0.625)]
        details.append({"kind": kind, "box": nb, "score": 0.0, "source": "heuristic"})
    return {"car_box": car_box, "details": details}


def zoom_start(box: list[float], pad: float = ZOOM_PAD, min_size: float = ZOOM_MIN) -> list[float]:
    """The quiz's first zoom frame around a normalised detail box.

    The box padded by `pad` of its size per side, grown to the image's aspect
    ratio (equal width and height in normalised units) and at least `min_size`
    wide, then shifted inside the image.
    """
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    size = min(1.0, max(w * (1 + 2 * pad), h * (1 + 2 * pad), min_size))
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    left = min(max(0.0, cx - size / 2), 1.0 - size)
    top = min(max(0.0, cy - size / 2), 1.0 - size)
    return [round(left, 4), round(top, 4), round(left + size, 4), round(top + size, 4)]

"""Body-colour estimation from a segmented car, mapped to Austrian colour codes.

Pipeline (per car): take the SAM 2 mask inside car_box, erode it to drop the
outline (background bleed, chrome trim), weight pixels by height in the car
(roof/windows at the top and tyres/shadow at the bottom count less), cluster
the pixels in CIELAB with k-means and map every cluster to a soft distribution
over common.COLOURS with explicit rules:

* neutral if chroma C* = hypot(a*, b*) is below a threshold (soft edge), then
  WEI / GRA / SCH by lightness L*;
* otherwise by hue angle h = atan2(b*, a*) in degrees, with lightness and
  chroma deciding between orange, brown and beige/gold.

Windows, tyres, grilles and shadows add dark, neutral mass to every car, so
dark-neutral clusters are down-weighted before the cluster shares are summed.
The result is a probability vector over the codes; the caller combines it with
a SigLIP colour vote.
"""
from __future__ import annotations

import cv2
import numpy as np

CODES = ["WEI", "GEL", "ORA", "ROT", "VIO", "BLA", "GRU", "GRA", "BRA", "SCH", "BUN"]
IDX = {c: i for i, c in enumerate(CODES)}

# --- explicit thresholds -------------------------------------------------------
NEUTRAL_C = 8.0  # C* below this is neutral (white / grey / black) ...
NEUTRAL_C_SOFT = 2.0  # ... with a logistic edge this wide
NEUTRAL_C_BLUE = 12.0  # ... but in the blue hue band: white, silver and black paint reflect the sky
BLUE_BAND = (200.0, 300.0)
WHITE_L = 72.0  # neutral and L* above: WEI
BLACK_L = 30.0  # neutral and L* below: SCH; in between: GRA (silver / grey)
L_SOFT = 4.0  # logistic edge for the two lightness thresholds
HUE_SOFT = 6.0  # +- degrees of hue blur at range boundaries
# hue ranges (degrees, CIELAB h); the 48..105 band is split by lightness/chroma below
HUE_RANGES = [
    ("ROT", 340.0, 48.0),  # wraps around 0: red, dark red, burgundy, magenta-pink
    ("WARM", 48.0, 80.0),  # orange / copper / brown / beige
    ("YELLOW", 80.0, 105.0),  # yellow / gold / beige / champagne
    ("GRU", 105.0, 200.0),
    ("BLA", 200.0, 308.0),
    ("VIO", 308.0, 340.0),
]
ORANGE_MIN_C, ORANGE_MIN_L = 55.0, 50.0  # saturated and light enough: ORA, else BRA ...
BEIGE_MIN_L = 63.0  # ... unless light and soft: GEL (beige, champagne)
GOLD_MIN_L = 55.0  # yellow band: GEL if at least this light, else BRA (olive-brown)
DARK_NEUTRAL_WEIGHT = 0.6  # down-weight for SCH/dark GRA cluster mass (glass, tyres, grilles)


def _sig(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-x)))


def _hue_in(h: float, lo: float, hi: float) -> bool:
    return (lo <= h < hi) if lo < hi else (h >= lo or h < hi)


def cluster_distribution(L: float, a: float, b: float) -> np.ndarray:
    """Soft rule-based code distribution for one Lab colour."""
    p = np.zeros(len(CODES))
    C = float(np.hypot(a, b))
    h = float(np.degrees(np.arctan2(b, a)) % 360.0)
    thr = NEUTRAL_C_BLUE if BLUE_BAND[0] <= h < BLUE_BAND[1] else NEUTRAL_C
    neutral = _sig((thr - C) / (NEUTRAL_C_SOFT / 2.0))
    # neutral part: WEI / GRA / SCH by lightness
    w_white = _sig((L - WHITE_L) / (L_SOFT / 2.0))
    w_black = _sig((BLACK_L - L) / (L_SOFT / 2.0))
    w_grey = max(0.0, 1.0 - w_white - w_black)
    p[IDX["WEI"]] += neutral * w_white
    p[IDX["SCH"]] += neutral * w_black
    p[IDX["GRA"]] += neutral * w_grey
    # chromatic part: blur the hue a little so boundaries give split votes
    chrom = 1.0 - neutral
    if chrom > 1e-3:
        offsets = np.linspace(-HUE_SOFT, HUE_SOFT, 7)
        for off in offsets:
            hh = (h + off) % 360.0
            code = _hue_code(hh, L, C)
            p[IDX[code]] += chrom / len(offsets)
    return p / p.sum()


def _hue_code(h: float, L: float, C: float) -> str:
    for name, lo, hi in HUE_RANGES:
        if _hue_in(h, lo, hi):
            if name == "WARM":
                if C >= ORANGE_MIN_C and L >= ORANGE_MIN_L:
                    return "ORA"
                if L >= BEIGE_MIN_L:
                    return "GEL"
                return "BRA"
            if name == "YELLOW":
                return "GEL" if L >= GOLD_MIN_L else "BRA"
            return name
    return "GRA"


def _vertical_weight(yrel: np.ndarray) -> np.ndarray:
    """Weight by relative height inside the car mask (0 = top, 1 = bottom)."""
    w = np.interp(yrel, [0.0, 0.30, 0.50, 0.80, 0.92, 1.0], [0.1, 0.15, 1.0, 1.0, 0.3, 0.1])
    return w


def analyse(rgb: np.ndarray, mask: np.ndarray, k: int = 4, max_side: int = 320,
            rng_seed: int = 0) -> dict:
    """Colour analysis of one car.

    rgb: HxWx3 uint8 crop around the car; mask: HxW bool car mask in that crop.
    Returns {"p": distribution over CODES, "clusters": [...], "n_pixels": int,
    "boundary": [codes close to the winning cluster's decision boundary]}.
    """
    h, w = mask.shape
    s = min(1.0, max_side / max(h, w))
    if s < 1.0:
        size = (max(1, int(w * s)), max(1, int(h * s)))
        rgb = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
        mask = cv2.resize(mask.astype(np.uint8), size, interpolation=cv2.INTER_NEAREST).astype(bool)
    h, w = mask.shape
    ys = np.where(mask.any(axis=1))[0]
    if len(ys) == 0:
        return {"p": np.full(len(CODES), 1.0 / len(CODES)), "clusters": [], "n_pixels": 0, "boundary": []}
    er = max(1, int(round(0.02 * min(h, w))))
    m = cv2.erode(mask.astype(np.uint8), np.ones((2 * er + 1, 2 * er + 1), np.uint8)).astype(bool)
    if m.sum() < 200:
        m = mask
    lab = cv2.cvtColor(rgb.astype(np.float32) / 255.0, cv2.COLOR_RGB2LAB)
    yy = np.broadcast_to(np.arange(h)[:, None], (h, w))
    top, bot = ys[0], ys[-1]
    yrel = (yy[m] - top) / max(1, bot - top)
    px = lab[m].reshape(-1, 3)
    wt = _vertical_weight(yrel)
    Cpx = np.hypot(px[:, 1], px[:, 2])
    wt = np.where((px[:, 0] > 97) & (Cpx < 4), wt * 0.5, wt)  # blown highlights
    wt = np.where(px[:, 0] < 5, wt * 0.3, wt)  # deep shadow / tyre interior
    if len(px) > 6000:
        rng = np.random.default_rng(rng_seed)
        sel = rng.choice(len(px), 6000, replace=False, p=wt / wt.sum())
        px_s, wt_s = px[sel], np.ones(len(sel))
    else:
        px_s, wt_s = px, wt
    k = min(k, max(1, len(px_s) // 50))
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    cv2.setRNGSeed(rng_seed)
    _, lbl, centres = cv2.kmeans(px_s.astype(np.float32), k, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    lbl = lbl.ravel()
    clusters = []
    p = np.zeros(len(CODES))
    total = wt_s.sum()
    for c in range(k):
        sel = lbl == c
        if not sel.any():
            continue
        share = float(wt_s[sel].sum() / total)
        Lm, am, bm = np.median(px_s[sel], axis=0)  # median is robust to highlights inside the cluster
        dist = cluster_distribution(Lm, am, bm)
        dark_neutral = dist[IDX["SCH"]] + (dist[IDX["GRA"]] if Lm < 40 else 0.0)
        eff = share * (1.0 - (1.0 - DARK_NEUTRAL_WEIGHT) * dark_neutral)
        p += eff * dist
        clusters.append({"share": round(share, 3), "L": round(float(Lm), 1), "a": round(float(am), 1),
                         "b": round(float(bm), 1), "C": round(float(np.hypot(am, bm)), 1),
                         "h": round(float(np.degrees(np.arctan2(bm, am)) % 360), 1),
                         "code": CODES[int(np.argmax(dist))], "eff": round(float(eff), 3)})
    p = p / p.sum()
    clusters.sort(key=lambda c: -c["eff"])
    top = clusters[0]
    dtop = cluster_distribution(top["L"], top["a"], top["b"])
    order = np.argsort(-dtop)
    boundary = [CODES[i] for i in order[1:3] if dtop[i] >= 0.2]
    return {"p": p, "clusters": clusters, "n_pixels": int(m.sum()), "boundary": boundary}


def chroma_p99(rgb: np.ndarray, max_side: int = 256) -> float:
    """99th percentile of CIELAB chroma; near 0 only for black-and-white photos (a white or
    grey car on grey ground still has coloured lights, signs or plants somewhere)."""
    h, w = rgb.shape[:2]
    s = min(1.0, max_side / max(h, w))
    if s < 1.0:
        rgb = cv2.resize(rgb, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(rgb.astype(np.float32) / 255.0, cv2.COLOR_RGB2LAB)
    return float(np.percentile(np.hypot(lab[..., 1], lab[..., 2]), 99))

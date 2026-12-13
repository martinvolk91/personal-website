"""Shared helpers for the review tools (stage 4): serve.py, sheets.py, apply.py, status.py.

The `review` key of a manifest record is always written whole:

    {"status": "pending" | "accepted" | "rejected",
     "class_id": "...", "view": "...", "colour": "...",
     "blur_ok": true | false | null,   # null = not yet confirmed by a person
     "note": "",
     "blur_sha256": "..." | null}      # set automatically on accept: the blurred
                                       # file the person saw; export refuses the
                                       # record if the file has changed since

Fields a person has not set yet fall back to the proposed values (stage 1
class, stage 3 view and colour), see current().
"""
from __future__ import annotations

import hashlib
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common  # noqa: E402

STATUSES = ("pending", "accepted", "rejected")
REVIEW_FIELDS = ("status", "class_id", "view", "colour", "blur_ok", "note")

# Thresholds for the flags derived here (stage 3 may add its own flags too).
OUTLIER_FLAG = 0.5  # labels.class_outlier at or above this
VIEW_CONF_FLAG = 0.6  # labels.view_conf below this
COLOUR_CONF_FLAG = 0.5  # labels.colour_conf below this

SHEETS = common.REVIEW / "sheets"

# English names for the Austrian colour codes, shown next to the code in the
# review UI and on contact sheets. The stored value stays the code; the German
# labels in common.COLOURS are what export.py writes to the quiz catalogue.
COLOUR_NAMES = {
    "WEI": "White",
    "GEL": "Yellow/Beige/Gold",
    "ORA": "Orange",
    "ROT": "Red",
    "VIO": "Violet",
    "BLA": "Blue",
    "GRU": "Green",
    "GRA": "Grey/Silver",
    "BRA": "Brown",
    "SCH": "Black",
    "BUN": "Multicolour",
}
assert list(COLOUR_NAMES) == list(common.COLOURS), "COLOUR_NAMES must match common.COLOURS"

_classes_cache: tuple[int, list[dict]] | None = None


def classes() -> list[dict]:
    """classes.json, re-read only when the file changes."""
    global _classes_cache
    mtime = common.CLASSES_FILE.stat().st_mtime_ns
    if _classes_cache is None or _classes_cache[0] != mtime:
        _classes_cache = (mtime, common.load_classes())
    return _classes_cache[1]


def class_ids() -> list[str]:
    return [c["id"] for c in classes()]


def proposed(rec: dict) -> dict:
    """The review a record would get if a person accepted every proposal."""
    labels = rec.get("labels") or {}
    return {
        "status": "pending",
        "class_id": rec.get("class_id"),
        "view": labels.get("view"),
        "colour": labels.get("colour"),
        "blur_ok": None,
        "note": "",
    }


def current(rec: dict) -> dict:
    """The effective review: what a person set, over the proposed values."""
    out = proposed(rec)
    for key, value in (rec.get("review") or {}).items():
        if key in REVIEW_FIELDS and value is not None:
            out[key] = value
    return out


def flags(rec: dict) -> list[str]:
    """Everything that should make a reviewer look twice."""
    labels = rec.get("labels") or {}
    blur = rec.get("blur") or {}
    out = list(labels.get("flags") or [])
    if not labels:
        out.append("no_labels")
    else:
        if labels.get("usable") is False:
            out.append("unusable:" + (labels.get("reject_reason") or "?"))
        if not labels.get("view"):
            out.append("no_view")
        elif (labels.get("view_conf") is not None
              and labels["view_conf"] < VIEW_CONF_FLAG):
            out.append("low_view_conf")
        if not labels.get("colour"):
            out.append("no_colour")
        elif (labels.get("colour_conf") is not None
              and labels["colour_conf"] < COLOUR_CONF_FLAG):
            out.append("low_colour_conf")
        if (labels.get("class_outlier") or 0) >= OUTLIER_FLAG:
            out.append("class_outlier")
    if not blur.get("path"):
        out.append("no_blur")
    elif blur.get("check") != "ok":
        out.append("blur_check")
    if rec.get("class_id") not in class_ids():
        out.append("unknown_class")
    seen: set[str] = set()
    return [f for f in out if not (f in seen or seen.add(f))]


def validate(review: dict) -> list[str]:
    """Problems with a full review dict; empty list if it is fine."""
    errors = []
    status = review.get("status")
    if status not in STATUSES:
        errors.append(f"status must be one of {', '.join(STATUSES)}, not {status!r}")
    if review.get("class_id") not in class_ids():
        errors.append(f"unknown class_id {review.get('class_id')!r}")
    view, colour = review.get("view"), review.get("colour")
    if view is not None and view not in common.VIEWS:
        errors.append(f"view must be one of {', '.join(common.VIEWS)}, not {view!r}")
    if colour is not None and colour not in common.COLOURS:
        errors.append(f"colour must be one of {', '.join(common.COLOURS)}, not {colour!r}")
    if review.get("blur_ok") not in (True, False, None):
        errors.append(f"blur_ok must be true, false or null, not {review.get('blur_ok')!r}")
    if not isinstance(review.get("note", ""), str):
        errors.append("note must be a string")
    if status == "accepted":
        if view is None:
            errors.append("accepted needs a view")
        if colour is None:
            errors.append("accepted needs a colour")
        if review.get("blur_ok") is None:
            errors.append("accepted needs blur_ok true or false")
    return errors


def updated(rec: dict, changes: dict) -> dict:
    """current(rec) with changes applied and validated (raises ValueError)."""
    unknown = set(changes) - set(REVIEW_FIELDS)
    if unknown:
        raise ValueError(f"unknown review fields: {', '.join(sorted(unknown))}")
    review = current(rec)
    review.update(changes)
    if review.get("note") is None:
        review["note"] = ""
    errors = validate(review)
    if errors:
        raise ValueError(f"{rec.get('id')}: " + "; ".join(errors))
    out = {k: review[k] for k in REVIEW_FIELDS}
    out["blur_sha256"] = blurred_sha256(rec) if out["status"] == "accepted" else None
    return out


def blurred_sha256(rec: dict) -> str | None:
    """sha256 of the record's blurred image file, or None if there is none."""
    blur_rel = (rec.get("blur") or {}).get("path")
    if not blur_rel:
        return None
    path = common.data_path(blur_rel)
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exportable(rec: dict) -> bool:
    review = rec.get("review") or {}
    return review.get("status") == "accepted" and review.get("blur_ok") is True


def progress(manifest: dict[str, dict]) -> dict[str, dict]:
    """Per effective class: status counts plus accepted counts per view and colour."""
    out: dict[str, dict] = {}
    for cid in class_ids():
        out[cid] = _empty_progress()
    for rec in manifest.values():
        review = current(rec)
        cid = review["class_id"] or "?"
        p = out.setdefault(cid, _empty_progress())
        p["total"] += 1
        p[review["status"]] += 1
        if review["status"] == "pending" and flags(rec):
            p["pending_flagged"] += 1
        if review["status"] == "accepted":
            p["views"][review["view"]] = p["views"].get(review["view"], 0) + 1
            p["colours"][review["colour"]] = p["colours"].get(review["colour"], 0) + 1
            if exportable(rec):
                p["exportable"] += 1
    return out


def _empty_progress() -> dict:
    return {"total": 0, "accepted": 0, "rejected": 0, "pending": 0, "pending_flagged": 0,
            "exportable": 0, "views": {v: 0 for v in common.VIEWS},
            "colours": {c: 0 for c in common.COLOURS}}


def sort_key(rec: dict) -> tuple:
    """Stable order inside a class: by view, then id."""
    view = current(rec)["view"]
    order = common.VIEWS.index(view) if view in common.VIEWS else len(common.VIEWS)
    return (order, rec.get("id", ""))


def load_sheet_index(sheet: str) -> dict:
    """The JSON index sheets.py wrote next to <sheet>.jpg."""
    if "/" in sheet or "\\" in sheet or sheet.startswith("."):
        raise ValueError(f"bad sheet name {sheet!r}")
    path = SHEETS / f"{sheet}.json"
    if not path.exists():
        raise ValueError(f"no sheet index {path}")
    return json.loads(path.read_text(encoding="utf-8"))


class ManifestStore:
    """Manifest kept in memory, reloaded when the file changes on disk.

    For the review server: one user, but the browser sends requests on several
    connections, so changes are serialised with a lock.
    """

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self._data: dict[str, dict] = {}
        self._stamp: tuple | None = None

    def _disk_stamp(self) -> tuple | None:
        try:
            st = common.MANIFEST.stat()
        except FileNotFoundError:
            return None
        return (st.st_mtime_ns, st.st_size)

    def get(self) -> dict[str, dict]:
        with self.lock:
            stamp = self._disk_stamp()
            if stamp != self._stamp:
                self._data = common.load_manifest()
                self._stamp = stamp
            return self._data

    def save(self) -> None:
        with self.lock:
            common.save_manifest(self._data)
            self._stamp = self._disk_stamp()

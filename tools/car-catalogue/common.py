"""Shared paths, class list and manifest helpers for the car-catalogue pipeline.

Every stage reads and writes data/manifest.json through these helpers. Stages
run one after another (ingest -> blur -> label -> review -> export), so there
is no concurrent writing; save_manifest() still writes atomically.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("CAR_CATALOGUE_DATA", ROOT / "data"))

RAW = DATA / "raw"  # downloaded originals, NOT blurred: never publish, never commit
BLURRED = DATA / "blurred"  # full images with plates and faces blurred
REVIEW = DATA / "review"  # contact sheets and other review material
EXPORT = DATA / "export"  # final quiz catalogue (images + catalogue.json)
MANIFEST = DATA / "manifest.json"
CLASSES_FILE = ROOT / "classes.json"

# Viewpoints, by the camera's position relative to the car
VIEWS = ["front", "front34", "side", "rear34", "rear"]

# Austrian registration colour codes (field R), BGBl. II Nr. 124/2010, Anlage 4.
# Silver counts as GRA; beige, gold and champagne as GEL; copper/bronze as BRA.
# The registration rules also put pearl white under GEL, but a photo can't tell
# pearl white from plain white, so the catalogue labels every white car WEI.
COLOURS = {
    "WEI": "Weiß",
    "GEL": "Gelb / Beige / Gold",
    "ORA": "Orange",
    "ROT": "Rot",
    "VIO": "Violett",
    "BLA": "Blau",
    "GRU": "Grün",
    "GRA": "Grau / Silber",
    "BRA": "Braun",
    "SCH": "Schwarz",
    "BUN": "Mehrfärbig",
}


def load_classes() -> list[dict]:
    return json.loads(CLASSES_FILE.read_text(encoding="utf-8"))


def class_ids() -> list[str]:
    return [c["id"] for c in load_classes()]


def load_manifest() -> dict[str, dict]:
    if not MANIFEST.exists():
        return {}
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def save_manifest(manifest: dict[str, dict]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=DATA, prefix=".manifest-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, MANIFEST)


def rel(path: Path) -> str:
    """Path relative to DATA, as stored in the manifest."""
    return Path(path).resolve().relative_to(DATA.resolve()).as_posix()


def data_path(relative: str) -> Path:
    """Absolute path for a manifest-relative path."""
    return DATA / relative

"""Apply review decisions in bulk (stage 4): python review/apply.py decisions.json [--dry-run]

decisions.json is a JSON list. Each entry names one record, either by id or by
contact-sheet position, and says what to do with it:

    [
      {"id": "commons-12345678", "status": "accepted"},
      {"sheet": "vw-golf-8-01", "index": 7, "status": "accepted", "view": "side", "colour": "GRA"},
      {"sheet": "vw-golf-8-01", "index": 8, "status": "rejected", "note": "zwei Autos"},
      {"id": "commons-23456789", "status": "rejected", "blur_ok": false, "note": "Kennzeichen lesbar"},
      {"id": "commons-34567890", "status": "accepted", "class_id": "vw-golf-7"}
    ]

status is required (accepted, rejected or pending). view, colour, class_id and
note default to the current values (the proposed labels unless a person
already changed them), i.e. what the contact sheet shows. blur_ok defaults to
an earlier human decision if there is one, else to true only when the blur
stage's leak check said "ok": for an image the check flagged (blur_check),
pass "blur_ok": true explicitly to make it exportable.

All entries are checked first; if any is invalid nothing is written.
"""
from __future__ import annotations

import argparse
import json
import sys

import reviewlib as rl
from reviewlib import common

ALLOWED = {"id", "sheet", "index", "status", "view", "colour", "class_id", "blur_ok", "note"}


def resolve(entry: dict, sheets: dict[str, dict]) -> str:
    """The record id an entry refers to."""
    rec_id = entry.get("id")
    if "sheet" in entry or "index" in entry:
        if "sheet" not in entry or "index" not in entry:
            raise ValueError("give both sheet and index")
        name = str(entry["sheet"])
        if name not in sheets:
            sheets[name] = rl.load_sheet_index(name)
        sheet_id = sheets[name]["ids"].get(str(entry["index"]))
        if not sheet_id:
            raise ValueError(f"sheet {name} has no index {entry['index']}")
        if rec_id and rec_id != sheet_id:
            raise ValueError(f"id {rec_id} does not match {name} #{entry['index']} ({sheet_id})")
        rec_id = sheet_id
    if not rec_id:
        raise ValueError("needs id, or sheet and index")
    return rec_id


def changes_for(entry: dict, rec: dict) -> dict:
    changes = {k: entry[k] for k in ("status", "view", "colour", "class_id", "note") if k in entry}
    if "blur_ok" in entry:
        changes["blur_ok"] = entry["blur_ok"]
    elif entry.get("status") == "accepted":
        earlier = (rec.get("review") or {}).get("blur_ok")
        changes["blur_ok"] = earlier if earlier is not None else (rec.get("blur") or {}).get("check") == "ok"
    return changes


def main() -> None:
    ap = argparse.ArgumentParser(description="Apply review decisions from a JSON file.")
    ap.add_argument("decisions", help="JSON list of decisions")
    ap.add_argument("--dry-run", action="store_true", help="check and print, write nothing")
    args = ap.parse_args()

    with open(args.decisions, encoding="utf-8") as f:
        entries = json.load(f)
    if not isinstance(entries, list):
        sys.exit("decisions file must be a JSON list")
    manifest = common.load_manifest()
    sheets: dict[str, dict] = {}
    planned: dict[str, dict] = {}
    errors, warnings = [], []
    for n, entry in enumerate(entries, 1):
        where = f"entry {n}"
        try:
            if not isinstance(entry, dict):
                raise ValueError("must be an object")
            unknown = set(entry) - ALLOWED
            if unknown:
                raise ValueError(f"unknown keys {', '.join(sorted(unknown))}")
            if "status" not in entry:
                raise ValueError("status is required")
            rec_id = resolve(entry, sheets)
            where = f"entry {n} ({rec_id})"
            rec = manifest.get(rec_id)
            if rec is None:
                raise ValueError("no such record in the manifest")
            if rec_id in planned:
                raise ValueError("record appears twice")
            review = rl.updated(rec, changes_for(entry, rec))
        except (ValueError, KeyError) as exc:
            errors.append(f"{where}: {exc}")
            continue
        before = rl.current(rec)
        if "review" in rec and before["status"] != "pending" and before["status"] != review["status"]:
            warnings.append(f"{rec_id}: was {before['status']}, now {review['status']}")
        if review["status"] == "accepted" and review["blur_ok"] is not True:
            warnings.append(f"{rec_id}: accepted but blur_ok is false, so it will not be exported"
                            + (" (blur check flagged it; pass blur_ok: true after checking)"
                               if "blur_ok" not in entry else ""))
        planned[rec_id] = review

    for e in errors:
        print("ERROR", e, file=sys.stderr)
    if errors:
        sys.exit(f"{len(errors)} invalid entries; nothing written")
    for rec_id, review in planned.items():
        before = rl.current(manifest[rec_id])
        diff = [f"{k} {before[k]!r}->{review[k]!r}" for k in rl.REVIEW_FIELDS
                if k != "status" and before[k] != review[k]]
        print(f"{rec_id}: {before['status']} -> {review['status']}" + (f"  ({', '.join(diff)})" if diff else ""))
    for w in warnings:
        print("WARNING", w)
    counts = {s: sum(r["status"] == s for r in planned.values()) for s in rl.STATUSES}
    summary = ", ".join(f"{n} {s}" for s, n in counts.items() if n)
    if args.dry_run:
        print(f"dry run: would apply {len(planned)} decisions ({summary})")
        return
    for rec_id, review in planned.items():
        manifest[rec_id]["review"] = review
    if planned:
        common.save_manifest(manifest)
    print(f"applied {len(planned)} decisions ({summary})")


if __name__ == "__main__":
    main()

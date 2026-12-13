"""Print review progress (stage 4): python review/status.py [--json]"""
from __future__ import annotations

import argparse
import json

import reviewlib as rl
from reviewlib import common


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="print the numbers as JSON")
    args = ap.parse_args()
    manifest = common.load_manifest()
    prog = rl.progress(manifest)
    if args.json:
        print(json.dumps(prog, ensure_ascii=False, indent=1))
        return
    if not manifest:
        print(f"no records in {common.MANIFEST}")
        return
    head = f"{'class':<18}{'total':>6}{'accept':>8}{'reject':>8}{'pending':>8}{'flagged':>8}{'export':>8}"
    print(head)
    print("-" * len(head))
    tot = {k: 0 for k in ("total", "accepted", "rejected", "pending", "pending_flagged", "exportable")}
    for cid, p in prog.items():
        print(f"{cid:<18}{p['total']:>6}{p['accepted']:>8}{p['rejected']:>8}{p['pending']:>8}"
              f"{p['pending_flagged']:>8}{p['exportable']:>8}")
        for k in tot:
            tot[k] += p[k]
    print("-" * len(head))
    print(f"{'all':<18}{tot['total']:>6}{tot['accepted']:>8}{tot['rejected']:>8}{tot['pending']:>8}"
          f"{tot['pending_flagged']:>8}{tot['exportable']:>8}")
    done = tot["accepted"] + tot["rejected"]
    print(f"\nreviewed {done}/{tot['total']} ({100 * done / max(1, tot['total']):.0f} %); "
          "flagged = pending with flags; export = accepted with blur_ok")
    print("\naccepted per view and colour:")
    for cid, p in prog.items():
        if not p["accepted"]:
            continue
        views = " ".join(f"{v}:{n}" for v, n in p["views"].items())
        colours = " ".join(f"{c}:{n}" for c, n in p["colours"].items() if n)
        print(f"  {cid:<18}{views}\n  {'':<18}{colours}")


if __name__ == "__main__":
    main()

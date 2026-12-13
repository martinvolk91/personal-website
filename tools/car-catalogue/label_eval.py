"""Compare label.py's proposals with hand-made ground truth (development aid).

    python label_eval.py TRUTH.json [--manifest MANIFEST.json] [-v]

TRUTH.json maps image id -> {"usable": bool, "view": view|null, "colour": code|null,
"borderline": bool (optional), "true_class": class id (optional, if the Commons
category is wrong), "note": "..."}. The manifest defaults to common.MANIFEST, so
point CAR_CATALOGUE_DATA at a scratch copy to evaluate a dev sample. View and
colour are scored on the truly usable images only.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import common


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("truth", type=Path)
    ap.add_argument("--manifest", type=Path, default=common.MANIFEST)
    ap.add_argument("-v", "--verbose", action="store_true", help="list every disagreement")
    args = ap.parse_args(argv)
    man = json.loads(args.manifest.read_text(encoding="utf-8"))
    truth = json.loads(args.truth.read_text(encoding="utf-8"))

    n = Counter()
    usable_conf, view_conf, colour_conf = Counter(), Counter(), Counter()
    errors, wrong_class, flagged_right_class = [], [], []
    for rid, t in truth.items():
        lab = (man.get(rid) or {}).get("labels")
        if not lab:
            errors.append(f"MISSING {rid}: no labels")
            continue
        borderline = t.get("borderline", False)
        ok = lab["usable"] == t["usable"]
        n["u"] += 1
        n["u_ok"] += ok
        if not borderline:
            n["u_clear"] += 1
            n["u_clear_ok"] += ok
            usable_conf[(t["usable"], lab["usable"])] += 1
        if not ok:
            errors.append(f"USABLE {rid}: truth {t['usable']}, label {lab['usable']} ({lab['usable_score']}, "
                          f"{lab['reject_reason']}){' borderline' if borderline else ''}")
        if t["usable"] and t.get("view") and lab["view"]:
            right = lab["view"] == t["view"]
            flagged = any(f in lab["flags"] for f in ("view_disagree", "low_view_conf"))
            n["v"] += 1
            n["v_ok"] += right
            n["v_wrong_flagged"] += (not right) and flagged
            n["v_right_flagged"] += right and flagged
            view_conf[(t["view"], lab["view"])] += 1
            if not right:
                errors.append(f"VIEW {rid}: truth {t['view']}, label {lab['view']} ({lab['view_conf']})"
                              f"{' flagged' if flagged else ''} {t.get('note', '')}")
        if t["usable"] and t.get("colour") and lab["colour"]:
            right = lab["colour"] == t["colour"]
            flagged = "colour_uncertain" in lab["flags"]
            n["c"] += 1
            n["c_ok"] += right
            n["c_alt_ok"] += right or t["colour"] in lab["colour_alternatives"]
            n["c_wrong_flagged"] += (not right) and flagged
            n["c_right_flagged"] += right and flagged
            colour_conf[(t["colour"], lab["colour"])] += 1
            if not right:
                errors.append(f"COLOUR {rid}: truth {t['colour']}, label {lab['colour']} ({lab['colour_conf']}, "
                              f"alternatives {lab['colour_alternatives']}){' flagged' if flagged else ''} "
                              f"{t.get('note', '')}")
        true_class = t.get("true_class")
        if true_class and true_class != man[rid]["class_id"]:
            wrong_class.append(f"{rid} ({lab['class_outlier']})")
        elif lab["class_outlier"] >= 0.5:
            flagged_right_class.append(f"{rid} ({lab['class_outlier']}, {'usable' if lab['usable'] else 'unusable'})")

    def off(c: Counter) -> str:
        return ", ".join(f"{a}->{b} {k}" for (a, b), k in c.items() if a != b) or "none"

    print(f"usable: {n['u_ok']}/{n['u']}; without borderline cases {n['u_clear_ok']}/{n['u_clear']} "
          f"(truth->label {off(usable_conf)})")
    print(f"view:   {n['v_ok']}/{n['v']} (errors flagged {n['v_wrong_flagged']}, correct but flagged "
          f"{n['v_right_flagged']}; confusions {off(view_conf)})")
    print(f"colour: {n['c_ok']}/{n['c']} top-1, {n['c_alt_ok']}/{n['c']} within alternatives (errors flagged "
          f"{n['c_wrong_flagged']}, correct but flagged {n['c_right_flagged']}; confusions {off(colour_conf)})")
    print(f"class:  wrong-class images and their class_outlier: {', '.join(wrong_class) or 'none'}; "
          f"right class but class_outlier >= 0.5: {', '.join(flagged_right_class) or 'none'}")
    if args.verbose and errors:
        print("\n".join(errors))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

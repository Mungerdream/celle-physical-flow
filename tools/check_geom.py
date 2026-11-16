"""Geometry self-check of the LEF/DEF pin model: every pin must land inside its
own instance footprint.

This catches the one class of bug the orientation unit tests cannot catch on
real data: a transform that is self-consistent but wrong for the actual cell
(e.g. not transposing w/h for W/E cells).  A wrong transform pushes pins outside
the placed footprint, or collapses the spread along one axis.

    python tools/check_geom.py --def 6_final.def --lef merged.lef [--json out.json]

Reported per orientation: n pins, n outside the footprint (with 1 nm slack),
max overshoot in nm.  Non-zero overshoot means our transform disagrees with the
placement, and the density map cannot be trusted.
"""
import argparse
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lefdef


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--def", dest="def_path", required=True)
    ap.add_argument("--lef", dest="lef", action="append", required=True)
    ap.add_argument("--json", default=None)
    ap.add_argument("--slack-nm", type=float, default=1.0)
    ap.add_argument("--ignore-pins", default="VNB,VPB",
                    help="pins that legitimately straddle the cell boundary in this PDK")
    a = ap.parse_args()
    ignore = set(p.strip() for p in a.ignore_pins.split(",") if p.strip())

    macros = {}
    for lp in a.lef:
        macros.update(lefdef.parse_lef(lp))
    d = lefdef.parse_def(a.def_path)
    dbu = d["dbu"]

    per = defaultdict(lambda: {"n": 0, "out": 0, "max_over_nm": 0.0})
    ignored = defaultdict(int)
    worst = None
    missing_master = 0
    for inst in d["insts"]:
        m = macros.get(inst.master)
        if m is None:
            missing_master += 1
            continue
        swap = inst.orient[-1] in ("W", "E")
        fw = (m.h if swap else m.w) * dbu
        fh = (m.w if swap else m.h) * dbu
        st = per[inst.orient]
        for pname in m.pins:
            if pname in ignore:
                ignored[inst.orient] += 1
                continue
            px, py = lefdef.pin_abs(inst, m, pname, dbu)
            lx, ly = px - inst.x, py - inst.y
            over = max(-lx, -ly, lx - fw, ly - fh)
            st["n"] += 1
            if over > a.slack_nm:
                st["out"] += 1
                if over > st["max_over_nm"]:
                    st["max_over_nm"] = over
                if worst is None or over > worst["over_nm"]:
                    worst = {"inst": inst.name, "master": inst.master, "orient": inst.orient,
                             "pin": pname, "local": [round(lx / dbu, 3), round(ly / dbu, 3)],
                             "footprint_um": [round(fw / dbu, 3), round(fh / dbu, 3)],
                             "over_nm": round(over, 3)}

    total = sum(v["n"] for v in per.values())
    out = sum(v["out"] for v in per.values())
    rep = {
        "def": a.def_path,
        "insts": len(d["insts"]),
        "missing_masters": missing_master,
        "pins_checked": total,
        "pins_outside": out,
        "pins_ignored_well": dict(ignored),
        "worst": worst,
        "per_orient": {k: {"n": v["n"], "out": v["out"],
                           "max_over_nm": round(v["max_over_nm"], 3)}
                       for k, v in sorted(per.items())},
        "pass": out == 0,
    }
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=1)
    sys.exit(0 if rep["pass"] else 3)


if __name__ == "__main__":
    main()

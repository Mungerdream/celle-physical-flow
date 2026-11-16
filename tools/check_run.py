"""Three checks on one run directory, before its row is allowed into runs.csv.

    1. cell count : DEF COMPONENTS (minus fill/tap) == mapped netlist cell count
    2. area       : core area recomputed from the DEF ROWS == 6_report.json core area
    3. artifacts  : timing report non-empty, status field resolvable

    python tools/check_run.py --rundir runs/sky130_full_adder128_s1 [--site-height 2.72]
    exit 0 = all checks pass, 1 = a check failed, 2 = inputs missing
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lefdef
from collect import find_first, find_json, load_json, count_netlist_cells, parse_synth_area


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rundir", required=True)
    ap.add_argument("--site-height", type=float, default=2.72)
    ap.add_argument("--tol-pct", type=float, default=0.5)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    root = a.rundir
    res = {"rundir": root, "checks": {}}

    defp = find_first(root, ["6_final.def"])
    if not defp:
        print("MISSING 6_final.def under", root)
        return 2
    rpt = load_json(find_json(root, "6_report.json"))
    if not rpt:
        print("MISSING 6_report.json under", root)
        return 2

    d = lefdef.parse_def(defp)
    dbu = d["dbu"]
    fill = rpt.get("finish__design__instance__count__class:fill_cell", 0) or 0
    tap = rpt.get("finish__design__instance__count__class:tap_cell", 0) or 0
    stdcells_def = len(d["insts"]) - int(fill) - int(tap)
    netlist = count_netlist_cells(root)
    res["checks"]["cells"] = {
        "def_components": len(d["insts"]),
        "fill": fill, "tap": tap,
        "def_stdcells": stdcells_def,
        "netlist_cells": netlist,
        "pass": netlist is not None and netlist == stdcells_def,
    }

    rb = lefdef.rows_bbox(d["rowlist"], site_h=a.site_height * dbu)
    core_rep = rpt.get("finish__design__core__area")
    if rb and core_rep:
        rows_area = (rb[2] - rb[0]) / float(dbu) * (rb[3] - rb[1]) / float(dbu)
        delta = 100.0 * (rows_area - float(core_rep)) / float(core_rep)
        res["checks"]["area"] = {
            "rows_area_um2": round(rows_area, 3),
            "report_core_area_um2": core_rep,
            "delta_pct": round(delta, 4),
            "pass": abs(delta) <= a.tol_pct,
        }
    else:
        res["checks"]["area"] = {"pass": False, "reason": "no ROWS or no report core area"}

    fin = find_first(root, ["6_finish.rpt"])
    wns = rpt.get("finish__timing__setup__ws")
    timing_ok = bool(fin) and os.path.getsize(fin) > 0 and wns is not None
    res["checks"]["artifacts"] = {
        "finish_report": fin,
        "finish_report_bytes": os.path.getsize(fin) if fin else 0,
        "wns": wns,
        "drc_errors": load_json(find_json(root, "5_2_route.json")).get(
            "detailedroute__route__drc_errors"),
        "pass": timing_ok,
    }
    logic, _ = parse_synth_area(root)
    res["checks"]["artifacts"]["logic_area"] = logic

    res["pass"] = all(c.get("pass") for c in res["checks"].values())
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())

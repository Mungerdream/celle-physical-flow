"""Merge sweep_report rows.json outputs into one runs-sweep.csv (append/patch by run key)."""
import csv
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "runs-sweep.csv")

FIELDS = ["design", "lib", "util_asked", "status", "area_logic", "area_layout", "eff_util",
          "drc_errors", "cells_stdcell", "composite_share", "pin_density",
          "pin_density_p95", "pin_density_max", "notes", "run_id"]


def load():
    rows = []
    for p in glob.glob(os.path.join(ROOT, "_runs_sweep_*", "rows.json")) + \
             glob.glob(os.path.join(ROOT, "_runs_shrink_logs", "rows.json")):
        try:
            rows.extend(json.load(open(p, encoding="utf-8")))
        except (json.JSONDecodeError, OSError) as e:
            print("skip", p, e)
    return rows


def main():
    rows = load()
    # newest wins for duplicated (design, lib, util)
    key = lambda r: (r.get("design"), r.get("lib"), r.get("util_asked"))
    dedup = {}
    for r in rows:
        if r.get("design") and r.get("util_asked") is not None:
            dedup[key(r)] = r
    rows = sorted(dedup.values(), key=lambda r: (r["design"], r["lib"], r["util_asked"]))
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            r = dict(r)
            r["eff_util"] = r.get("util")
            w.writerow(r)
    print("wrote", OUT, len(rows), "rows")
    for r in rows:
        print("%-9s %-5s %-3s %-7s logic=%-10s core=%-10s eff=%-8s drc=%-4s comp=%s" % (
            r.get("design"), r.get("lib"), r.get("util_asked"), r.get("status"),
            r.get("area_logic"), r.get("area_layout"), r.get("util"),
            r.get("drc_errors"), r.get("composite_share")))


if __name__ == "__main__":
    main()

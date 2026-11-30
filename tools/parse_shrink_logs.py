"""Parse the shrink-sweep job logs into a table + eta, no artifacts needed."""
import glob
import json
import os
import re
import sys

D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_runs_shrink_logs")
TS = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ?")


def clean(txt):
    return "\n".join(TS.sub("", ln) for ln in txt.splitlines())


rows = []
for p in sorted(glob.glob(os.path.join(D, "shrink__*.log"))):
    # job log name -> shrink__<design>__<preset>__<util>_.log
    parts = os.path.basename(p).replace(".log", "").split("__")
    design, preset, util = parts[1], parts[2], int(parts[3].strip("_"))
    txt = clean(open(p, encoding="utf-8", errors="replace").read())
    cand = None
    for m in re.finditer(r'\{\s*\n\s*"run_id".*?\n\}', txt, re.S):
        cand = m.group(0)
    if not cand:
        rows.append(dict(design=design, lib=preset, util=util, status="no-row"))
        continue
    r = json.loads(cand)
    r["util_asked"] = util
    r["design"] = design
    r["lib"] = preset
    rows.append(r)

rows.sort(key=lambda r: (r["design"], r["lib"], r["util_asked"]))
json.dump(rows, open(os.path.join(D, "rows.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)

hdr = ("design", "lib", "util", "status", "core", "area_logic", "eff_util", "drc", "cells", "comp%")
print("%-9s %-5s %4s %7s %10s %10s %8s %4s %7s %6s" % hdr)
for r in rows:
    print("%-9s %-5s %4d %7s %10s %10s %8s %4s %7s %6s" % (
        r.get("design"), r.get("lib"), r.get("util_asked"), r.get("status"),
        r.get("area_layout"), r.get("area_logic"), r.get("util"), r.get("drc_errors"),
        r.get("cells_stdcell"), r.get("composite_share")))

print("\n== eta from this sweep (full vs basic at same util) ==")
by = {}
for r in rows:
    by[(r.get("design"), r.get("util_asked"), r.get("lib"))] = r
for (d, u, lib) in sorted(by):
    if lib != "full":
        continue
    a = by.get((d, u, "basic"))
    if not a:
        continue
    try:
        dl = (float(by[(d, u, "full")]["area_logic"]) - float(a["area_logic"])) / float(a["area_logic"])
        dv = (float(by[(d, u, "full")]["area_layout"]) - float(a["area_layout"])) / float(a["area_layout"])
    except (TypeError, ValueError, ZeroDivisionError, KeyError):
        continue
    eta = dv / dl if dl else float("nan")
    print("%-9s util=%-3d dLogic=%+7.3f%% dLayout=%+7.3f%%  eta=%.3f" % (d, u, dl * 100, dv * 100, eta))

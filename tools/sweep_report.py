"""Report an ORFS shrink sweep from job logs alone (no 700 MB artifact download).

    python tools/sweep_report.py 46359614295

Job names look like `shrinkup (priority, basic, 60)`; each job log carries the
pretty-printed runs.csv row from tools/collect.py, plus the inventory grep of
finish__design__core__area / detailedroute__route__drc_errors.
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh_api as g

TS = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ?")
JOB = re.compile(r"\(([a-z0-9_]+),\s*([a-z-]+),\s*(\d+)\)")


def clean(txt):
    return "\n".join(TS.sub("", ln) for ln in txt.splitlines())


def fetch(run_id, cache_dir):
    os.makedirs(cache_dir, exist_ok=True)
    jobs = g.call("/repos/%s/actions/runs/%s/jobs?per_page=100" % (g.REPO, run_id))["jobs"]
    todo = [j for j in jobs if j["status"] != "completed"]
    if todo:
        print("still running: %d/%d jobs" % (len(todo), len(jobs)))
    out = []
    for j in jobs:
        key = re.sub(r"[^A-Za-z0-9_.-]", "_", j["name"])
        p = os.path.join(cache_dir, key + ".log")
        if not (os.path.exists(p) and os.path.getsize(p) > 1000):
            try:
                blob = g.call("/repos/%s/actions/jobs/%d/logs" % (g.REPO, j["id"]), raw=True)
            except SystemExit as e:
                print("log fetch failed", j["name"], e)
                continue
            open(p, "w", encoding="utf-8").write(blob.decode("utf-8", "replace"))
    return jobs


def rows_from_logs(cache_dir, job_names):
    rows = []
    # map sanitized log filename -> (design, lib, util) taken from the *job name*
    # (artifact/log filenames lose the parentheses, so never parse those)
    keys = {}
    for n in job_names:
        m = JOB.search(n)
        if m:
            keys[re.sub(r"[^A-Za-z0-9_.-]", "_", n) + ".log"] = (m.group(1), m.group(2), int(m.group(3)))
    for p in sorted(glob.glob(os.path.join(cache_dir, "*.log"))):
        name = os.path.basename(p)
        if os.path.getsize(p) < 500:
            continue  # cached BlobNotFound / not-yet-uploaded stub
        design, preset, util = keys.get(name, (None, None, None))
        txt = clean(open(p, encoding="utf-8", errors="replace").read())
        cand = None
        for mm in re.finditer(r'\{\s*\n\s*"run_id".*?\n\}', txt, re.S):
            cand = mm.group(0)
        r = {}
        if cand:
            try:
                r = json.loads(cand)
            except json.JSONDecodeError:
                r = {}
        else:
            # flow failed before collect.py -> keep the failure, not a blank
            if "MAKE_FAILED" in txt:
                errm = re.findall(r"\[ERROR[^\n]*|ERROR:[^\n]*", txt)
                r = dict(status="fail", notes=(errm[-1][:200] if errm else "flow_failed"))
        if not r:
            continue
        r.update(design=design, lib=preset, util_asked=util)
        rows.append(r)
    return rows


def main():
    run_id = sys.argv[1]
    cache_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "_runs_sweep_" + run_id)
    jobs = fetch(run_id, cache_dir)
    rows = rows_from_logs(cache_dir, [j["name"] for j in jobs])
    rows.sort(key=lambda r: (r.get("design") or "", r.get("lib") or "", r.get("util_asked") or 0))
    json.dump(rows, open(os.path.join(cache_dir, "rows.json"), "w", encoding="utf-8"),
              indent=1, ensure_ascii=False)

    print("%-9s %-5s %4s %7s %10s %10s %8s %5s %6s %6s" % (
        "design", "lib", "util", "status", "core_um2", "logic_um2", "eff_util", "drc", "cells", "comp%"))
    for r in rows:
        print("%-9s %-5s %4s %7s %10s %10s %8s %5s %6s %6s" % (
            r.get("design"), r.get("lib"), r.get("util_asked"), r.get("status"),
            r.get("area_layout"), r.get("area_logic"), r.get("util"), r.get("drc_errors"),
            r.get("cells_stdcell"), r.get("composite_share")))

    by = {(r.get("design"), r.get("util_asked"), r.get("lib")): r for r in rows}
    print("\n== eta (full vs basic, same util) and boundary ==")
    designs = sorted({r.get("design") for r in rows if r.get("design")})
    for d in designs:
        utils = sorted({u for (dd, u, _l) in by if dd == d and u is not None})
        last_ok = {}
        for u in utils:
            for lib in ("basic", "full"):
                r = by.get((d, u, lib))
                if r and r.get("status") == "success" and str(r.get("drc_errors")) in ("0", "0.0"):
                    last_ok[lib] = (u, r.get("area_layout"))
                elif r:
                    print("  %-9s %-5s util=%-3d BREAK  status=%s drc=%s %s" % (
                        d, lib, u, r.get("status"), r.get("drc_errors"), str(r.get("notes"))[:70]))
            a, f = by.get((d, u, "basic")), by.get((d, u, "full"))
            if not (a and f) or not a.get("area_layout") or not f.get("area_layout"):
                continue
            try:
                dl = (float(f["area_logic"]) - float(a["area_logic"])) / float(a["area_logic"])
                dv = (float(f["area_layout"]) - float(a["area_layout"])) / float(a["area_layout"])
            except (TypeError, ValueError, ZeroDivisionError):
                continue
            eta = dv / dl if dl else float("nan")
            print("  %-9s util=%-3d dLogic=%+7.3f%% dLayout=%+7.3f%%  eta=%.3f" % (d, u, dl * 100, dv * 100, eta))
        for lib, v in last_ok.items():
            print("  -> %-9s %-5s last DRC=0: util=%s core=%s um2" % (d, lib, v[0], v[1]))


if __name__ == "__main__":
    main()

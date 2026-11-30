"""Read bgroup-shrink job logs and rebuild the shrink table without downloading artifacts.

Each shrink job runs tools/collect.py which pretty-prints the runs.csv row as JSON
right before appending it, so the numbers are recoverable from plain job logs
(a few hundred KB) instead of the ~700 MB of DEF/GDS artifacts.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh_api as g

RUN = "43875233698"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_runs_shrink_logs")

jobs = g.call("/repos/%s/actions/runs/%s/jobs?per_page=100" % (g.REPO, RUN))["jobs"]
os.makedirs(OUT, exist_ok=True)
print("jobs:", len(jobs))

rows = []
for j in jobs:
    name = j["name"]
    path = os.path.join(OUT, re.sub(r"[^A-Za-z0-9_.-]", "_", name) + ".log")
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        txt = open(path, "r", encoding="utf-8", errors="replace").read()
    else:
        try:
            blob = g.call("/repos/%s/actions/jobs/%d/logs" % (g.REPO, j["id"]), raw=True)
            txt = blob.decode("utf-8", "replace")
        except SystemExit as e:
            print("log fail", name, e)
            continue
        with open(path, "w", encoding="utf-8") as f:
            f.write(txt)
    print("%-34s %s %8.1f KB" % (name, j["conclusion"], len(txt) / 1024.0))

    # find the last JSON object printed by collect.py
    cand = None
    for m in re.finditer(r'\{\s*\n\s*"run_id".*?\n\}', txt, re.S):
        cand = m.group(0)
    if cand:
        try:
            rows.append(json.loads(cand))
        except json.JSONDecodeError:
            print("  json parse failed", name)

with open(os.path.join(OUT, "rows.json"), "w", encoding="utf-8") as f:
    json.dump(rows, f, indent=1, ensure_ascii=False)
print("parsed rows:", len(rows))
for r in rows:
    print(r.get("design"), r.get("lib"), r.get("notes"), r.get("status"),
          r.get("area_logic"), r.get("area_layout"), r.get("drc_errors"),
          r.get("composite_share"))

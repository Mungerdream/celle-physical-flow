"""Rebuild run rows from Actions *job logs* instead of artifacts.

Why: artifacts have a storage quota (free tier 500 MB) and a full quota silently
kills the upload step, losing the whole run's data.  Job logs are free, retained
for 90 days, and `tools/collect.py` prints every row as JSON before appending it,
so the logs carry the same information.

    python tools/rows_from_logs.py 46394638076 -o _recovered/runs.csv

Each log is scanned for
  * pretty-printed JSON objects that contain a "run_id" key  -> one CSV row
  * `[ERROR XXX-nnnn] message` lines                        -> failure reason
and the reason is written into the row's `notes` when the row has status=fail
and an empty notes field.
"""
import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh_api as g

TS = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z ?")
ERR = re.compile(r"\[ERROR ([A-Z]+-\d+)\] (.+)$")


def clean(txt):
    return "\n".join(TS.sub("", ln) for ln in txt.splitlines())


def json_blocks(txt):
    """Yield every top-level {...} block that parses as JSON."""
    i = 0
    n = len(txt)
    while True:
        i = txt.find("\n{", i)
        if i < 0:
            return
        i += 1
        depth = 0
        j = i
        while j < n:
            if txt[j] == "{":
                depth += 1
            elif txt[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        blob = txt[i:j + 1]
        try:
            obj = json.loads(blob)
        except Exception:
            i = j + 1
            continue
        if isinstance(obj, dict) and "run_id" in obj:
            yield obj
        i = j + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_id")
    ap.add_argument("-o", "--out", default="runs-from-logs.csv")
    ap.add_argument("--jobs", default="", help="only job names containing this substring")
    a = ap.parse_args()

    jobs = g.call("/repos/%s/actions/runs/%s/jobs?per_page=100" % (g.REPO, a.run_id))["jobs"]
    rows = []
    for job in jobs:
        if a.jobs and a.jobs not in job["name"]:
            continue
        if job["status"] != "completed":
            continue
        try:
            raw = g.call("/repos/%s/actions/jobs/%d/logs" % (g.REPO, job["id"]), raw=True)
        except SystemExit as e:
            print("  log unavailable: %s (%s)" % (job["name"], e))
            continue
        txt = clean(raw.decode("utf-8", "replace"))
        # last error seen before each row tells us why a fail row failed
        errs = [(m.start(), m.group(1), m.group(2)) for m in ERR.finditer(txt)]
        got = 0
        for obj in json_blocks(txt):
            pos = txt.find(obj["run_id"])
            why = ""
            for p, code, msg in errs:
                if p < pos:
                    why = "%s %s" % (code, msg[:100])
            if obj.get("status") == "fail" and not obj.get("notes"):
                obj["notes"] = why
            elif obj.get("status") == "fail" and why:
                obj["notes"] = (obj.get("notes") or "") + " | " + why
            rows.append(obj)
            got += 1
        print("  %-34s %2d rows%s" % (job["name"][:34], got,
                                      ("  <- " + job["conclusion"]) if job["conclusion"] != "success" else ""))

    if not rows:
        print("no rows found", file=sys.stderr)
        return 2
    fields = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    for r in rows:
        for k in fields:
            r.setdefault(k, "")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print("wrote %d rows -> %s" % (len(rows), a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())

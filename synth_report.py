"""Merge synth-only rows into a 17-design logical-area table.

    python tools/synth_report.py synth-all.csv          # after merging artifacts
    python tools/synth_report.py --merge _synth17/*/synth.csv -o synth-all.csv

Outputs, per design: logic area for basic / full-lite / full, the reduction of
full vs basic, and the composite instance share in the full mapping.  This is the
screen that decides which designs are worth an expensive place-and-route run:
a library only pays off if the mapper actually instantiates the composite cells.
"""
import argparse
import csv
import glob
import os
import statistics
import sys


def load(paths):
    rows = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            rows += list(csv.DictReader(f))
    return rows


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="*", help="synth.csv files")
    ap.add_argument("--merge", nargs="*", default=None, help="glob(s) of synth.csv")
    ap.add_argument("-o", "--out", default="synth-all.csv")
    a = ap.parse_args()

    paths = list(a.csv)
    for g in (a.merge or []):
        paths += glob.glob(g)
    if not paths:
        print("no input", file=sys.stderr)
        return 2
    rows = load(paths)

    merged = {}
    for r in rows:
        merged[(r["design"], r["lib"])] = r
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            for k in sorted(merged):
                w.writerow(merged[k])

    designs = sorted({d for d, _ in merged})
    print("%-11s %11s %11s %11s %9s %9s %8s %s" % (
        "design", "basic", "full-lite", "full", "dlog_share", "dlog_full", "comp%", "status"))
    reds = []
    for d in designs:
        b = fnum((merged.get((d, "basic")) or {}).get("area_logic"))
        fl = fnum((merged.get((d, "full-lite")) or {}).get("area_logic"))
        fu = fnum((merged.get((d, "full")) or {}).get("area_logic"))
        comp = fnum((merged.get((d, "full")) or {}).get("composite_share"))
        st = []
        for lib in ("basic", "full-lite", "full"):
            r = merged.get((d, lib))
            if r is None or r.get("status") != "success":
                st.append(lib[0] + ":" + ((r or {}).get("status") or "missing"))
        if b and fu:
            red = (b - fu) / b * 100
            reds.append((d, red, comp or 0.0))
            print("%-11s %11.3f %11s %11.3f %9.2f%% %9.2f%% %7.1f%% %s" % (
                d, b, ("%.3f" % fl) if fl else "-", fu,
                ((b - fl) / b * 100) if fl else float("nan"), red, (comp or 0) * 100,
                ",".join(st) or "ok"))
        else:
            print("%-11s %11s %11s %11s %9s %9s %8s %s" % (
                d, b or "-", fl or "-", fu or "-", "-", "-", "-", ",".join(st) or "?"))
    if reds:
        v = [r[1] for r in reds]
        print()
        print("full vs basic logical area: median %.2f%%  mean %.2f%%  min %.2f%%  max %.2f%%  (n=%d)"
              % (statistics.median(v), statistics.mean(v), min(v), max(v), len(v)))
        used = [r for r in reds if r[2] >= 0.05]
        print("designs where the mapper uses composites (>=5%% of instances): %d — %s"
              % (len(used), ", ".join("%s(%.2f%%,comp %.1f%%)" % (d, red, c * 100)
                                      for d, red, c in sorted(used, key=lambda t: -t[1]))))
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

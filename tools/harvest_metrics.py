"""Harvest ORFS stage metrics + DONT_USE leak check inside the container.

Writes /out/metrics_all.json (merged stage dicts) and prints a short summary.
Leak check scans the final DEF for any instance of a cell on the dont-use list.
"""
import argparse
import glob
import json
import os
import re

WANT = ("core__area", "instance__area", "die__area", "cells__count", "setup__ws",
        "setup__tns", "power__total", "wirelength", "congestion", "utilization",
        "instance__count")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/out")
    ap.add_argument("--dontuse", default="/out/dontuse.txt")
    a = ap.parse_args()

    merged = {}
    stages = {}
    for p in sorted(glob.glob(os.path.join(a.out, "m", "**", "*.json"), recursive=True)):
        try:
            d = json.load(open(p, encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        if not isinstance(d, dict):
            continue
        stage = os.path.basename(p).replace(".json", "")
        stages[stage] = len(d)
        for k, v in d.items():
            merged[stage + "|" + k] = v

    out = os.path.join(a.out, "metrics_all.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=0)

    print("stages:", json.dumps(stages))
    print("--- selected metrics (last stage wins) ---")
    for w in WANT:
        hits = [(k, v) for k, v in merged.items() if w in k and isinstance(v, (int, float))]
        if hits:
            k, v = hits[-1]
            print(f"{w}\t{v}\t{k}")

    # ---- leak check on the final DEF ----
    du = set()
    if os.path.exists(a.dontuse):
        du = set(open(a.dontuse, encoding="utf-8").read().split())
    leaks = {}
    defs = glob.glob(os.path.join(a.out, "results", "**", "6_final.def"), recursive=True)
    for p in defs:
        txt = open(p, encoding="utf-8", errors="ignore").read()
        for c in du:
            n = len(re.findall(r"\b" + re.escape(c) + r"\b", txt))
            if n:
                leaks[c] = leaks.get(c, 0) + n
    print("DEF files:", len(defs), "| LEAK_CELLS:", len(leaks), json.dumps(leaks)[:600])
    with open(os.path.join(a.out, "leak_check.json"), "w", encoding="utf-8") as f:
        json.dump({"def_files": defs, "leaks": leaks}, f, indent=1)


if __name__ == "__main__":
    main()

"""Compute eta (area conduction rate) from runs.csv.

    python tools/eta_report.py runs.csv --design adder128 [--out eta.md]

eta is defined against the basic library, per design, same PDK / same
constraints / same CORE_UTILIZATION:

    dA_logic(lib)  = (A_logic_basic  - A_logic_lib)  / A_logic_basic
    dA_layout(lib) = (A_layout_basic - A_layout_lib) / A_layout_basic
    eta(lib)       = dA_layout(lib) / dA_logic(lib)

Only rows with status=success are used.  Everything is printed, including the
pin-density columns, so the eta-vs-density scatter can be drawn from the same
table.
"""
import argparse
import csv
import json
import sys


def fnum(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load(csv_path, design=None, seed=None):
    rows = []
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if design and r.get("design") != design:
                continue
            if seed and str(r.get("seed")) != str(seed):
                continue
            if r.get("status") != "success":
                continue
            r["_logic"] = fnum(r.get("area_logic"))
            r["_layout"] = fnum(r.get("area_layout"))
            r["_dens"] = fnum(r.get("pin_density"))
            if r["_logic"] and r["_layout"]:
                rows.append(r)
    return rows


def compute(rows):
    base = [r for r in rows if r["lib"] == "basic"]
    if not base:
        raise SystemExit("no basic-library row: eta needs a baseline")
    b = base[0]
    out = []
    for r in rows:
        if r is b:
            continue
        dl = (b["_logic"] - r["_logic"]) / b["_logic"]
        da = (b["_layout"] - r["_layout"]) / b["_layout"]
        eta = (da / dl) if abs(dl) > 1e-12 else None
        out.append({
            "lib": r["lib"],
            "design": r.get("design"),
            "seed": r.get("seed"),
            "area_logic": r["_logic"],
            "area_layout": r["_layout"],
            "dA_logic_pct": round(100 * dl, 3),
            "dA_layout_pct": round(100 * da, 3),
            "eta": round(eta, 4) if eta is not None else None,
            "util": fnum(r.get("util")),
            "wns": fnum(r.get("wns")),
            "cells": r.get("cells_stdcell") or r.get("cells"),
            "wirelen": fnum(r.get("wirelen")),
            "drc": r.get("drc_errors"),
            "pin_density_mean": fnum(r.get("pin_density")),
            "pin_density_p95": fnum(r.get("pin_density_p95")),
            "pin_density_max": fnum(r.get("pin_density_max")),
        })
    return {"baseline": {"lib": "basic", "area_logic": b["_logic"],
                         "area_layout": b["_layout"],
                         "pin_density": b["_dens"]},
            "rows": out}


def to_markdown(res):
    b = res["baseline"]
    lines = ["## η 初值（基线 = basic 库，同一设计同一约束）", "",
             "| 库 | 逻辑面积 μm² | 版图核心区 μm² | Δ逻辑 | Δ版图 | η | 利用率 | WNS ns | 单元数 | 线长 μm | DRC | 引脚密度 pin/μm² (mean/p95/max) |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    lines.append("| basic | %.1f | %.1f | — | — | 1.000 | — | — | — | — | — | %s |"
                 % (b["area_logic"], b["area_layout"],
                    "%.4f" % b["pin_density"] if b["pin_density"] else "—"))
    for r in res["rows"]:
        lines.append("| %s | %.1f | %.1f | %+.1f%% | %+.1f%% | %s | %s | %s | %s | %s | %s | %s |" % (
            r["lib"], r["area_logic"], r["area_layout"], r["dA_logic_pct"], r["dA_layout_pct"],
            "%.3f" % r["eta"] if r["eta"] is not None else "—",
            "%.2f" % r["util"] if r["util"] else "—",
            "%.3f" % r["wns"] if r["wns"] is not None else "—",
            r["cells"] or "—",
            "%.0f" % r["wirelen"] if r["wirelen"] else "—",
            r["drc"] or "—",
            "%s / %s / %s" % (
                "%.4f" % r["pin_density_mean"] if r["pin_density_mean"] else "—",
                "%.4f" % r["pin_density_p95"] if r["pin_density_p95"] else "—",
                "%.4f" % r["pin_density_max"] if r["pin_density_max"] else "—")))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--design", default=None)
    ap.add_argument("--seed", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    rows = load(a.csv, a.design, a.seed)
    res = compute(rows)
    md = to_markdown(res)
    print(md)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(md + "\n")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

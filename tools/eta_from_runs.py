"""eta and k from collected run rows (CSV), independent of job logs.

    python tools/eta_from_runs.py "_ladder/*/runs.csv" -o runs-ladder.csv

For each (design, lib): the endpoint is the largest util whose row says
status=success and drc_errors=0.  Then

    k(design, lib) = area_layout(endpoint) / area_logic(endpoint)
    eta = dA_layout / dA_logic   (both negative when the library saves area)

eta is the fraction of a logical-area saving that survives into layout area:
eta = 1 means all of it, eta < 1 means the layout saved less, eta > 1 means the
layout saved more than the logic did (possible through floorplan quantisation).
Both "own endpoint" and "same util" flavours are printed; only the own-endpoint
one is a physical statement, the same-util one is a control.
"""
import argparse
import csv
import glob
import os
import re
import sys


U_IN_NOTES = re.compile("u=([0-9]+)")


def asked_util(r):
    """Requested CORE_UTILIZATION.  collect.py writes the *achieved* instance
    utilisation in `util`; the requested one only exists in runs-sweep.csv
    (`util_asked`) or in the notes string `ladder u=NN ...`."""
    u = fnum(r.get("util_asked"))
    if u is not None:
        return u
    m = U_IN_NOTES.search(r.get("notes") or "")
    return float(m.group(1)) if m else None


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def ok(row):
    return (row.get("status") == "success"
            and (row.get("drc_errors") in ("0", "0.0", "")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csvs", nargs="+")
    ap.add_argument("-o", "--out", default="runs-merged.csv")
    a = ap.parse_args()

    paths = []
    for p in a.csvs:
        paths += glob.glob(p) if any(c in p for c in "*?[") else [p]
    rows = []
    for p in paths:
        with open(p, encoding="utf-8", errors="replace") as f:
            rows += list(csv.DictReader(f))
    if not rows:
        print("no rows", file=sys.stderr)
        return 2

    fields = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    for r in rows:
        for k in fields:
            r.setdefault(k, "")
    with open(a.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print("merged %d rows -> %s" % (len(rows), a.out))

    # endpoint per (design, lib)
    best = {}
    for r in rows:
        d, lib = r["design"], r["lib"]
        u = asked_util(r)
        if u is None or not ok(r):
            continue
        if d not in best or (u, ) > (best[d].get(lib, {}).get("u", -1), ):
            pass
        cur = best.setdefault(d, {}).get(lib)
        if cur is None or u > cur["u"]:
            best[d][lib] = {"u": u, "row": r}

    print("\n%-11s %-6s %4s %11s %11s %8s %7s %7s" % (
        "design", "lib", "util", "A_logic", "A_layout", "k", "comp%", "DRC"))
    for d in sorted(best):
        for lib in ("basic", "full-lite", "full"):
            e = best[d].get(lib)
            if not e:
                continue
            r = e["row"]
            al, av = fnum(r.get("area_logic")), fnum(r.get("area_layout"))
            k = (av / al) if (al and av) else None
            print("%-11s %-6s %4.0f %11.3f %11.1f %8s %7s %7s" % (
                d, lib, e["u"], al or 0, av or 0,
                ("%.4f" % k) if k else "-",
                ("%.1f" % (100 * (fnum(r.get("composite_share")) or 0))),
                r.get("drc_errors")))

    print("\n== eta = dA_logic / dA_layout  (basic -> full)")
    print("%-11s %9s %9s %7s | %9s %9s %7s" % (
        "design", "dlog_same", "dlay_same", "eta", "dlog_own", "dlay_own", "eta_own"))
    etas = []
    for d in sorted(best):
        b, f = best[d].get("basic"), best[d].get("full")
        if not b or not f:
            continue
        bl, bv = fnum(b["row"]["area_logic"]), fnum(b["row"]["area_layout"])
        fl, fv = fnum(f["row"]["area_logic"]), fnum(f["row"]["area_layout"])
        if not all((bl, bv, fl, fv)):
            continue
        dl = (fl - bl) / bl
        dv = (fv - bv) / bv
        eta_own = (dv / dl) if dl else float("nan")
        # same-util point: the highest util present in both ladders
        same = None
        bu = {asked_util(r): r for r in rows
              if r["design"] == d and r["lib"] == "basic" and ok(r)}
        fu = {asked_util(r): r for r in rows
              if r["design"] == d and r["lib"] == "full" and ok(r)}
        common = sorted(set(bu) & set(fu), reverse=True)
        if common:
            u = common[0]
            rb, rf = bu[u], fu[u]
            sl, sv = fnum(rb["area_logic"]), fnum(rb["area_layout"])
            tl, tv = fnum(rf["area_logic"]), fnum(rf["area_layout"])
            if sl and sv and tl and tv:
                same = ((tl - sl) / sl, (tv - sv) / sv, u)
        if same:
            eta_s = same[1] / same[0] if same[0] else float("nan")
            s0, s1, u = same
            print("%-11s %8.2f%% %8.2f%% %7.3f | %8.2f%% %8.2f%% %7.3f  (same u=%.0f)"
                  % (d, s0 * 100, s1 * 100, eta_s, dl * 100, dv * 100, eta_own, u))
        else:
            print("%-11s %9s %9s %7s | %8.2f%% %8.2f%% %7.3f" % (
                d, "-", "-", "-", dl * 100, dv * 100, eta_own))
        etas.append(eta_own)
    if etas:
        print("\nn=%d  eta_own mean %.3f  min %.3f  max %.3f"
              % (len(etas), sum(etas) / len(etas), min(etas), max(etas)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

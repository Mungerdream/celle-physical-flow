"""Build the paper table: eta on core area and on die area, plus the k model.

    python tools/paper_table.py --synth synth-all.csv \
        --runs runs-ladder.csv _recovered/*.csv \
        --probe _recovered/probe.csv _recovered/probe2.csv _recovered/probe_square.csv

Endpoint per (design, lib) = the largest util that is
  * a full-flow row with status=success and drc_errors=0   -> confidence "flow"
  * else a probe row (placement only) that is status=ok    -> confidence "place"
Full-flow rows always win over probe rows, and a probe row never raises the util
above the last flow-verified one.

Outputs a markdown table plus the first-order model
    eta_pred = 1 + d(ln k) / d(ln A_logic),  k = core_area / logic_area
"""
import argparse
import csv
import glob
import math
import os
import re
import sys

NOTES_U = re.compile(r"u=([0-9]+)")


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def asked(r):
    u = fnum(r.get("util_asked"))
    if u is not None:
        return u
    m = NOTES_U.search(r.get("notes") or "")
    return float(m.group(1)) if m else None


def load(paths):
    out = []
    for pat in paths:
        for p in (glob.glob(pat) if any(c in pat for c in "*?[") else [pat]):
            if not os.path.exists(p):
                continue
            with open(p, encoding="utf-8", errors="replace") as f:
                out += list(csv.DictReader(f))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synth", default="synth-all.csv")
    ap.add_argument("--runs", nargs="*", default=[])
    ap.add_argument("--probe", nargs="*", default=[])
    ap.add_argument("--out", default="PAPER-table.md")
    a = ap.parse_args()

    syn = {}
    for r in csv.DictReader(open(a.synth, encoding="utf-8")):
        if r["status"] == "success":
            syn[(r["design"], r["lib"])] = float(r["area_logic"])

    flow = {}   # (design, lib) -> (util, core, die)
    for r in load(a.runs):
        u = asked(r)
        if u is None or r.get("status") != "success" or r.get("drc_errors") not in ("0", "0.0"):
            continue
        core = fnum(r.get("area_layout"))
        if not core:
            continue
        key = (r["design"], r["lib"])
        if key not in flow or u > flow[key][0]:
            flow[key] = (u, core, fnum(r.get("area_die")))

    fail = {}   # (design, lib) -> {util: reason} for rows that did not succeed
    for r in load(a.probe):
        u = fnum(r.get("util"))
        if u is None or r.get("status") == "ok":
            continue
        fail.setdefault((r["design"], r["lib"]), {})[u] = (r.get("reason") or "")
    for r in load(a.runs):
        u = asked(r)
        if u is None or r.get("status") == "success":
            continue
        fail.setdefault((r["design"], r["lib"]), {})[u] = (r.get("notes") or "")

    place = {}
    for r in load(a.probe):
        u = fnum(r.get("util"))
        if u is None or r.get("status") != "ok":
            continue
        core = fnum(r.get("core_area_um2"))
        if not core:
            continue
        key = (r["design"], r["lib"])
        if key not in place or u > place[key][0]:
            place[key] = (u, core, None)

    end = {}
    for key in set(flow) | set(place):
        f, p = flow.get(key), place.get(key)
        if f and (not p or f[0] >= p[0]):
            end[key] = (f[0], f[1], f[2], "flow")
        elif p and (not f or p[0] > f[0]):
            end[key] = (p[0], p[1], p[2], "place")

    designs = sorted({d for d, _ in end})
    rows = []
    for d in designs:
        b, f = end.get((d, "basic")), end.get((d, "full"))
        bl, fl = syn.get((d, "basic")), syn.get((d, "full"))
        if not (b and f and bl and fl):
            continue
        dl = (fl - bl) / bl
        dc = (f[1] - b[1]) / b[1]
        dd = ((f[2] - b[2]) / b[2]) if (b[2] and f[2]) else None
        kb, kf = b[1] / bl, f[1] / fl
        pred = 1 + math.log(kf / kb) / math.log(fl / bl) if dl else float("nan")
        # mechanism: whichever failure sits just above the endpoint
        # the binding library is the one whose endpoint is lower; its failure mode
        # is what actually stops the shrink.  Ties go to `basic` (the baseline).
        binding = "basic" if b[0] <= f[0] else "full"
        mech = ""
        for u, why in sorted(fail.get((d, binding), {}).items()):
            if u > end[(d, binding)][0]:
                mech = why
                break
        rows.append(dict(design=d, mech=mech, bugs=b[0], ufull=f[0], dl=dl, dc=dc, dd=dd,
                         eta=dc / dl if dl else float("nan"),
                         eta_die=(dd / dl) if (dd is not None and dl) else None,
                         kb=kb, kf=kf, kratio=kf / kb, pred=pred,
                         conf=("flow" if b[3] == "flow" and f[3] == "flow" else "place")))

    def regime(r):
        if r["dl"] > -0.05:
            return "noeta"
        if "PPL-0024" in r["mech"]:
            return "pin"
        return "cap"

    for r in rows:
        r["regime"] = regime(r)
    rows.sort(key=lambda r: -r["eta"])
    hdr = ("| design | basic终点 | full终点 | Δ逻辑 | Δ核心区 | η(核心区) | Δdie | η(die) | k比值 | 模型 | 数据等级 |\n"
           "|---|---|---|---|---|---|---|---|---|---|---|\n")
    lines = []
    titles = {"cap": "## 容量受限型（GPL-0301，η 是物理量）",
              "pin": "## 引脚受限型（PPL-0024，η 只能作对照）",
              "noeta": "## 无效型（逻辑面积没省，无 η 可言）"}
    for reg in ("cap", "pin", "noeta"):
        sub = [r for r in rows if r["regime"] == reg]
        if not sub:
            continue
        lines += [titles[reg] + "\n\n", hdr]
        for r in sub:
            lines.append("| %s | %g | %g | %+.2f%% | %+.2f%% | **%s** | %s | %s | %.4f | %s | %s |\n" % (
                r["design"], r["bugs"], r["ufull"], r["dl"] * 100, r["dc"] * 100,
                ("%.3f" % r["eta"]) if r["regime"] != "noeta" else "—",
                ("%+.2f%%" % (r["dd"] * 100)) if r["dd"] is not None else "—",
                ("%.3f" % r["eta_die"]) if (r["eta_die"] is not None and r["regime"] != "noeta") else "—",
                r["kratio"], ("%.3f" % r["pred"]) if r["regime"] != "noeta" else "—", r["conf"]))
        lines.append("\n")
    cap = [r for r in rows if r["regime"] == "cap"]
    etas = [r["eta"] for r in cap]
    if etas:
        etas_s = sorted(etas)
        n = len(etas_s)
        med = etas_s[n // 2] if n % 2 else (etas_s[n // 2 - 1] + etas_s[n // 2]) / 2
        lines.append("\n**n=%d  mean %.3f  median %.3f  range %.3f—%.3f  |  >1: %d  <1: %d  |  模型最大误差 %.3f**\n" % (
            n, sum(etas) / n, med, min(etas), max(etas),
            sum(1 for e in etas if e > 1), sum(1 for e in etas if e < 1),
            max(abs(r["eta"] - r["pred"]) for r in cap)))
    txt = "".join(lines)
    print(txt)
    open(a.out, "w", encoding="utf-8").write(txt)
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Generate a DONT_USE_CELLS list for an ORFS platform, one of four hierarchy levels.

Supports both naming conventions:
  sky130_fd_sc_hd__a21oi_2      -> family 'a21oi'
  AOI22x1_ASAP7_75t_R           -> family 'aoi22'

Levels (combinational-cell tiers, sequential/physical cells are never disabled):
  L0  2-input gates + inv/buf only
  L1  + 3..6-input simple gates (and/or/nand/nor/xor/xnor)
  L2  + compact complex gates (AOI/OAI/AO/OA <=4 inputs, MAJ, MUX2)
  L3  nothing disabled (full native library)

Unrecognised cells are KEPT (never disabled) and reported, so a level never breaks
the flow by starving it of something the mapper needs (flops, clock buffers, ties).
"""
import argparse
import glob
import json
import os
import re

SEQ_PREFIX = ("df", "sdf", "dfb", "dl", "sd", "ed", "sed", "clk", "einv", "ebuf",
              "dly", "icg", "lpflow")
PHYS = ("fill", "tap", "decap", "diode", "conb", "probe", "macro", "tie", "welltap",
        "endcap", "antenna", "filler", "decap")


def strip(name):
    n = name
    for p in ("sky130_fd_sc_hd__", "sky130_fd_sc_hs__", "sky130_ef_sc_hd__"):
        if n.startswith(p):
            n = n[len(p):]
            break
    n = re.sub(r"_ASAP7_\d+t_[A-Z]+$", "", n)
    n = re.sub(r"_ASAP7.*$", "", n)
    return n.strip("_")


def lead_digits(s):
    m = re.match(r"^([a-z]+)(\d*)", s)
    if not m:
        return s, ""
    return m.group(1), m.group(2)


def classify(name):
    """-> ('keep'|'t0'|'t1'|'t2'|'t3'|'unknown', family)"""
    n = strip(name).lower()
    if not n:
        return "unknown", n
    for p in PHYS:
        if n.startswith(p):
            return "keep", n
    for p in SEQ_PREFIX:
        if n.startswith(p):
            return "keep", n
    if n.startswith("tie"):
        return "keep", n
    if n.startswith("inv") or n.startswith("buf"):
        return "t0", n
    if n.startswith("mux2"):
        return "t2", n
    if n.startswith("mux"):
        return "t2", n
    if n.startswith("maj"):
        return "t2", n
    if n.startswith("fah") or n.startswith("fa") or n.startswith("ha") or n.startswith("addf"):
        return "t3", n
    if n.startswith("aoi") or n.startswith("oai"):
        m = re.match(r"^(?:aoi|oai)(\d+)", n)
        if m:
            return ("t2" if sum(int(d) for d in m.group(1)) <= 4 else "t3"), n
        return "t2", n
    base, digits = lead_digits(n)
    if base in ("and", "or", "nand", "nor", "xor", "xnor"):
        if digits == "2":
            return "t0", n
        return "t1", n
    if base in ("ao", "oa"):
        # 'o21a' -> base 'o', digits '21'; lead_digits only takes one run,
        # so re-parse the trailing digit groups of the whole name
        nums = re.findall(r"(\d)", n)
        fanin = sum(int(d) for d in nums) if nums else 4
        return ("t2" if fanin <= 4 else "t3"), n
    if base in ("a", "o"):
        nums = re.findall(r"(\d)", n)
        fanin = sum(int(d) for d in nums) if nums else 4
        return ("t2" if fanin <= 4 else "t3"), n
    return "unknown", n


LEVEL_KEEP = {
    "L0": {"keep", "t0"},
    "L1": {"keep", "t0", "t1"},
    "L2": {"keep", "t0", "t1", "t2"},
    "L3": {"keep", "t0", "t1", "t2", "t3"},
}


def cells_from_lib(path):
    if path.endswith(".gz"):
        import gzip
        with gzip.open(path, "rt", encoding="utf-8", errors="ignore") as f:
            txt = f.read()
    else:
        txt = open(path, encoding="utf-8", errors="ignore").read()
    return re.findall(r'cell\s*\(\s*"?([A-Za-z0-9_]+)', txt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform-dir", required=True, help="e.g. flow/platforms/sky130hd")
    ap.add_argument("--level", required=True, choices=sorted(LEVEL_KEEP))
    ap.add_argument("--out", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()

    libs = (glob.glob(os.path.join(a.platform_dir, "lib", "**", "*.lib"), recursive=True)
            + glob.glob(os.path.join(a.platform_dir, "lib", "**", "*.lib.gz"), recursive=True))
    if not libs:
        raise SystemExit("no .lib under " + a.platform_dir)
    cells, per_lib = [], {}
    for lp in libs:
        cs = sorted(set(cells_from_lib(lp)))
        per_lib[os.path.basename(lp)] = len(cs)
        cells.extend(cs)
    cells = sorted(set(cells))

    allow = LEVEL_KEEP[a.level]
    dont, tally, unknown = [], {}, []
    for c in cells:
        cls, fam = classify(c)
        tally[cls] = tally.get(cls, 0) + 1
        if cls == "unknown":
            unknown.append(c)
        if cls not in allow:
            dont.append(c)

    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(" ".join(dont))
    info = {
        "level": a.level,
        "platform_dir": a.platform_dir,
        "libs": per_lib,
        "total_cells": len(cells),
        "disabled": len(dont),
        "enabled": len(cells) - len(dont),
        "class_tally": tally,
        "unknown_kept": unknown[:40],
        "n_unknown": len(unknown),
    }
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(info, f, indent=1)
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()

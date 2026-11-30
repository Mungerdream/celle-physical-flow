"""One synth-only row: logic area, cell count, composite share from 1_1_yosys.v.

    python tools/synth_row.py --design priority --lib basic \
        --netlist results/sky130hd/priority/base/1_1_yosys.v \
        --liberty /OpenROAD-flow-scripts/flow/platforms/sky130hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib \
        --out /out/synth.csv

Area is summed from the liberty `area` attribute of each mapped cell, which is the
same quantity ORFS reports as "Chip area for module" (verified: adder128/basic
gives 8269.181 um2, identical to the flow's number).  Cells that are not in the
library are reported as unmapped instead of being silently counted as 0.
"""
import argparse
import csv
import os
import re
import sys

# families that are NOT composite: 2-input logic, inv/buf, adder halves, and the
# physical-only cells the flow inserts (tap/fill/decap/diode)
PLAIN = {
    "and2", "or2", "nand2", "nor2", "xor2", "xnor2", "inv", "buf", "fa", "ha",
    "fill", "tap", "diode", "decap", "conb", "probec", "gray",
}

CELL_RE = re.compile(r"^\s*cell\s*\(\s*(\"?[^\s\)\"]+\"?)\s*\)\s*\{", re.M)
AREA_RE = re.compile(r"^\s*area\s*:\s*([0-9.eE+\-]+)\s*;", re.M)
INST_RE = re.compile(r"^\s{2}([A-Za-z_\\][\w\\\[\]\$\./]*)\s+([A-Za-z_\\][\w\\\[\]\$\./]*)\s*\(", re.M)


def family(cell):
    """sky130_fd_sc_hd__a21oi_1 -> a21oi ; sky130_ef_sc_hd__decap_12 -> decap"""
    if "__" in cell:
        cell = cell.split("__")[-1]
    return cell.split("_")[0]


def parse_liberty(path):
    """cell name -> area (um^2).  Only top-level cell blocks are used."""
    txt = open(path, encoding="utf-8", errors="replace").read()
    areas = {}
    pos = 0
    for m in CELL_RE.finditer(txt):
        name = m.group(1).strip()
        if name.startswith('"') and name.endswith('"'):
            name = name[1:-1]
        # find the matching brace for this cell block
        i = m.end() - 1
        depth = 0
        while i < len(txt):
            c = txt[i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        body = txt[m.end():i]
        am = AREA_RE.search(body)
        if am:
            areas[name] = float(am.group(1))
    return areas


def parse_netlist(path):
    """instance count per cell type.  Only lines of the form `  CELL inst (`."""
    counts = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        if not line.startswith("  "):
            continue
        m = re.match(r"^  (\S+)\s+(\S+)\s*\(", line)
        if not m:
            continue
        cell = m.group(1)
        if cell in ("module", "input", "output", "wire", "assign", "endmodule"):
            continue
        counts[cell] = counts.get(cell, 0) + 1
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True)
    ap.add_argument("--lib", required=True)
    ap.add_argument("--netlist", default=None)
    ap.add_argument("--liberty", default="/OpenROAD-flow-scripts/flow/platforms/sky130hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib")
    ap.add_argument("--status", default="success")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    row = dict(design=a.design, lib=a.lib, status=a.status, area_logic="", cells="", n_lib_cells="",
               composite_insts="", composite_share="", unmapped="", n_cell_types="",
               top10="")
    if a.status == "success" and a.netlist and os.path.exists(a.netlist):
        areas = parse_liberty(a.liberty)
        counts = parse_netlist(a.netlist)
        total_area = 0.0
        n = 0
        ncomp = 0
        unmapped = {}
        for cell, cnt in counts.items():
            n += cnt
            if cell not in areas:
                unmapped[cell] = unmapped.get(cell, 0) + cnt
                continue
            total_area += areas[cell] * cnt
            if family(cell) not in PLAIN:
                ncomp += cnt
        row["area_logic"] = "%.3f" % total_area
        row["cells"] = n
        row["composite_insts"] = ncomp
        row["composite_share"] = "%.5f" % (ncomp / n) if n else "0"
        row["unmapped"] = ";".join("%s:%d" % kv for kv in sorted(unmapped.items()))[:200]
        row["n_cell_types"] = len(counts)
        row["n_lib_cells"] = len(areas)
        if not areas:
            row["status"] = "lib_parse_empty"
        top = sorted(((c * areas.get(k, 0), k, c) for k, c in counts.items()), reverse=True)[:8]
        row["top10"] = ";".join("%s:%d" % (k, c) for _, k, c in top)
    elif a.status == "success":
        row["status"] = "no_netlist"

    new = not os.path.exists(a.out)
    with open(a.out, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print(",".join(str(row[k]) for k in row))


if __name__ == "__main__":
    main()

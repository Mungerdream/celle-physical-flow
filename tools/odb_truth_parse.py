"""Parse the plain-text odb dump (tools/odb_dump.tcl) into the JSON shape that
tools/check_orient.py expects.

    python tools/odb_truth_parse.py --txt odb_truth.txt --out odb_truth.json
"""
import argparse
import json
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--txt", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    dbu = 1000
    die = core = None
    insts = []
    cur = None
    npins = 0
    with open(a.txt, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            p = line.strip().split()
            if not p:
                continue
            if p[0] == "dbu":
                dbu = int(p[1])
            elif p[0] == "die":
                die = [int(v) for v in p[1:5]]
            elif p[0] == "core":
                core = [int(v) for v in p[1:5]]
            elif p[0] == "inst":
                cur = {"name": p[1], "master": p[2], "x": int(p[3]), "y": int(p[4]),
                       "orient": p[5], "bbox": [int(v) for v in p[6:10]], "iterms": {}}
                insts.append(cur)
            elif p[0] == "pin" and cur is not None:
                npins += 1
                if len(p) >= 7:
                    cur["iterms"][p[2]] = [int(v) for v in p[3:7]]
                else:
                    cur["iterms"][p[2]] = None
    data = {"dbu": dbu, "diearea": die, "corearea": core,
            "n_insts": len(insts), "n_iterms": npins,
            "source": a.txt, "insts": insts}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(data, f)
    print("parsed %d insts, %d iterms, %d with geometry"
          % (len(insts), npins, sum(1 for i in insts for v in i["iterms"].values() if v)))


if __name__ == "__main__":
    main()

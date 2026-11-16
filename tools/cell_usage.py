"""Which cells did the mapper actually place?  (the deck's appendix Q3 audit)

Composite cells only matter if the mapper calls them.  This counts every
instance in the final DEF by cell family and reports the composite share, so
"the library has maj3/mux2" and "the design uses maj3/mux2" stop being confused.

    python tools/cell_usage.py --def 6_final.def [--out usage.json]
"""
import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lefdef

COMPOSITE = {"maj3", "fa", "fah", "fahcin", "fahcon", "ha",
             "mux2", "mux2i", "mux4", "mux4x2",
             "a21oi", "a21o", "o21ai", "o21a",
             "a22oi", "o22ai", "a211oi", "a211o", "o211ai", "o211a",
             "a221oi", "a221o", "o221ai", "a311oi", "a31oi", "o31ai",
             "a2bb2oi", "o2bb2ai", "a21boi", "o21bai"}
UTILITY = {"fill", "tap", "tapvgnd", "tapvgnd2", "tapvpwrvgnd", "decap", "diode",
           "fakediode", "conb", "probec", "probe_p", "lpflow", "bleeder", "gray"}


def family(name):
    s = name.rsplit("__", 1)[1] if "__" in name else name
    return s.split("_")[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--def", dest="def_path", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    d = lefdef.parse_def(a.def_path)
    cnt = Counter(family(i.master) for i in d["insts"])
    total = sum(cnt.values())
    util = sum(v for k, v in cnt.items() if k in UTILITY)
    comp = sum(v for k, v in cnt.items() if k in COMPOSITE)
    logic = total - util
    rep = {
        "def": a.def_path,
        "instances": total,
        "utility_instances": util,
        "logic_instances": logic,
        "composite_instances": comp,
        "composite_share_of_logic": round(comp / logic, 5) if logic else None,
        "composite_share_of_all": round(comp / total, 5) if total else None,
        "families": dict(cnt.most_common()),
    }
    print(json.dumps({k: v for k, v in rep.items() if k != "families"}, indent=1))
    print("top:", ", ".join("%s:%d" % (k, v) for k, v in cnt.most_common(10)))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

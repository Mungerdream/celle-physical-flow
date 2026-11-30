"""Compare fixed-transform pin density against the legacy (buggy) numbers."""
import json
import sys

new_p, old_p = sys.argv[1], sys.argv[2]
label = sys.argv[3] if len(sys.argv) > 3 else ""
new = json.load(open(new_p, encoding="utf-8"))["grids"]
old = json.load(open(old_p, encoding="utf-8"))["grids"]
print("== %s" % label)
for g in sorted(new, key=float):
    n, o = new[g], old[g]
    for k in ("pins_per_um2_mean", "pins_per_um2_p95", "pins_per_um2_max"):
        ov = o.get(k) or 0.0
        d = (n[k] - ov) / ov * 100 if ov else 0.0
        print("  grid %-5s %-19s new=%.5f old=%.5f delta=%+.2f%%" % (g, k, n[k], ov, d))

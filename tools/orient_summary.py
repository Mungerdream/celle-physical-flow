"""Print a compact summary of orient_check.json (our LEF/DEF pin centres vs odb)."""
import json
import sys

p = sys.argv[1] if len(sys.argv) > 1 else "orient_check.json"
d = json.load(open(p, encoding="utf-8"))
print("pins_total", d.get("pins_total"), "compared", d.get("pins_compared"),
      "skipped_no_geom", d.get("pins_skipped_no_geom"))
print("max_err_nm", d.get("max_err_nm"), "over_tol", d.get("n_over_tol"), "tol_nm", d.get("tol_nm"))
print("worst", d.get("worst"))
for k, v in sorted((d.get("per_orient") or {}).items()):
    print("  orient", k, v)
ok = (d.get("n_over_tol") == 0 and d.get("pins_compared", 0) > 0)
print("VERDICT", "PASS" if ok else "FAIL")

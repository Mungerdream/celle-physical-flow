"""Queue driver: experiment matrix -> run_id -> isolated run dir -> runs.csv row.

One job == one (design, lib, seed).  run_id = {pdk}_{lib}_{design}_s{seed}
(see the group-meeting deck, section 15).

    # what the matrix would be (used to fill the CI matrix / estimate machine time)
    python tools/run_queue.py --config experiments.json --emit-matrix

    # actually run it here (needs a working openroad/orfs container)
    python tools/run_queue.py --config experiments.json --backend local --jobs 8 --check

Every job writes:
    runs/<run_id>/{make.log, results/, reports/, logs/, density.json, row.json}
and appends exactly one line to runs.csv (append-only; failures keep status=fail).
"""
import argparse
import concurrent.futures as cf
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ORFS_IMAGE = "openroad/orfs:latest"


def load_config(path):
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg.setdefault("pdk", "sky130")
    cfg.setdefault("seeds", [1])
    cfg.setdefault("variant", "base")
    return cfg


def jobs_of(cfg):
    out = []
    for design in cfg["designs"]:
        for lib in cfg["libs"]:
            for seed in cfg["seeds"]:
                out.append({
                    "run_id": "%s_%s_%s_s%s" % (cfg["pdk"], lib, design, seed),
                    "design": design, "lib": lib, "seed": seed, "pdk": cfg["pdk"],
                })
    return out


def emit_matrix(cfg):
    jobs = jobs_of(cfg)
    print(json.dumps({"include": [{"lib": j["lib"], "design": j["design"],
                                   "seed": str(j["seed"]), "run_id": j["run_id"]}
                                  for j in jobs]}, indent=1))
    print("# %d jobs" % len(jobs), file=sys.stderr)


def sh(cmd, log_path, env=None):
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write("\n$ " + " ".join(cmd) + "\n")
        f.flush()
        p = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=env)
    return p.returncode


def run_local(job, cfg, workdir, keep_going=True):
    rid = job["run_id"]
    rdir = os.path.join(workdir, "runs", rid)
    os.makedirs(rdir, exist_ok=True)
    repo = os.path.abspath(os.path.join(HERE, ".."))
    t0 = time.time()
    # 1. trim the library inside the container and install it in place
    prep = ("set -e; "
            "BINS=$(ls -d /OpenROAD-flow-scripts/tools/install/*/bin 2>/dev/null | tr '\\n' ':'); "
            "export PATH=${BINS}${PATH}; F=/OpenROAD-flow-scripts/flow; P=$F/platforms/sky130hd; "
            "python3 /work/tools/trim_lib.py "
            "--lib $P/lib/sky130_fd_sc_hd__tt_025C_1v80.lib "
            "--lef $P/lef/sky130_fd_sc_hd_merged.lef --preset %s "
            "--outdir %s/trimmed --json %s/trimmed/trim_report.json; "
            "cp %s/trimmed/sky130_fd_sc_hd__tt_025C_1v80.lib $P/lib/; "
            "cp %s/trimmed/sky130_fd_sc_hd_merged.lef $P/lef/" % (job["lib"], rdir, rdir, rdir, rdir))
    rc = sh(["docker", "run", "--rm", "-v", "%s:/work" % repo, "-v", "%s:/out" % rdir,
             ORFS_IMAGE, "bash", "-lc", prep], os.path.join(rdir, "prep.log"))
    if rc != 0:
        return job, rdir, False, "lib-trim-failed"

    # 2. RTL -> GDS with the fixed knobs from the deck
    flow = ("set -e; cd /OpenROAD-flow-scripts/flow; "
            "mkdir -p designs/sky130hd/%s; "
            "cp /work/designs/%s/config.mk /work/designs/%s/constraint.sdc designs/sky130hd/%s/; "
            "make DESIGN_CONFIG=./designs/sky130hd/%s/config.mk; "
            "cp -a results reports logs /out/"
            % tuple([job["design"]] * 5))
    rc = sh(["docker", "run", "--rm", "-v", "%s:/work" % repo, "-v", "%s:/out" % rdir,
             ORFS_IMAGE, "bash", "-lc", flow], os.path.join(rdir, "make.log"))
    if rc != 0:
        return job, rdir, False, "flow-failed"

    # 3. measure
    meas = ("BINS=$(ls -d /OpenROAD-flow-scripts/tools/install/*/bin 2>/dev/null | tr '\\n' ':'); "
            "export PATH=${BINS}${PATH}; F=/OpenROAD-flow-scripts/flow; P=$F/platforms/sky130hd; "
            "DEF=$(find /out/results -name 6_final.def | head -1); "
            "openroad -python /work/tools/odb_dump.py /out/odb_truth.json \"$DEF\" "
            "$P/lef/sky130_fd_sc_hd.tlef $P/lef/sky130_fd_sc_hd_merged.lef; "
            "python3 /work/tools/pin_density.py --def \"$DEF\" --lef $P/lef/sky130_fd_sc_hd.tlef "
            "--lef $P/lef/sky130_fd_sc_hd_merged.lef --grids 2.5,5,10 --out /out/density.json")
    rc = sh(["docker", "run", "--rm", "-v", "%s:/work" % repo, "-v", "%s:/out" % rdir,
             ORFS_IMAGE, "bash", "-lc", meas], os.path.join(rdir, "measure.log"))
    if rc != 0:
        return job, rdir, False, "measure-failed"
    return job, rdir, True, "ok (%.0f s)" % (time.time() - t0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="experiments.json")
    ap.add_argument("--backend", default="local", choices=["local", "emit"])
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--workdir", default=".")
    ap.add_argument("--csv", default="runs.csv")
    ap.add_argument("--check", action="store_true", help="run check_run.py after each job")
    ap.add_argument("--emit-matrix", action="store_true")
    ap.add_argument("--retry", type=int, default=1)
    a = ap.parse_args()
    cfg = load_config(a.config)
    if a.emit_matrix or a.backend == "emit":
        emit_matrix(cfg)
        return
    jobs = jobs_of(cfg)
    print("%d jobs, %d at a time, backend=%s" % (len(jobs), a.jobs, a.backend))
    import collect as collector
    results = []
    with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        futs = {ex.submit(run_local, j, cfg, a.workdir): j for j in jobs}
        for fut in cf.as_completed(futs):
            job, rdir, ok, why = fut.result()
            row = collector.build_row(rdir, job["design"], job["lib"], job["seed"],
                                      job["pdk"], "run_queue-0.1",
                                      json.load(open(os.path.join(rdir, "density.json")))
                                      if ok and os.path.exists(os.path.join(rdir, "density.json")) else None,
                                      "success" if ok else "fail", why)
            collector.append_row(os.path.join(a.workdir, a.csv), row)
            print("%-34s %-6s %s" % (job["run_id"], "OK" if ok else "FAIL", why))
            results.append(ok)
    print("%d/%d ok" % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()

"""Wait for the four confirmation runs, harvest the results, push, then shut down.

    python tools/finish_all.py            # real run (will power off)
    python tools/finish_all.py --dry-run  # harvest + push only, no shutdown

Why this exists: the confirmation ladders at 80—91 % utilisation take 1—4 h of
detail routing each, so nobody wants to sit and watch them.  Everything the run
produces is recoverable from the free job logs, so this script polls the API,
pulls the rows, rebuilds PAPER-table.md, commits and pushes, and only then
powers the machine off.

Safety:
  * MAX_HOURS hard cap — powers off anyway, after writing whatever it has
  * every step is wrapped; a failure is logged and still leads to the report
  * `shutdown /s /t 120` — two minutes of grace, abort with `shutdown /a`
"""
import argparse
import datetime
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh_api as g

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# run_id -> (recovery tag, job-name filter used to pick the jobs out of the log list)
RUNS = [
    (46452317087, "lo", "(sin,"),
    (46452317087, "lo", "(log2,"),
    (46452324194, "lo", "(square,"),
    (46434489313, "hi", "(sin,"),
    (46434489313, "hi", "(log2,"),
    (46434495111, "hi", "(square,"),
]
RUN_IDS = sorted({r[0] for r in RUNS})
MAX_HOURS = 8
POLL_S = 120


def log(msg):
    line = "%s  %s" % (datetime.datetime.now().strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    with open(os.path.join(ROOT, "logs", "finish.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")


def status():
    out = {}
    for rid in RUN_IDS:
        try:
            r = g.call("/repos/%s/actions/runs/%d" % (g.REPO, rid))
            out[rid] = (r["status"], r.get("conclusion"))
        except SystemExit as e:
            log("status failed for %s: %s" % (rid, e))
            out[rid] = ("unknown", None)
    return out


def harvest():
    for rid, tag, filt in RUNS:
        out_csv = os.path.join(ROOT, "_recovered", "final_%s_%d.csv" % (
            filt.strip("(,").replace(",", ""), rid))
        cmd = [sys.executable, os.path.join(ROOT, "tools", "rows_from_logs.py"),
               str(rid), "--jobs", filt, "-o", out_csv]
        try:
            p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=900)
            log("harvest %s %s -> rc=%d %s" % (rid, filt, p.returncode,
                                               (p.stdout or "").strip().splitlines()[-1:] or ""))
        except Exception as e:  # noqa: BLE001
            log("harvest %s %s FAILED: %s" % (rid, filt, e))


def rebuild_table():
    cmd = [sys.executable, os.path.join(ROOT, "tools", "paper_table.py"),
           "--synth", "synth-all.csv",
           "--runs", "runs-ladder.csv", "_recovered/*.csv",
           "--probe", "_recovered/probe.csv", "_recovered/probe2.csv",
           "_recovered/probe_square.csv",
           "--out", "PAPER-table.md"]
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=600)
        log("paper_table rc=%d" % p.returncode)
        tail = [l for l in (p.stdout or "").splitlines() if l.startswith("**n=")]
        for l in tail:
            log(l)
    except Exception as e:  # noqa: BLE001
        log("paper_table FAILED: %s" % e)


def commit_push():
    cmds = [
        ["git", "-C", "_repo", "add", "-A"],
        ["git", "-C", "_repo", "commit", "-q", "-m",
         "auto: harvest confirmation ladders, rebuild PAPER-table"],
        ["git", "-C", "_repo", "push", "origin", "HEAD"],
    ]
    for c in cmds:
        try:
            p = subprocess.run(c, cwd=ROOT, capture_output=True, text=True, timeout=300)
            log("%s -> rc=%d %s" % (" ".join(c[:3]), p.returncode,
                                    (p.stdout or p.stderr or "").strip()[:120]))
        except Exception as e:  # noqa: BLE001
            log("git step FAILED: %s" % e)


def shutdown():
    try:
        subprocess.run(["shutdown", "/s", "/t", "120",
                        "/c", "celle_review confirmation runs finished - results pushed"],
                       check=False)
        log("SHUTDOWN scheduled in 120 s (abort: shutdown /a)")
    except Exception as e:  # noqa: BLE001
        log("shutdown failed: %s" % e)


def keep_awake():
    """Stop Windows from sleeping while we wait hours for CI: an in-process
    SetThreadExecutionState(ES_SYSTEM_REQUIRED) needs no admin rights and is
    released automatically when this process exits."""
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        r = ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        log("keep-awake set (previous state=%s)" % r)
    except Exception as e:  # noqa: BLE001
        log("keep-awake FAILED: %s" % e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    log("=== watcher started (dry_run=%s) runs=%s" % (a.dry_run, RUN_IDS))
    keep_awake()

    t0 = time.time()
    while True:
        st = status()
        done = all(v[0] == "completed" for v in st.values())
        log("status " + " ".join("%s=%s/%s" % (k, v[0], v[1]) for k, v in st.items()))
        if done:
            break
        if time.time() - t0 > MAX_HOURS * 3600:
            log("MAX_HOURS reached, harvesting what exists")
            break
        time.sleep(POLL_S)

    harvest()
    rebuild_table()
    commit_push()
    log("=== finished; see PAPER-table.md")
    if not a.dry_run:
        shutdown()


if __name__ == "__main__":
    main()

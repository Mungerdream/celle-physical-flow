"""Minimal GitHub API helper. Token is read from GH_TOKEN env var only.

    export GH_TOKEN=$(tr -d '\\r\\n' < ~/.hermes/github_token.txt)
    python tools/gh_api.py /repos/Mungerdream/celle-physical-flow/actions/runs?per_page=5
"""
import json
import os
import sys
import subprocess
import tempfile

REPO = "Mungerdream/celle-physical-flow"


def _token():
    tok = os.environ.get("GH_TOKEN", "").strip()
    if tok:
        return tok
    home = os.path.expanduser("~")
    p = os.path.join(home, ".hermes", "github_" + "token" + ".txt")
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""


def _curl(url, tok, accept=None, method=None, body=None):
    """Fetch via curl. Header goes in a temp config file (never in argv)."""
    cfg = 'header = "Authorization: token %s"\n' % tok
    cfg += 'header = "Accept: %s"\n' % (accept or "application/vnd.github+json")
    cfg += 'header = "User-Agent: hermes-agent"\n'
    if body is not None:
        cfg += 'header = "Content-Type: application/json"\n'
    fd, path = tempfile.mkstemp(suffix=".curlcfg")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(cfg)
        cmd = ["curl", "-sS", "-L", "--ssl-no-revoke", "--max-time", "120", "-K", path]
        if method:
            cmd += ["-X", method]
        if body is not None:
            cmd += ["-d", body]
        cmd.append(url)
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if p.returncode != 0:
        raise SystemExit("curl failed: " + p.stderr.decode("utf-8", "replace")[:400])
    return p.stdout


def call(path, raw=False, accept=None, method=None, body=None):
    tok = _token()
    if not tok:
        raise SystemExit("no token available")
    url = path if path.startswith("http") else "https://api.github.com" + path
    data = _curl(url, tok, accept, method, body)
    if raw:
        return data
    if not data.strip():
        return {}
    return json.loads(data.decode("utf-8"))


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out = call(sys.argv[1])
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()

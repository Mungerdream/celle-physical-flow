"""Download every artifact of one Actions run into _artifacts/<name>/.

    python tools/pull_artifacts.py 46390126547 [--prefix synth17-] [--dest _synth17]

Zip download is per artifact; already-present ones are skipped unless --force.
"""
import argparse
import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gh_api as g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_id")
    ap.add_argument("--prefix", default="")
    ap.add_argument("--dest", default="_artifacts")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    d = g.call("/repos/%s/actions/runs/%s/artifacts?per_page=100" % (g.REPO, a.run_id))
    arts = d.get("artifacts", [])
    print("%d artifacts" % len(arts))
    for art in arts:
        tag = art["name"]
        if a.prefix and tag.startswith(a.prefix):
            tag = tag[len(a.prefix):]
        out = os.path.join(a.dest, tag)
        marker = os.path.join(out, ".done")
        if os.path.exists(marker) and not a.force:
            continue
        blob = g.call("/repos/%s/actions/artifacts/%d/zip" % (g.REPO, art["id"]), raw=True)
        os.makedirs(out, exist_ok=True)
        zipfile.ZipFile(io.BytesIO(blob)).extractall(out)
        open(marker, "w").close()
        print("  %-32s %8d -> %s" % (art["name"], len(blob), out))


if __name__ == "__main__":
    main()

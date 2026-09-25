#!/usr/bin/env python3
"""Probe every registered MIND candidate live (read-only) and record the result as evidence in data/probes/mind.json.

    python3 scripts/probe_mind.py [--uploads DIR]

Pins come from the committed registry evidence, never from this script. A probe result is a dated observation.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire.census import load_inputs, build_registry  # noqa: E402
from empire.intake import sha256_file  # noqa: E402
from empire.mind_live import probe  # noqa: E402


def extract_bundle(uploads, want_sha, workdir):
    """Find the bundle with exactly this sha256 inside the uploads (one level of zip), by content, not by name."""
    for name in sorted(os.listdir(uploads)):
        path = os.path.join(uploads, name)
        if not zipfile.is_zipfile(path):
            continue
        with zipfile.ZipFile(path) as z:
            for m in z.namelist():
                if m.endswith(".bundle"):
                    out = os.path.join(workdir, os.path.basename(m))
                    with z.open(m) as src, open(out, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    if sha256_file(out) == want_sha:
                        return out
                    os.remove(out)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uploads", default="/mnt/user-data/uploads")
    a = ap.parse_args()
    systems = build_registry(load_inputs())
    wd = tempfile.mkdtemp(prefix="probe-")
    results = []
    try:
        for c in systems["MIND"]["candidates"]:
            b = extract_bundle(a.uploads, c["artifactSha256"], wd) if os.path.isdir(a.uploads) else None
            r = probe(b, {"ref": c["candidateId"], "commit": c["commit"], "tree": c["tree"]})
            r.update(candidateLabel=c["label"], bundleSha256=c["artifactSha256"])
            results.append(r)
            print("%-34s %s %s" % (c["candidateId"], r["state"], r.get("why", "")))
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    with open(os.path.join(ROOT, "data", "probes", "mind.json"), "w", encoding="utf-8") as f:
        json.dump({"_about": "Dated live-probe observations of MIND. A probe is a moment, not a connection.",
                   "probes": results}, f, indent=1, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main()

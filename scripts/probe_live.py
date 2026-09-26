#!/usr/bin/env python3
"""Probe every registered MIND candidate and the Captain Mind pin live (read-only); record dated evidence in
data/probes/<system>.json.

    python3 scripts/probe_live.py [--uploads DIR]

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
from empire.intake import sha256_file, open_zip_or_none  # noqa: E402
from empire import mind_live, captain_live, lionbeat_live, lionland_live, healthkidz_live, hollywoodzero_live  # noqa: E402

ADAPTERS = {"MIND": mind_live.probe, "CAPTAIN_MIND": captain_live.probe, "LION_BEAT": lionbeat_live.probe,
            "LION_LAND": lionland_live.probe, "HEALTHKIDZ": healthkidz_live.probe, "HOLLYWOOD_ZERO": hollywoodzero_live.probe}


def find_bundle_any_depth(uploads, want_sha, wd):
    """One zip level first (fast), then at any depth by bytes (Lion Beat C18 lives inside the Master Archive)."""
    b = extract_bundle(uploads, want_sha, wd)
    if b:
        return b
    from empire.intake import inspect_any, sha256_file
    target = os.path.join(wd, want_sha + ".bundle")
    for name in sorted(os.listdir(uploads)):
        p = os.path.join(uploads, name)
        if os.path.isfile(p) and not name.endswith(".sha256"):
            inspect_any(p, wd, 0)
            if os.path.exists(target) and sha256_file(target) == want_sha:
                return target
    return None


def extract_bundle(uploads, want_sha, workdir):
    """Find the bundle with exactly this sha256 inside the uploads (one level of zip), by content, not by name."""
    for name in sorted(os.listdir(uploads)):
        path = os.path.join(uploads, name)
        z = open_zip_or_none(path)
        if z is None:
            continue
        with z:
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
    from empire.lock import hold_writer
    lock = hold_writer(ROOT, "probe_live")
    systems = build_registry(load_inputs())
    wd = tempfile.mkdtemp(prefix="probe-")
    try:
        for sid, fn in ADAPTERS.items():
            results = []
            for c in systems[sid]["candidates"]:
                ref = c["commit"] if c["candidateId"].startswith("captain-mind@") else c["candidateId"]
                b = find_bundle_any_depth(a.uploads, c["artifactSha256"], wd) if os.path.isdir(a.uploads) else None
                r = fn(b, {"ref": ref, "commit": c["commit"], "tree": c["tree"]})
                r.update(candidateLabel=c["label"], bundleSha256=c["artifactSha256"])
                results.append(r)
                print("%-14s %-34s %s %s" % (sid, c["candidateId"], r["state"], r.get("why", "")))
            from empire.atomic import write_json
            write_json(os.path.join(ROOT, "data", "probes", sid.lower() + ".json"),
                       {"_about": "Dated live-probe observations of %s. A probe is a moment, not a connection." % sid,
                        "probes": results})
    finally:
        shutil.rmtree(wd, ignore_errors=True)
        lock.release()

if __name__ == "__main__":
    main()

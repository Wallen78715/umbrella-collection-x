#!/usr/bin/env python3
"""TRACK2_INTAKE: run the Track-2 package's own suite as verification evidence, with dependencies materialised from
ANCHORED bundles at Track 2's exact pins. Writes data/intake/track2-suite.json. Never adopts or modifies Track 2.

    python3 scripts/verify_track2.py [--uploads DIR]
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
from empire.census import load_inputs  # noqa: E402
from empire.intake import sha256_file, open_zip_or_none  # noqa: E402
from empire.track2 import run_suite  # noqa: E402


def extract(uploads, want_sha, wd):
    """Find a bundle by its BYTES anywhere one zip level deep (names are not trusted)."""
    for name in sorted(os.listdir(uploads)):
        p = os.path.join(uploads, name)
        z = open_zip_or_none(p)
        if z is None:
            continue
        with z:
            for m in z.namelist():
                if m.endswith(".bundle"):
                    out = os.path.join(wd, "b-" + os.path.basename(m))
                    with z.open(m) as s, open(out, "wb") as d:
                        shutil.copyfileobj(s, d)
                    if sha256_file(out) == want_sha:
                        return out
                    os.remove(out)
    return None


def deep_find(uploads, want_sha, wd):
    """Find a bundle by its BYTES at ANY depth (the WHITEBOXX pin lives four levels down in the Master Archive):
    intake's inspector stores every nested package in `wd` under its content hash."""
    from empire.intake import inspect_any
    target = os.path.join(wd, want_sha + ".bundle")
    for name in sorted(os.listdir(uploads)):
        p = os.path.join(uploads, name)
        if os.path.isfile(p) and not name.endswith(".sha256"):
            inspect_any(p, wd, 0)
            if os.path.exists(target) and sha256_file(target) == want_sha:
                return target
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uploads", default="/mnt/user-data/uploads")
    a = ap.parse_args()
    from empire.lock import hold_writer
    lock = hold_writer(ROOT, "verify_track2")
    inp = load_inputs()
    t2 = inp["facts"]["UMBRELLA@universal-01"]
    man = t2["manifests"]
    mind_pin, cap_pin = man["MIND_MANIFEST"]["candidateIdentity"], man["CAPTAIN_MIND_MANIFEST"]["candidateIdentity"]
    anchored = [inp["facts"]["MIND@d54de94"]["provenance"]["bundleSha256"]]      # sidecar + external checksum
    wd = tempfile.mkdtemp(prefix="vt2-")
    try:
        t2b = extract(a.uploads, t2["provenance"]["bundleSha256"], wd)
        mb = extract(a.uploads, anchored[0], wd)
        if not (t2b and mb):
            print("Track-2 or anchored MIND bundle not present in uploads: nothing run")
            return 1
        wbx_pin = man["WHITEBOXX_MANIFEST"]["candidateIdentity"]
        wb = deep_find(a.uploads, wbx_pin["bundleSha256"], wd)          # by bytes: Track 2's own pinned hash
        deps = {"UMBRELLA_MIND_ROOT": dict(mind_pin, bundle=mb, sha256=anchored[0]),
                "UMBRELLA_CAPTAIN_ROOT": dict(cap_pin, bundle=mb, sha256=anchored[0]),
                "UMBRELLA_MIND_BUNDLE": {"path": mb, "label": "SUBSTITUTE: anchored MIND review bundle carrying the "
                                         "pinned commits; Track 2's own materialize.py would refuse it (pin f54f6cbc…)"}}
        if wb:
            deps["UMBRELLA_WBX_ROOT"] = {"commit": wbx_pin["commit"], "tree": wbx_pin["tree"], "bundle": wb,
                                         "sha256": wbx_pin["bundleSha256"]}
        rec = run_suite(t2b, "umbrella-universal-01", {"commit": t2["provenance"]["commit"], "tree": t2["provenance"]["tree"]},
                        deps, wd)
        rec["absent"] = {} if wb else {"UMBRELLA_WBX_ROOT": "WHITEBOXX pre-external-01 (pin 469293d, bundle 81fb7ffe…) not supplied"}
        if wb:
            rec["whiteboxxSource"] = ("the Master Archive (08-WHITEBOXX/.../WHITEBOXX-PRE-EXTERNAL-01-HANDOFF.zip, "
                                      "02_SOURCE/whiteboxx-pre-external-01.bundle), found by its bytes = Track 2's pin")
        rec["nature"] = "verification evidence about Track 2, not a reproduction of Track 2's gate and not adoption"
        from empire.atomic import write_json
        write_json(os.path.join(ROOT, "data", "intake", "track2-suite.json"), rec)          # atomic (H16)
        print(rec["result"], "ran=%s passed=%s" % (rec.get("ran"), rec.get("passed")), rec.get("final"), rec.get("causes"))
        return 0
    finally:
        shutil.rmtree(wd, ignore_errors=True)
        lock.release()


if __name__ == "__main__":
    sys.exit(main())

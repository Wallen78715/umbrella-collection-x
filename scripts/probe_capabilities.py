#!/usr/bin/env python3
"""Exercise the ADMITTED MIND candidate's public operations on a synthetic screenplay; record in data/capabilities/.

    python3 scripts/probe_capabilities.py [--uploads DIR]
"""
import argparse
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from empire.census import load_inputs, build_registry  # noqa: E402
from empire.capability_probe import probe, probe_captain  # noqa: E402
from probe_live import extract_bundle  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uploads", default="/mnt/user-data/uploads")
    a = ap.parse_args()
    from empire.lock import hold_writer
    lock = hold_writer(ROOT, "probe_capabilities")
    wd = tempfile.mkdtemp(prefix="cap-")
    try:
        reg = build_registry(load_inputs())
        for sid, fn in (("MIND", probe), ("CAPTAIN_MIND", probe_captain)):
            s = reg[sid]
            c = next(x for x in s["candidates"] if x["identityKey"] == s["admitted"])
            b = extract_bundle(a.uploads, c["artifactSha256"], wd) if os.path.isdir(a.uploads) else None
            ref = c["commit"] if c["candidateId"].startswith("captain-mind@") else c["candidateId"]
            r = fn(b, {"ref": ref, "commit": c["commit"], "tree": c["tree"]}, wd)
            r.update(candidateId=c["candidateId"], bundleSha256=c["artifactSha256"])
            with open(os.path.join(ROOT, "data", "capabilities", sid.lower() + ".json"), "w", encoding="utf-8") as f:
                json.dump({"_about": "Dated capability probes: what the admitted %s DID on synthetic input in a disposable "
                                     "workspace. 'Exercised' means it ran and behaved as it says; quality is not judged." % sid,
                           "probes": [r]}, f, indent=1, sort_keys=True)
                f.write("\n")
            print(sid, r["state"], r.get("exercised"), "refusals=%s" % r.get("refusals"), r.get("why", ""))
    finally:
        shutil.rmtree(wd, ignore_errors=True)
        lock.release()


if __name__ == "__main__":
    main()

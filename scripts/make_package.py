#!/usr/bin/env python3
"""After a candidate is tagged, bundled and its evidence committed: write its EMPIRE-PACKAGE/1 manifest beside the bundle.

    python3 scripts/make_package.py --tag TAG --bundle PATH --evidence evidence/CANDIDATE-N-EVIDENCE.json --out FILE

Refuses (exit 2) if the manifest fails the same validator Track 2's package must pass.
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire.candidate import package_manifest  # noqa: E402
from empire.intake import sha256_file  # noqa: E402
from empire.package_spec import validate  # noqa: E402


def git(*a):
    return subprocess.run(("git",) + a, cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    for k in ("--tag", "--bundle", "--evidence", "--out"):
        ap.add_argument(k, required=True)
    a = ap.parse_args()
    with open(os.path.join(ROOT, "state", "candidate.json"), encoding="utf-8") as f:
        doc = json.load(f)
    with open(os.path.join(ROOT, a.evidence), encoding="utf-8") as f:
        ev = json.load(f)
    ev["_path"] = a.evidence
    identity = {"tag": a.tag, "branch": "track1-empire-01", "commit": git("rev-parse", a.tag + "^{commit}"),
                "tree": git("rev-parse", a.tag + "^{tree}"), "bundleSha256": sha256_file(a.bundle)}
    if ev.get("testedCommit") != identity["commit"]:
        print("REFUSED: the evidence was taken at %s, the tag points at %s" % (ev.get("testedCommit"), identity["commit"]))
        return 2
    m = package_manifest(doc, identity, ev)
    problems = validate(m)
    if problems:
        print("REFUSED: the Track-1 package fails EMPIRE-PACKAGE/1:\n  " + "\n  ".join(problems))
        return 2
    from empire.atomic import write_json
    write_json(a.out, m)                                                                  # atomic (H16)
    print("PACKAGE OK %s commit %s bundle %s" % (a.tag, identity["commit"][:12], identity["bundleSha256"][:16]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Commit ONLY what was meant to be committed (INTEGRITY_EVENT-2).

    python3 scripts/commit.py -m "message" FILE [FILE ...]

Refuses if any changed or untracked file is neither named here nor a derived output of scripts/build_state.py:
an unreviewed edit (for example from an interrupted builder command) can no longer ride along with `git add -A`.
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))


def changed_paths():
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT, capture_output=True,
                         text=True).stdout
    return sorted({ln[3:].split(" -> ")[-1] for ln in out.splitlines() if ln.strip()})


def unexpected(changed, expected, derived):
    return sorted(p for p in changed if p not in set(expected) and p not in set(derived))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-m", required=True)
    ap.add_argument("files", nargs="+")
    a = ap.parse_args()
    from build_state import outputs
    derived = set(outputs())
    changed = changed_paths()
    bad = unexpected(changed, a.files, derived)
    if bad:
        print("REFUSED: changed files that were not named and are not derived: %s" % bad)
        return 3
    missing = [f for f in a.files if f not in changed]
    if missing:
        print("REFUSED: named files that did not change: %s" % missing)
        return 3
    t = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "run_tests.py")], cwd=ROOT, capture_output=True, text=True)
    if t.returncode != 0:
        print("REFUSED: the test suite is not green; nothing is committed on a red suite")
        return 4
    subprocess.run(["git", "add", "--"] + [p for p in changed], cwd=ROOT, check=True)
    subprocess.run(["git", "commit", "-q", "-m", a.m], cwd=ROOT, check=True)
    print("COMMITTED %d files" % len(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())

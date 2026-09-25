#!/usr/bin/env python3
"""Before resuming Track 1 in a fresh sandbox: which uploaded Track-1 bundle is the newest, by git ancestry?

    python3 scripts/resume_check.py [--uploads DIR]

Read-only. Exit 0 with the newest bundle; 5 on a FORK (repository-integrity problem for the Founder); 1 if none.
Bundles are found by content (Track-1 candidate tags), whether uploaded bare or inside a zip, whatever their names.
"""
import argparse
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire.intake import inspect_bundle, sha256_file, open_zip_or_none, READ_ERRORS  # noqa: E402
from empire.resume import choose, track1_tags  # noqa: E402


def candidates(uploads, wd):
    found = {}
    for name in sorted(os.listdir(uploads)):
        p = os.path.join(uploads, name)
        paths = []
        z = open_zip_or_none(p)
        if z is not None:
            with z:
                for m in z.namelist():
                    if m.endswith(".bundle"):
                        out = os.path.join(wd, "z%d.bundle" % len(os.listdir(wd)))
                        try:
                            with z.open(m) as s, open(out, "wb") as d:
                                shutil.copyfileobj(s, d)
                        except READ_ERRORS:
                            print("SKIPPED unreadable member %s in %s (intake records why)" % (m, name))
                            continue
                        paths.append(out)
        elif os.path.isfile(p):
            with open(p, "rb") as f:
                if f.read(16).startswith((b"# v2 git bundle", b"# v3 git bundle")):
                    paths.append(p)
        for q in paths:
            if track1_tags(inspect_bundle(q, wd)):
                found.setdefault(sha256_file(q), q)
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uploads", default="/mnt/user-data/uploads")
    a = ap.parse_args()
    wd = tempfile.mkdtemp(prefix="rc-")
    try:
        found = candidates(a.uploads, wd)
        out = choose(sorted(found.items()), wd)
        if out["fork"]:
            print("FORK: Track-1 bundles have diverged; do not resume. Bundles: %s" % [s[:16] for s in out["fork"]])
            return 5
        if not out["newest"]:
            print("NO TRACK-1 BUNDLE in the uploads")
            return 1
        print("NEWEST %s tip %s" % (out["newest"][:16], out["tips"][out["newest"]][:12]))
        for s in out["stale"]:
            print("STALE  %s tip %s (older: do not resume from it)" % (s[:16], out["tips"][s][:12]))
        return 0
    finally:
        shutil.rmtree(wd, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

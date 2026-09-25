"""RESUME SAFELY (FR-T1-031): recognise Track 1's own bundles by CONTENT and pick the newest by git ANCESTRY.

A Track-1 bundle is any git bundle carrying tags named track1-empire-01-candidate-*: that is content inside git, not a
file name. Among several uploaded Track-1 bundles:
    NEWEST  the one whose tip every other tip is an ancestor of
    STALE   a bundle whose tip is an ancestor of the newest (resuming from it would silently drop work)
    FORK    two tips where neither descends from the other: a repository-integrity problem for the Founder (§098)
"""
import os
import re
import shutil
import subprocess
import tempfile

from .intake import git

TAG = re.compile(r"^track1-empire-01-candidate-")


def track1_tags(bundle_record):
    return {t: v for t, v in (bundle_record.get("tags") or {}).items() if TAG.match(t)}


def self_classification(inspected):
    """Classification for an inspected artifact that carries Track-1 candidate tags, else None (by content only)."""
    from .intake import walk_payloads
    tags = {}
    for _, r in walk_payloads(inspected):
        if r.get("kind") == "GIT_BUNDLE":
            tags.update(track1_tags(r))
    if not tags:
        return None
    return {"class": "TRACK1_SELF", "why": "carries Track-1 candidate tags %s" % sorted(tags)[-3:]}


def choose(bundles, workdir=None):
    """bundles: [(sha256, path)]. Returns {'newest', 'stale', 'fork', 'tips'}; never raises for a bad set (that is data)."""
    wd = tempfile.mkdtemp(prefix="resume-", dir=workdir)
    try:
        git("init", "-q", "--bare", wd)
        tips = {}
        for sha, path in bundles:
            heads = git("bundle", "list-heads", path).splitlines()
            refs = [ln.split(" ", 1)[1] for ln in heads if " " in ln and ln.split(" ", 1)[1] == "refs/heads/track1-empire-01"]
            if not refs:
                continue
            git("fetch", "-q", path, "refs/heads/track1-empire-01:refs/b/%s" % sha[:16], cwd=wd)
            tips[sha] = git("rev-parse", "refs/b/%s" % sha[:16], cwd=wd)
        if not tips:
            return {"newest": None, "stale": [], "fork": [], "tips": {}}

        def anc(a, b):
            return a == b or subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=wd).returncode == 0

        newest = [s for s, t in tips.items() if all(anc(o, t) for o in tips.values())]
        if not newest:
            fork = sorted(s for s, t in tips.items() if not any(anc(t, o) and t != o for o in tips.values()))
            return {"newest": None, "stale": [], "fork": fork, "tips": tips}
        n = sorted(newest)[0]
        stale = sorted(s for s, t in tips.items() if t != tips[n])
        return {"newest": n, "stale": stale, "fork": [], "tips": tips,
                "sameTipCopies": sorted(s for s, t in tips.items() if t == tips[n] and s != n)}
    finally:
        shutil.rmtree(wd, ignore_errors=True)

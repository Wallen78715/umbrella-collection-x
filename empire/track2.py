"""TRACK2_INTAKE — verify the Track-2 package's own test suite (directive §062: 'tests'), never adopt it.

The suite runs in a disposable clone at the Track-2 ref under a SourceGuard. Its frozen dependencies are materialised
from ANCHORED bundles at the exact commit+tree Track 2 pins (git identity = identical content). Substitutes are
labelled: Track 2's own materialize.py would refuse any bundle other than its pinned MIND-MASTER.bundle, so this run
is evidence ABOUT Track 2, not a reproduction OF Track 2's gate.

Every failure record is attributed to a cause with its evidence type. An UNATTRIBUTED failure is a finding against
Track 2 until explained; attribution never turns a failure into a pass.
"""
import os
import re
import shutil
import subprocess
import tempfile

from .intake import git
from .lock import SourceGuard, SourceMoved

CAUSES = ("WHITEBOXX_ABSENT_DIRECT", "WHITEBOXX_ABSENT_WORKER_IMPORT", "WHITEBOXX_ABSENT_SESSION_AUTHORITY",
          "MIND_MASTER_BUNDLE_ABSENT", "UNATTRIBUTED")


def attribute(block):
    """Cause of one unittest failure/error block. Evidence types, strongest first."""
    low = block.lower()
    if "frozen-systems/whiteboxx" in low or "whiteboxx" in low or "wbx" in low:
        return "WHITEBOXX_ABSENT_DIRECT"                   # the traceback itself names WHITEBOXX
    if "worker exited" in low:
        return "WHITEBOXX_ABSENT_WORKER_IMPORT"            # edge/whiteboxx workers import WHITEBOXX's `backbone`
    if "keyerror: 'challenge'" in low:
        return "WHITEBOXX_ABSENT_SESSION_AUTHORITY"        # Founder sessions need WHITEBOXX; no challenge is issued
    if "mind-master" in low or "f54f6cbc" in low:
        return "MIND_MASTER_BUNDLE_ABSENT"
    return "UNATTRIBUTED"


def parse(output):
    summary = re.findall(r"^Ran (\d+) tests? in", output, re.M)
    per_test = {}
    for m in re.finditer(r"^(test_\w+) \((\S+)\)\s*(?:\n.*?)?\.\.\. (ok|FAIL|ERROR|skipped)", output, re.M):
        per_test[m.group(2) + "." + m.group(1)] = m.group(3)
    blocks = {}
    for b in re.split(r"\n={20,}\n", output):
        m = re.match(r"(ERROR|FAIL): (\S+) \((\S+)\)", b)
        if m:
            blocks[m.group(3)] = attribute(b)
    tail = re.findall(r"^(OK|FAILED \(.*\))\s*$", output, re.M)
    return {"ran": int(summary[-1]) if summary else 0, "final": tail[-1] if tail else None,
            "passed": sum(1 for v in per_test.values() if v == "ok"), "perTest": per_test, "attribution": blocks}


def run_suite(track2_bundle, ref, expect, deps, workdir=None, timeout=1800):
    """deps: {ENV_VAR: {'bundle', 'commit', 'tree'} or {'path'}}; every materialised dependency is identity-checked."""
    wd = tempfile.mkdtemp(prefix="t2-", dir=workdir)
    rec = {"ref": ref, "expect": expect, "dependencies": {}, "result": "NOT_RUN"}
    try:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        for var, d in sorted(deps.items()):
            if "path" in d:
                env[var] = d["path"]
                rec["dependencies"][var] = {"substitute": d.get("label", "path"), "path": os.path.basename(d["path"])}
                continue
            root = os.path.join(wd, var.lower())
            git("clone", "-q", d["bundle"], root)
            git("-c", "advice.detachedHead=false", "checkout", "-q", "--detach", d["commit"], cwd=root)
            got = (git("rev-parse", "HEAD", cwd=root), git("rev-parse", "HEAD^{tree}", cwd=root))
            if got != (d["commit"], d["tree"]):
                rec["result"] = "REFUSED_DEPENDENCY_IDENTITY"
                return rec
            env[var] = root
            rec["dependencies"][var] = {"commit": d["commit"], "tree": d["tree"], "fromBundleSha256": d.get("sha256")}
        src = os.path.join(wd, "track2")
        git("clone", "-q", track2_bundle, src)
        git("-c", "advice.detachedHead=false", "checkout", "-q", "--detach", ref, cwd=src)
        got = {"commit": git("rev-parse", "HEAD", cwd=src), "tree": git("rev-parse", "HEAD^{tree}", cwd=src)}
        rec["identity"] = got
        if got != expect:
            rec["result"] = "REFUSED_IDENTITY_MISMATCH"
            return rec
        try:
            with SourceGuard(src):
                p = subprocess.run(["python3", "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=src, env=env,
                                   capture_output=True, text=True, timeout=timeout)
        except SourceMoved as e:
            rec.update(result="VOID_SOURCE_MOVED", detail=str(e)[:300])
            return rec
        parsed = parse(p.stdout + "\n" + p.stderr)
        rec.update(parsed, sourceUnchanged=True)
        causes = {}
        for c in parsed["attribution"].values():
            causes[c] = causes.get(c, 0) + 1
        rec["causes"] = dict(sorted(causes.items()))
        unattributed = causes.get("UNATTRIBUTED", 0)
        rec["result"] = ("GREEN" if parsed["final"] == "OK" and parsed["ran"] > 0 else
                         "PARTIAL_ALL_FAILURES_ATTRIBUTED_TO_MISSING_DEPENDENCIES" if not unattributed and parsed["ran"] > 0
                         else "NOT_GREEN_UNATTRIBUTED_FAILURES")
        return rec
    finally:
        shutil.rmtree(wd, ignore_errors=True)

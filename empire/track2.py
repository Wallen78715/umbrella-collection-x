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
from .child_env import child_env
from .child_run import run_limited
from .lock import SourceGuard, SourceMoved

CAUSES = ("WHITEBOXX_ABSENT_DIRECT", "WHITEBOXX_ABSENT_WORKER_IMPORT", "WHITEBOXX_ABSENT_SESSION_AUTHORITY",
          "MIND_MASTER_BUNDLE_ABSENT", "UNATTRIBUTED")


def attribute(block, present=()):
    """Cause of one unittest failure/error block. Evidence types, strongest (most specific) first. A dependency that
    WAS supplied (`present`: its environment variable names) can never be blamed as absent: that failure is real."""
    low = block.lower()
    if "f54f6cbc" in low and "does not match" in low:
        return "MIND_MASTER_SUBSTITUTE_REFUSED"             # Track 2 correctly refuses anything but its pinned bundle
    wbx_present = "UMBRELLA_WBX_ROOT" in present
    if not wbx_present and ("frozen-systems/whiteboxx" in low or "whiteboxx" in low or "wbx" in low):
        return "WHITEBOXX_ABSENT_DIRECT"                   # the traceback itself names WHITEBOXX
    if not wbx_present and "worker exited" in low:
        return "WHITEBOXX_ABSENT_WORKER_IMPORT"            # edge/whiteboxx workers import WHITEBOXX's `backbone`
    if not wbx_present and "keyerror: 'challenge'" in low:
        return "WHITEBOXX_ABSENT_SESSION_AUTHORITY"        # Founder sessions need WHITEBOXX; no challenge is issued
    if "mind-master" in low or "f54f6cbc" in low:
        return "MIND_MASTER_BUNDLE_ABSENT"
    return "UNATTRIBUTED"


# Outcomes are taken from unittest's own result object, never from verbose text: worker output interleaves with
# verbose lines and a text parser miscounts (it did: 'passed=75' came from a regex; see ACCOUNTING in the record).
RUNNER = r'''
import json, sys, unittest
sys.path.insert(0, "tests")
out = {"success": [], "records": [], "skipped": [], "expectedFailure": [], "unexpectedSuccess": [], "started": []}
class R(unittest.TextTestResult):
    def startTest(self, t):
        super().startTest(t); out["started"].append(t.id())
    def addSuccess(self, t):
        super().addSuccess(t); out["success"].append(t.id())
    def _rec(self, kind, t, err, sub=None):
        level = "SUBTEST" if sub is not None else ("SETUP" if type(t).__name__ == "_ErrorHolder" else "TEST")
        tid = t.id() if level != "SUBTEST" else sub.test_case.id()
        out["records"].append({"kind": kind, "level": level, "id": tid if level != "SETUP" else t.description,
                               "text": self._exc_info_to_string(err, t if level != "SUBTEST" else sub)})
    def addFailure(self, t, err):
        super().addFailure(t, err); self._rec("FAIL", t, err)
    def addError(self, t, err):
        super().addError(t, err); self._rec("ERROR", t, err)
    def addSubTest(self, t, sub, err):
        super().addSubTest(t, sub, err)
        if err is not None:
            self._rec("FAIL" if issubclass(err[0], t.failureException) else "ERROR", sub, err, sub=sub)
    def addSkip(self, t, r):
        super().addSkip(t, r); out["skipped"].append(t.id())
    def addExpectedFailure(self, t, e):
        super().addExpectedFailure(t, e); out["expectedFailure"].append(t.id())
    def addUnexpectedSuccess(self, t):
        super().addUnexpectedSuccess(t); out["unexpectedSuccess"].append(t.id())
suite = unittest.defaultTestLoader.discover("tests")
out["discovered"] = suite.countTestCases()
res = unittest.TextTestRunner(resultclass=R, verbosity=0, stream=sys.stderr).run(suite)
out["testsRun"], out["failures"], out["errors"] = res.testsRun, len(res.failures), len(res.errors)
print("EMPIRE_T2_JSON=" + json.dumps(out))
'''


def account(o):
    """The reconciliation, as arithmetic over recorded outcomes (no text parsing)."""
    bad_tests = {r["id"] for r in o["records"] if r["level"] in ("TEST", "SUBTEST")}
    per_test_records = {}
    for r in o["records"]:
        if r["level"] in ("TEST", "SUBTEST"):
            per_test_records[r["id"]] = per_test_records.get(r["id"], 0) + 1
    levels = {}
    for r in o["records"]:
        levels[r["level"]] = levels.get(r["level"], 0) + 1
    passed = len(set(o["success"]) - bad_tests)
    a = {"discovered": o.get("discovered"), "neverStarted": (o["discovered"] - o["testsRun"]) if o.get("discovered") else None,
         "testsRun": o["testsRun"], "passed": passed, "testsNotPassing": len(bad_tests),
         "skipped": len(o["skipped"]), "expectedFailure": len(o["expectedFailure"]),
         "unexpectedSuccess": len(o["unexpectedSuccess"]),
         "records": len(o["records"]), "recordsByLevel": dict(sorted(levels.items())),
         "testsWithMoreThanOneRecord": {k: v for k, v in sorted(per_test_records.items()) if v > 1},
         "unittestSummary": {"failures": o["failures"], "errors": o["errors"]}}
    a["identityTestsRun"] = (a["passed"] + a["testsNotPassing"] + a["skipped"] + a["expectedFailure"] +
                             a["unexpectedSuccess"] == a["testsRun"])
    a["identityRecords"] = (a["records"] == o["failures"] + o["errors"])
    a["explanation"] = ("%d records = %d test-level + %d subtest-level + %d setup-level; setup-level records are not tests "
                        "and are not counted in testsRun; %d tests never started because their class/module setup failed"
                        % (a["records"], levels.get("TEST", 0), levels.get("SUBTEST", 0), levels.get("SETUP", 0),
                           a["neverStarted"] or 0))
    return a


def run_suite(track2_bundle, ref, expect, deps, workdir=None, timeout=1800):
    """deps: {ENV_VAR: {'bundle', 'commit', 'tree'} or {'path'}}; every materialised dependency is identity-checked."""
    wd = tempfile.mkdtemp(prefix="t2-", dir=workdir)
    import time as _time
    rec = {"ref": ref, "expect": expect, "dependencies": {}, "result": "NOT_RUN",
           "at": _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime())}
    try:
        env = child_env(os.path.join(wd, "home"))            # Track-2 code never sees the builder's environment (H15)
        os.makedirs(env["HOME"], exist_ok=True)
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
                p = run_limited(["python3", "-c", RUNNER], src, env, timeout)                   # bounded (H18)
        except SourceMoved as e:
            rec.update(result="VOID_SOURCE_MOVED", detail=str(e)[:300])
            return rec
        line = next((ln for ln in p.stdout.splitlines() if ln.startswith("EMPIRE_T2_JSON=")), None)
        if line is None:
            rec.update(result="ERROR", detail=(p.stderr.strip().splitlines() or ["no output"])[-1][:300])
            return rec
        import json as _json
        o = _json.loads(line[len("EMPIRE_T2_JSON="):])
        acc = account(o)
        attribution = {"%s:%s" % (r["level"], r["id"]): attribute(r["text"], present=tuple(deps)) for r in o["records"]}
        # the last lines of each record, so any attribution can be judged from the evidence itself
        rec["recordExcerpts"] = {"%s:%s" % (r["level"], r["id"]): r["text"][-600:] for r in o["records"][:100]}
        causes = {}
        for c in attribution.values():
            causes[c] = causes.get(c, 0) + 1
        rec.update(sourceUnchanged=True, ran=acc["testsRun"], passed=acc["passed"], accounting=acc,
                   attribution=dict(sorted(attribution.items())), causes=dict(sorted(causes.items())),
                   final="OK" if not o["records"] else "FAILED (failures=%d, errors=%d)" % (o["failures"], o["errors"]))
        unattributed = causes.get("UNATTRIBUTED", 0)
        rec["result"] = ("NOTHING_RAN" if acc["testsRun"] == 0 else          # a run of nothing is its own verdict
                         "GREEN" if not o["records"] else
                         "PARTIAL_ALL_FAILURES_ATTRIBUTED_TO_MISSING_DEPENDENCIES" if not unattributed
                         else "NOT_GREEN_UNATTRIBUTED_FAILURES")
        return rec
    finally:
        shutil.rmtree(wd, ignore_errors=True)

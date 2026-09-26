"""PASSPORT PROBE PRIMITIVE (§054): restore a sovereign system from its bundle at a pinned commit+tree and run one
read-only probe in a child process, under a SourceGuard. Shared by every live adapter; owned by Track 1 because it is
Empire onboarding machinery, not product logic (ownership decision recorded in docs/OWNERSHIP.md).

run_pinned() returns (record, output_dict_or_None). The record already carries the terminal state for every failure:
NOT_CONFIGURED, UNAVAILABLE, REFUSED_IDENTITY_MISMATCH, ERROR. On success the caller decides CONNECTED/VERIFIED.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

from .intake import resolve_ref, git, IntakeError
from .child_env import child_env
from .child_run import run_limited
from .lock import SourceGuard, SourceMoved

MARK = "EMPIRE_PROBE_JSON="


def run_pinned(system, bundle, pin, code, workdir=None, timeout=300, now=None):
    rec = {"system": system, "pin": dict(pin),
           "at": now if now is not None else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "method": "restore bundle at pin -> child process -> disposable runtime root -> read-only calls"}
    if not bundle or not os.path.isfile(bundle):
        rec.update(state="NOT_CONFIGURED", why="no %s bundle configured for this run" % system)
        return rec, None
    wd = tempfile.mkdtemp(prefix="live-", dir=workdir)
    tree_root = os.path.join(wd, "sys")
    try:
        try:
            git("clone", "-q", bundle, tree_root)
            git("-c", "advice.detachedHead=false", "checkout", "-q", "--detach", resolve_ref(tree_root, pin["ref"]), cwd=tree_root)
        except IntakeError as e:
            rec.update(state="UNAVAILABLE", why="bundle could not be restored at the pin: %s" % str(e)[:200])
            return rec, None
        got = {"commit": git("rev-parse", "HEAD", cwd=tree_root), "tree": git("rev-parse", "HEAD^{tree}", cwd=tree_root)}
        rec["observedIdentity"] = got
        if got != {"commit": pin["commit"], "tree": pin["tree"]}:
            rec.update(state="REFUSED_IDENTITY_MISMATCH", why="restored %s/%s, pinned %s/%s"
                       % (got["commit"][:12], got["tree"][:12], pin["commit"][:12], pin["tree"][:12]))
            return rec, None
        env = child_env(os.path.join(wd, "home"))            # product code never sees the builder's environment (H15)
        os.makedirs(env["HOME"], exist_ok=True)
        try:
            with SourceGuard(tree_root):
                p = run_limited([sys.executable, "-I", "-B", "-c", code], tree_root, env, timeout)   # bounded (H18)
        except SourceMoved as e:
            rec.update(state="ERROR", why="the probe changed the system's source tree: %s" % str(e)[:200])
            return rec, None
        except subprocess.TimeoutExpired:
            rec.update(state="UNAVAILABLE", why="probe timed out after %ss" % timeout)
            return rec, None
        line = next((ln for ln in p.stdout.splitlines() if ln.startswith(MARK)), None)
        if p.returncode != 0 or line is None:
            rec.update(state="ERROR", why="probe failed: %s" % (p.stderr.strip().splitlines() or ["no output"])[-1][:300])
            return rec, None
        return rec, json.loads(line[len(MARK):])
    finally:
        shutil.rmtree(wd, ignore_errors=True)


def judge(rec, laws):
    """laws: {name: bool}. Every law must hold for VERIFIED; any broken law is a CONTRACT_VIOLATION."""
    rec["laws"] = laws
    broken = sorted(k for k, v in laws.items() if not v)
    if broken:
        rec.update(state="CONTRACT_VIOLATION", why="%s did not behave as it says about itself: %s" % (rec["system"], broken))
        return rec
    rec["state"] = "VERIFIED"
    rec["meaning"] = ("At %s the pinned %s answered read-only calls and every self-described law held. "
                      "This is a probe result, not a live connection." % (rec["at"], rec["system"]))
    return rec

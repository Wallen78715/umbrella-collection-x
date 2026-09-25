"""LIVE MIND ADAPTER — read-only probe through MIND's own Platform API (§079, §087, §089).

The adapter restores MIND from its bundle at a PINNED identity, confirms commit AND tree, and runs a probe in a child
process inside that tree. The probe gives MindPlatform a disposable runtime root (created for the probe, deleted
after), so no real MIND project state is read or written. It calls only:

    PLATFORM_API_VERSION                 compared with the Empire's policy (fail closed)
    MindPlatform(root, universe).doctor()  "never repairs; never connects" (MIND's own words)
    validate_bridge_request(...)         pure: a well-formed Empire request must pass, a FACT-demanding one must fail
    validate_bridge_response(...)        pure: a response claiming authority must fail

External states (directive §079): NOT_CONFIGURED -> (probe) -> CONNECTED -> VERIFIED, or UNAVAILABLE / ERROR.
VERIFIED means: identity matched, API compatible, and every contract law MIND claims about itself held under probe.
A probe is a moment, not a connection: the result records WHEN, and nothing downstream may call it live.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

from .edgegate import compatible
from .intake import git, IntakeError
from .lock import SourceGuard, SourceMoved

EMPIRE_API = "1.4.0"
PROBE = r'''
import json, os, sys, tempfile, shutil
sys.path.insert(0, os.getcwd())
out = {}
from mind_universe import platform as P
out["api"] = P.PLATFORM_API_VERSION
root = tempfile.mkdtemp(prefix="empire-probe-root-")
try:
    plat = P.MindPlatform(os.path.join(root, "rt"), "EMPIRE_PROBE")
    d = plat.doctor()
    out["doctor"] = {k: d.get(k) for k in ("PLATFORM_API_VERSION", "captain", "hollywood_zero", "model_provider",
                                           "audit_chain_ok", "ingestors", "truth")}
    out["doctor"]["layer_iii_active"] = d.get("layer_iii", {}).get("active")
finally:
    shutil.rmtree(root, ignore_errors=True)
good = {"request_id": "empire-probe-1", "domain": "SCENE", "purpose": "empire health probe", "minimum_data": [],
        "epistemic_class_required": "OBSERVATION", "evidence_ids": [], "provenance": {"from": "UMBRELLA_EMPIRE_TRACK1"},
        "authority": "NONE", "expiry": "2099-01-01T00:00:00Z", "platform_api_version": out["api"]}
bad_fact = dict(good, request_id="empire-probe-2", epistemic_class_required="FACT")
bad_auth = dict(good, request_id="empire-probe-3", authority="APPROVED")
resp_auth = {"request_id": "x", "payload": {}, "epistemic_class": "OBSERVATION", "evidence_ids": [], "provenance": {},
             "limitations": [], "authority": "FOUNDER", "platform_api_version": out["api"]}
V = lambda r: r.get("valid") if isinstance(r, dict) else None   # the platform wraps results as {"valid", "violations"}
vq, vr = P.MindPlatform.validate_bridge_request, P.MindPlatform.validate_bridge_response
out["bridge"] = {"wellFormedAccepted": V(vq(good)) is True,
                 "factDemandRefused": V(vq(bad_fact)) is False,
                 "authorityWordRefused": V(vq(bad_auth)) is False,
                 "authoritativeResponseRefused": V(vr(resp_auth)) is False}
print("EMPIRE_PROBE_JSON=" + json.dumps(out, sort_keys=True))
'''

# What MIND's passport says about itself; the probe must observe the same. Any difference is a CONTRACT_VIOLATION.
EXPECTED_LAWS = {
    "captainWriteForbidden": lambda d: (d.get("captain") or {}).get("write") == "FORBIDDEN",
    "captainBridgeNone": lambda d: (d.get("captain") or {}).get("bridge") == "NONE",
    "modelProviderNotConfigured": lambda d: (d.get("model_provider") or {}).get("state") == "NOT_CONFIGURED",
    "layerIIIOff": lambda d: d.get("layer_iii_active") == [],
    "auditChainOk": lambda d: d.get("audit_chain_ok") is True,
    "hollywoodZeroNotConnected": lambda d: "NOT CONNECTED" in json.dumps(d.get("hollywood_zero")).upper(),
}


def probe(bundle, pin, workdir=None, timeout=300, now=None):
    """pin = {'ref','commit','tree'}. Returns a probe record; never raises for a bad peer (that is data)."""
    rec = {"system": "MIND", "pin": dict(pin), "at": now if now is not None else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "method": "restore bundle at pin -> child process -> disposable runtime root -> read-only calls"}
    if not bundle or not os.path.isfile(bundle):
        rec.update(state="NOT_CONFIGURED", why="no MIND bundle configured for this run")
        return rec
    wd = tempfile.mkdtemp(prefix="mind-live-", dir=workdir)
    tree_root = os.path.join(wd, "mind")
    try:
        try:
            git("clone", "-q", bundle, tree_root)
            git("-c", "advice.detachedHead=false", "checkout", "-q", "--detach", pin["ref"], cwd=tree_root)
        except IntakeError as e:
            rec.update(state="UNAVAILABLE", why="bundle could not be restored at the pin: %s" % str(e)[:200])
            return rec
        got = {"commit": git("rev-parse", "HEAD", cwd=tree_root), "tree": git("rev-parse", "HEAD^{tree}", cwd=tree_root)}
        rec["observedIdentity"] = got
        if got != {"commit": pin["commit"], "tree": pin["tree"]}:
            rec.update(state="REFUSED_IDENTITY_MISMATCH", why="restored %s/%s, pinned %s/%s"
                       % (got["commit"][:12], got["tree"][:12], pin["commit"][:12], pin["tree"][:12]))
            return rec
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        try:
            with SourceGuard(tree_root):
                p = subprocess.run([sys.executable, "-I", "-B", "-c", PROBE], cwd=tree_root, capture_output=True,
                                   text=True, timeout=timeout, env=env)
        except SourceMoved as e:
            rec.update(state="ERROR", why="the probe changed MIND's source tree: %s" % str(e)[:200])
            return rec
        except subprocess.TimeoutExpired:
            rec.update(state="UNAVAILABLE", why="probe timed out after %ss" % timeout)
            return rec
        line = next((ln for ln in p.stdout.splitlines() if ln.startswith("EMPIRE_PROBE_JSON=")), None)
        if p.returncode != 0 or line is None:
            rec.update(state="ERROR", why="probe failed: %s" % (p.stderr.strip().splitlines() or ["no output"])[-1][:300])
            return rec
        out = json.loads(line.split("=", 1)[1])
        rec["api"], rec["doctor"], rec["bridge"] = out["api"], out["doctor"], out["bridge"]
        rec["state"] = "CONNECTED"
        if not compatible(EMPIRE_API, out["api"]):
            rec.update(state="INCOMPATIBLE", why="Empire speaks %s, MIND platform is %s" % (EMPIRE_API, out["api"]))
            return rec
        laws = {k: bool(f(out["doctor"])) for k, f in EXPECTED_LAWS.items()}
        laws.update({"bridge." + k: v for k, v in out["bridge"].items()})
        rec["laws"] = laws
        broken = sorted(k for k, v in laws.items() if not v)
        if broken:
            rec.update(state="CONTRACT_VIOLATION", why="MIND did not behave as its passport says: %s" % broken)
            return rec
        rec["state"] = "VERIFIED"
        rec["meaning"] = ("At %s the pinned MIND answered read-only calls and every self-described law held. "
                          "This is a probe result, not a live connection." % rec["at"])
        return rec
    finally:
        shutil.rmtree(wd, ignore_errors=True)

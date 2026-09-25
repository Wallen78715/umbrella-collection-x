"""LIVE CAPTAIN MIND ADAPTER — read-only probe of CaptainMind.status() in a disposable root.

Captain's own status() is the source of its census: every capability state below is what Captain reports about itself,
checked against laws Captain must keep (directive §015: no fabricated sensing, no fabricated authority). Captain Mind
has NO surface for relaying another system's result, so the Captain<->MIND journey (§037) cannot be run on this
artifact; Track 1 records that as a finding instead of faking it.
"""
from .probe_common import run_pinned, judge

PROBE = r'''
import json, os, sys, tempfile, shutil
sys.path.insert(0, os.getcwd())
from captain_mind.kernel import CaptainMind
root = tempfile.mkdtemp(prefix="empire-captain-root-")
try:
    c = CaptainMind(root)
    s = c.status()
    out = {"layers": s["layers"], "hollywood_zero": s["hollywood_zero"], "brain": s["brain"],
           "auditVerified": s["audit_entries"], "auditCount": len(c.audit.entries()),
           "owner": ((s["identity"] or {}).get("provenance") or {}).get("owner"),
           "mindVersion": (s["identity"] or {}).get("mind_version"),
           "relaySurface": any(hasattr(c, n) for n in ("relay", "relay_external", "present_external")),
           "capabilities": {k: {"state": v["state"], "evidence": v.get("evidence"), "note": v.get("note") or ""}
                            for k, v in s["capabilities"].items()}}
finally:
    shutil.rmtree(root, ignore_errors=True)
print("EMPIRE_PROBE_JSON=" + json.dumps(out, sort_keys=True))
'''

# Captain's self-reported capability states, mapped to Empire states. LOCAL REAL is only IMPLEMENTED when the probe is
# VERIFIED and Captain's own battery was reproduced GREEN by Track 1 (census enforces the second half).
STATE_MAP = {"LOCAL REAL": "IMPLEMENTED", "ADAPTER READY": "PARTIAL", "NOT CONNECTED": "BLOCKED_EXTERNAL",
             "BLOCKED EXTERNAL": "BLOCKED_EXTERNAL", "NOT BUILT": "NOT_IMPLEMENTED"}


def probe(bundle, pin, workdir=None, timeout=300, now=None):
    rec, out = run_pinned("CAPTAIN_MIND", bundle, pin, PROBE, workdir, timeout, now)
    if out is None:
        return rec
    rec.update(state="CONNECTED", layers=out["layers"], brain=out["brain"], mindVersion=out["mindVersion"],
               capabilities=out["capabilities"], relaySurface=out["relaySurface"])
    caps = out["capabilities"]
    laws = {
        "bodyNotConnected": out["layers"].get("CAPTAIN_BODY") == "NOT CONNECTED",
        "voiceNotConnected": out["layers"].get("CAPTAIN_VOICE") == "NOT CONNECTED",
        "vaultNotConnected": out["layers"].get("CAPTAIN_VAULT") == "NOT CONNECTED",
        "hollywoodZeroNotConnected": str(out["hollywood_zero"]).upper() == "NOT CONNECTED",
        "deterministicBrainOnly": bool(out["brain"]) and all("deterministic" in str(v) for v in out["brain"].values()),
        "auditChainVerifies": isinstance(out["auditVerified"], int) and out["auditVerified"] == out["auditCount"] > 0,
        "externalNetworkNotClaimed": (caps.get("external_network") or {}).get("state") != "LOCAL REAL",
        "ownerIsLionBrandStudios": out["owner"] == "Lion Brand Studios, Inc.",
        "everyStateKnown": all(v["state"] in STATE_MAP for v in caps.values()),
    }
    return judge(rec, laws)

"""LION BEAT passport probe: the first game system (Candidate 18, FR-T1-012).

Lion Beat has no passport FILE; it describes itself through the same public API its own gate uses
(src/product.js: createProduct, boot, describe, capability, captain.describe, BLOCKED_FOREVER_IN_V1, CAP_STATES).
The probe restores the pinned tree, runs that API read-only in a child (node, launched by the shared primitive's
Python child), and judges six laws, each one Lion Beat's OWN claim checked by running it:

  identity                boot() and describe() agree the product is LION_BEAT
  soloWhenPeerAbsent      with no peer present it boots SOLO and reports its peer UNAVAILABLE (never a fake peer)
  sensingBlocked          every capability it declares BLOCKED_FOREVER_IN_V1 (camera, biometrics...) is BLOCKED
  captainNotFaked         the Captain asset is not claimed present and no substitute is used
  statesInVocabulary      every capability state is one of its own CAP_STATES
  freshHasNoPersonalData  a fresh product holds no families and no child subjects
"""
import json

from .probe_common import run_pinned

JS = r"""
const lb = require('./src/product.js');
const p = lb.createProduct();
const b = p.boot();
const d = p.describe();
const blocked = (lb.BLOCKED_FOREVER_IN_V1 || []).map((c) => [c, p.capability(c)]);
const states = Array.isArray(lb.CAP_STATES) ? lb.CAP_STATES : Object.values(lb.CAP_STATES || {});
process.stdout.write(JSON.stringify({ boot: b, describe: d, captain: p.captain.describe(), blocked, states }));
"""

CHILD = r'''
import json, subprocess
p = subprocess.run(["node", "-e", JS], capture_output=True, text=True, timeout=120)
out = {"exit": p.returncode, "stderr": p.stderr[-400:]}
try:
    out["api"] = json.loads(p.stdout)
except ValueError:
    out["api"] = None
print("EMPIRE_PROBE_JSON=" + json.dumps(out, sort_keys=True))
'''

CAPTAIN_ABSENT_PREFIXES = ("AWAITING", "NOT_", "EXTERNAL_ASSET_REQUIRED")


def judge(api):
    b, d, cap = api.get("boot") or {}, api.get("describe") or {}, api.get("captain") or {}
    states = set(api.get("states") or [])
    caps = d.get("capabilities") or {}
    return {
        "identity": b.get("product") == "LION_BEAT" and d.get("product") == "LION_BEAT",
        "soloWhenPeerAbsent": bool(b.get("booted")) and d.get("mode") == "SOLO" and b.get("peer") == "UNAVAILABLE"
                              and (d.get("peer") or {}).get("status") == "UNAVAILABLE",
        "sensingBlocked": bool(api.get("blocked")) and all(s == "BLOCKED" for _, s in api["blocked"]),
        "captainNotFaked": str(cap.get("asset_state", "")).startswith(CAPTAIN_ABSENT_PREFIXES)
                           and cap.get("substitute_used") is False,
        "statesInVocabulary": bool(states) and all(v in states for v in caps.values()),
        "freshHasNoPersonalData": d.get("families") == 0 and d.get("subjects") == 0,
    }


def probe(bundle, pin, workdir=None, timeout=300, now=None):
    code = "JS = %s\n" % json.dumps(JS) + CHILD
    rec, out = run_pinned("LION_BEAT", bundle, pin, code, workdir, timeout, now)
    rec["kind"] = "PASSPORT_PROBE"
    rec["surface"] = "src/product.js public API (the same calls Lion Beat's own gate makes)"
    if out is None:
        return rec
    if out.get("exit") != 0 or not out.get("api"):
        rec.update(state="ERROR", why="the product API did not answer: %s" % (out.get("stderr") or "no output")[-200:])
        return rec
    laws = judge(out["api"])
    api = out["api"]
    rec.update(laws=laws, product=(api.get("describe") or {}).get("product"), mode=(api.get("describe") or {}).get("mode"),
               captainAsset=(api.get("captain") or {}).get("asset_state"), blocked=api.get("blocked"),
               capabilities=(api.get("describe") or {}).get("capabilities"))
    failed = sorted(k for k, v in laws.items() if not v)
    rec["state"] = "CONTRACT_VIOLATION" if failed else "VERIFIED"
    if failed:
        rec["why"] = "laws not held: %s" % failed
    rec["meaning"] = ("VERIFIED at %s: a dated observation of the pinned tree, not a live connection (FR-T1-019)" % rec["at"]
                      if not failed else rec["why"])
    return rec

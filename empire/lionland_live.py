"""LION LAND passport probe (baseline 169a581).

Lion Land describes itself through its own machine-readable, read-only diagnostics (manifest-commands.json lists
'diagnose'; the HTTP surface /diagnostics is 'machine-readable, read-only'). The probe restores the pinned tree, runs
`node tools/lionland.js diagnose` in a child, and judges eight laws, each one Lion Land's OWN claim checked by running it
(no vocabulary law: Lion Land exports no capability-state vocabulary, and Track 1 does not invent one):

  identity                product is 'lionland' and the report carries a schema version
  noExternalDependencies  runtime.external_deps == 0 (RESTORE.md: no network, no npm install)
  childSensingNeverActive camera, GPS and money are never active; AR and VR are never active
  bridgesNotFaked         every bridge to another Lion product is BLOCKED_EXTERNAL (nothing is connected)
  adaptersHonest          an adapter with no provider is not ready and says why
  secretsNeverRevealed    secrets are reported by NAME and PRESENCE only, never a value
  freshStoreEmpty         a fresh restore holds no world and no child data
  readinessConsistent     'ready' only when no readiness reason is outstanding
"""
import json

from .probe_common import run_pinned

CHILD = r'''
import json, subprocess
p = subprocess.run(["node", "tools/lionland.js", "diagnose"], capture_output=True, text=True, timeout=120)
out = {"exit": p.returncode, "stderr": p.stderr[-400:]}
try:
    out["diag"] = json.loads(p.stdout)
except ValueError:
    out["diag"] = None
print("EMPIRE_PROBE_JSON=" + json.dumps(out, sort_keys=True))
'''

ACTIVE = ("ON", "ACTIVE", "READY", "CONNECTED", "ENABLED", "LIVE")
SENSITIVE = ("cap_camera", "cap_gps", "cap_money", "cap_ar", "cap_vr")


def judge(d):
    caps = d.get("capabilities") or {}
    adapters = d.get("adapters") or []
    secrets = d.get("secrets") or []
    bridges = {k: v for k, v in caps.items() if k.startswith("cap_bridge_")}
    return {
        "identity": d.get("product") == "lionland" and d.get("schema_version") is not None,
        "noExternalDependencies": (d.get("runtime") or {}).get("external_deps") == 0,
        "childSensingNeverActive": all(str(caps.get(c, "OFF")).upper() not in ACTIVE for c in SENSITIVE),
        "bridgesNotFaked": bool(bridges) and all(v == "BLOCKED_EXTERNAL" for v in bridges.values()),
        "adaptersHonest": all((not a.get("ready")) and a.get("reason") for a in adapters
                              if "no provider" in str(a.get("reason", "")) or a.get("state") == "BLOCKED_EXTERNAL"),
        "secretsNeverRevealed": all(set(s) <= {"name", "present"} for s in secrets),
        "freshStoreEmpty": (d.get("store") or {}).get("state") == "EMPTY",
        "readinessConsistent": (not d.get("readiness")) or not d.get("readiness_reasons"),
    }


def probe(bundle, pin, workdir=None, timeout=300, now=None):
    rec, out = run_pinned("LION_LAND", bundle, pin, CHILD, workdir, timeout, now)
    rec["kind"] = "PASSPORT_PROBE"
    rec["surface"] = "node tools/lionland.js diagnose (Lion Land's own machine-readable, read-only diagnostics)"
    if out is None:
        return rec
    if out.get("exit") != 0 or not out.get("diag"):
        rec.update(state="ERROR", why="diagnostics did not answer: %s" % (out.get("stderr") or "no output")[-200:])
        return rec
    d = out["diag"]
    laws = judge(d)
    rec.update(laws=laws, product=d.get("product"), capabilities=d.get("capabilities"),
               readiness=d.get("readiness"), store=(d.get("store") or {}).get("state"))
    failed = sorted(k for k, v in laws.items() if not v)
    rec["state"] = "CONTRACT_VIOLATION" if failed else "VERIFIED"
    if failed:
        rec["why"] = "laws not held: %s" % failed
    rec["meaning"] = ("VERIFIED at %s: a dated observation of the pinned tree, not a live connection (FR-T1-019)" % rec["at"]
                      if not failed else rec["why"])
    return rec

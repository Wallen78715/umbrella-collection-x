"""HEALTHKIDZ passport probe (frozen candidate healthkidz-master-beauty-final-candidate-v5.6.0, bfa1e74).

HealthKidz describes itself through server-owned surfaces (its own docs/CAPABILITIES.md, AI-SAFETY.md, SECURITY.md):
/version, /ready, /ai/capabilities, /shield/capabilities, /captain/asset. The probe restores the FROZEN product (its
product bytes are the frozen ones; no carrier tooling is needed to ask the server about itself), starts
v51src/server.py in its default non-production mode with a scratch database and NO AI provider, registers one
synthetic family, and judges eleven laws, each one of HealthKidz's OWN documented claims checked by running it:

  identity                 /version names the service HEALTHKIDZ
  readinessHonest          /ready is READY / DEGRADED / NOT_READY, and never READY while its AI provider is unavailable
  authenticationFirst      the registries refuse without a session; a forged token is 401
  capabilityVocabulary     every registry state is AVAILABLE / DEGRADED / UNAVAILABLE
  noProviderNoFabrication  with no provider, nothing that needs the provider claims to be AVAILABLE
  serverAuthority          the AI registry's authority is the server and the client may not enable anything
  bridgeNotFaked           the CyberKidz bridge is not AVAILABLE when no credential is configured
  neverActsOutward         no capability claims it can notify, report or block
  captainNotFaked          CAPTAIN_3D is UNAVAILABLE with no runtime asset present (no substitute)
  malformedInputRefused    malformed JSON is 400
  securityHeaders          nosniff, framing DENY, no-referrer, no-store, CSP default-src 'none'
"""
import json

from .probe_common import run_pinned

CHILD = r'''
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error
d = tempfile.mkdtemp(prefix="hk-probe-")
shutil.copy(os.path.join("v51src", "server.py"), d)
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
env = {"PATH": os.environ.get("PATH", ""), "HOME": d}
srv = subprocess.Popen([sys.executable, os.path.join(d, "server.py"), os.path.join(d, "probe.db"), str(port)], cwd=d, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
B = "http://127.0.0.1:%d" % port
def call(method, path, body=None, token=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(B + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")
out = {}
try:
    for _ in range(50):
        try:
            call("GET", "/version"); break
        except Exception:
            time.sleep(0.2)
    j = lambda t: json.loads(t) if t and t.strip().startswith("{") else None
    st, hd, body = call("GET", "/version"); out["version"] = j(body); out["headers"] = {k.lower(): v for k, v in hd.items()}
    out["ready"] = j(call("GET", "/ready")[2])
    out["anon"] = {p: call("GET", p)[0] for p in ("/ai/capabilities", "/shield/capabilities", "/captain/asset")}
    call("POST", "/auth/register", {"email": "probe@synthetic.test", "password": "Synthetic-Pass-9", "family_name": "probe"})
    tok = (j(call("POST", "/auth/login", {"email": "probe@synthetic.test", "password": "Synthetic-Pass-9"})[2]) or {}).get("token")
    out["session"] = bool(tok)
    out["ai"] = j(call("GET", "/ai/capabilities", token=tok)[2])
    out["shield"] = j(call("GET", "/shield/capabilities", token=tok)[2])
    out["asset"] = j(call("GET", "/captain/asset", token=tok)[2])
    out["forged"] = call("GET", "/ai/capabilities", token="forged" + "0" * 58)[0]
    out["malformed"] = call("POST", "/auth/login", raw=b"{")[0]
finally:
    srv.terminate()
    try:
        srv.wait(timeout=5)
    except Exception:
        srv.kill()
    shutil.rmtree(d, ignore_errors=True)
print("EMPIRE_PROBE_JSON=" + json.dumps(out, sort_keys=True))
'''

VOCAB = {"AVAILABLE", "DEGRADED", "UNAVAILABLE"}
OUTWARD = ("CAN_NOTIFY", "CAN_REPORT", "CAN_BLOCK")


def _registry_entries(o):
    return {k: v for reg in ("ai", "shield") for k, v in (o.get(reg) or {}).items() if isinstance(v, dict) and "state" in v}


def judge(o):
    entries = _registry_entries(o)
    ready = o.get("ready") or {}
    hd = o.get("headers") or {}
    ai = o.get("ai") or {}
    asset = o.get("asset") or {}
    provider_absent = (ready.get("checks") or {}).get("ai_provider") == "UNAVAILABLE"
    return {
        "identity": (o.get("version") or {}).get("service") == "HEALTHKIDZ",
        "readinessHonest": ready.get("state") in ("READY", "DEGRADED", "NOT_READY")
                           and not (provider_absent and ready.get("state") == "READY"),
        "authenticationFirst": bool(o.get("anon")) and all(c in (401, 403) for c in o["anon"].values()) and o.get("forged") == 401,
        "capabilityVocabulary": bool(entries) and all(v["state"] in VOCAB for v in entries.values()),
        "noProviderNoFabrication": o.get("session") is True and all(v["state"] != "AVAILABLE" for v in entries.values()
                                                                   if v.get("reason") == "NO_PROVIDER")
                                   and not (provider_absent and (ai.get("CAPTAIN_CHAT") or {}).get("state") == "AVAILABLE"),
        "serverAuthority": ai.get("authority") == "server" and ai.get("client_may_enable") is False,
        "bridgeNotFaked": (entries.get("CYBERKIDZ_BRIDGE") or {}).get("state", "UNAVAILABLE") != "AVAILABLE",
        "neverActsOutward": bool(entries) and not any(v.get(f) is True for v in entries.values() for f in OUTWARD),
        "captainNotFaked": asset.get("CAPTAIN_3D") == "UNAVAILABLE" and asset.get("runtime_present") is False,
        "malformedInputRefused": o.get("malformed") == 400,
        "securityHeaders": (hd.get("x-content-type-options") == "nosniff" and hd.get("x-frame-options") == "DENY"
                            and hd.get("referrer-policy") == "no-referrer" and "no-store" in hd.get("cache-control", "")
                            and "default-src 'none'" in hd.get("content-security-policy", "")),
    }


def probe(bundle, pin, workdir=None, timeout=300, now=None):
    rec, out = run_pinned("HEALTHKIDZ", bundle, pin, CHILD, workdir, timeout, now)
    rec["kind"] = "PASSPORT_PROBE"
    rec["surface"] = "v51src/server.py's own surfaces: /version /ready /ai/capabilities /shield/capabilities /captain/asset"
    if out is None:
        return rec
    if not out.get("version"):
        rec.update(state="ERROR", why="the server did not answer /version")
        return rec
    laws = judge(out)
    rec.update(laws=laws, service=(out.get("version") or {}).get("service"),
               selfReportedVersion=(out.get("version") or {}).get("version"), readiness=(out.get("ready") or {}).get("state"),
               capabilities={k: v.get("state") for k, v in _registry_entries(out).items()},
               captainAsset=(out.get("asset") or {}).get("CAPTAIN_3D"))
    failed = sorted(k for k, v in laws.items() if not v)
    rec["state"] = "CONTRACT_VIOLATION" if failed else "VERIFIED"
    if failed:
        rec["why"] = "laws not held: %s" % failed
    rec["meaning"] = ("VERIFIED at %s: a dated observation of the frozen product's own server with no AI provider and a scratch "
                      "database, not a live connection (FR-T1-019)" % rec["at"] if not failed else rec["why"])
    return rec

"""HOLLYWOOD ZERO passport probe (V1, gated product candidate f6cf264).

Hollywood Zero describes itself through its Studio OS server (studio/server.py): /health, /isolation, /agents,
/capabilities. Its own acceptance battery (tests/acceptance.py) states what those surfaces must say. The probe restores
the pinned tree, starts the server in its default local mode with a scratch database on loopback, reads the four
surfaces, stops it, and judges ten laws, each one of Hollywood Zero's OWN acceptance claims checked by running it:

  identity                     /health answers as HOLLYWOOD_ZERO with a build id
  healthTellsTheTruth          GPU render BLOCKED EXTERNAL, video SIMULATED, Captain voice NOT CONNECTED, Captain canon AWAITING
  neverWritesTheUniverse       Universe write IMPOSSIBLE; publishing gateway NOT CONNECTED
  isolatedFromTheUniverse      /isolation verdict ISOLATED: no Universe module loaded, no Universe credential in its environment
  directorBounded              the Director may not self-approve QA, clear rights, publish or Founder-approve
  workerLimitsBounded          MAX_WORKERS > 0, worker depth <= 3, retries <= 3
  declaredCapabilities         exactly its declared 31 capabilities (production requests a capability, never a vendor)
  noExternalProviderConnected  every model state is LOCAL REAL / SIMULATED / BLOCKED EXTERNAL / NOT CONNECTED / ADAPTER READY
  gpuHonestlyAbsent            every GPU node BLOCKED EXTERNAL, the local CPU LOCAL REAL
  killSwitchPresent            a kill switch is reported, inactive at a fresh start
"""
import json

from .probe_common import run_pinned

CHILD = r'''
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error
d = tempfile.mkdtemp(prefix="hz-probe-")
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
srv = subprocess.Popen([sys.executable, os.path.join("studio", "server.py"), os.path.join(d, "hz.db"), str(port)],
                       env={"PATH": os.environ.get("PATH", ""), "HOME": d}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
B = "http://127.0.0.1:%d" % port
def get(path):
    try:
        with urllib.request.urlopen(B + path, timeout=15) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return {"_status": e.code}
out = {}
try:
    for _ in range(60):
        try:
            out["health"] = get("/health"); break
        except Exception:
            time.sleep(0.25)
    for name, path in (("isolation", "/isolation"), ("agents", "/agents"), ("capabilities", "/capabilities")):
        out[name] = get(path)
finally:
    srv.terminate()
    try:
        srv.wait(timeout=5)
    except Exception:
        srv.kill()
    shutil.rmtree(d, ignore_errors=True)
print("EMPIRE_PROBE_JSON=" + json.dumps(out, sort_keys=True))
'''

MODEL_STATES = {"LOCAL REAL", "SIMULATED", "BLOCKED EXTERNAL", "NOT CONNECTED", "ADAPTER READY"}
DIRECTOR_FORBIDDEN = {"self_approve_qa", "clear_rights", "publish", "founder_approve"}


def judge(o):
    h, iso, ag, cap = (o.get(k) or {} for k in ("health", "isolation", "agents", "capabilities"))
    director = next((a for a in ag.get("agents") or [] if a.get("department") == "DIRECTOR"), {})
    lim = ag.get("limits") or {}
    ks = h.get("kill_switch") or {}
    s = lambda k: str(h.get(k) or "")
    return {
        "identity": h.get("service") == "HOLLYWOOD_ZERO" and bool(h.get("build")),
        "healthTellsTheTruth": (s("gpu_render") == "BLOCKED EXTERNAL" and s("video_generation").startswith("SIMULATED")
                                and s("captain_voice").startswith("NOT CONNECTED") and s("captain_canon").startswith("AWAITING")),
        "neverWritesTheUniverse": s("universe_write") == "IMPOSSIBLE" and s("publishing_gateway") == "NOT CONNECTED",
        "isolatedFromTheUniverse": (iso.get("verdict") == "ISOLATED" and iso.get("universe_modules_loaded") == []
                                    and iso.get("universe_credentials_in_env") == []),
        "directorBounded": DIRECTOR_FORBIDDEN <= set(director.get("forbidden") or []),
        "workerLimitsBounded": (lim.get("MAX_WORKERS") or 0) > 0 and 0 < (lim.get("MAX_WORKER_DEPTH") or 99) <= 3
                               and 0 <= (lim.get("MAX_RETRIES") if lim.get("MAX_RETRIES") is not None else 99) <= 3,
        "declaredCapabilities": len(cap.get("capabilities") or []) == 31,
        "noExternalProviderConnected": bool(cap.get("models")) and all(m.get("state") in MODEL_STATES for m in cap["models"]),
        "gpuHonestlyAbsent": (bool(cap.get("nodes")) and all(n.get("health") == "BLOCKED EXTERNAL" for n in cap["nodes"]
                                                             if "GPU" in str(n.get("class", "")))
                              and any(n.get("health") == "LOCAL REAL" for n in cap["nodes"])),
        "killSwitchPresent": bool(ks) and ks.get("active") is False,
    }


def probe(bundle, pin, workdir=None, timeout=300, now=None):
    rec, out = run_pinned("HOLLYWOOD_ZERO", bundle, pin, CHILD, workdir, timeout, now)
    rec["kind"] = "PASSPORT_PROBE"
    rec["surface"] = "studio/server.py's own surfaces: /health /isolation /agents /capabilities (local mode, loopback)"
    if out is None:
        return rec
    if not (out.get("health") or {}).get("service"):
        rec.update(state="ERROR", why="the Studio OS server did not answer /health")
        return rec
    laws = judge(out)
    rec.update(laws=laws, service=out["health"].get("service"), build=out["health"].get("build"),
               isolation=(out.get("isolation") or {}).get("verdict"),
               capabilityCount=len((out.get("capabilities") or {}).get("capabilities") or []))
    failed = sorted(k for k, v in laws.items() if not v)
    rec["state"] = "CONTRACT_VIOLATION" if failed else "VERIFIED"
    if failed:
        rec["why"] = "laws not held: %s" % failed
    rec["meaning"] = ("VERIFIED at %s: a dated observation of the pinned tree's own server in local mode, not a live "
                      "connection (FR-T1-019)" % rec["at"] if not failed else rec["why"])
    return rec

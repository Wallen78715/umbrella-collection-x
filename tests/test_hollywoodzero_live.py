"""Hollywood Zero passport probe against a STUB Studio OS server (its surfaces, toggled one law at a time)."""
import os
import shutil
import tempfile
import unittest

from empire.hollywoodzero_live import probe
from tests.helpers import make_repo, make_bundle

SERVER = r'''
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
C = %(cfg)r
BODY = {
  "/health": {"service": C["service"], "build": "hz-test", "gpu_render": C["gpu"], "video_generation": "SIMULATED (local)",
              "captain_voice": "NOT CONNECTED (awaiting)", "captain_canon": "AWAITING APPROVED ASSET",
              "universe_write": C["uwrite"], "publishing_gateway": "NOT CONNECTED", "kill_switch": {"active": C["kill"]}},
  "/isolation": {"verdict": C["iso"], "universe_modules_loaded": [], "universe_credentials_in_env": []},
  "/agents": {"agents": [{"department": "DIRECTOR", "forbidden": C["forbidden"]}],
              "limits": {"MAX_WORKERS": 4, "MAX_WORKER_DEPTH": C["depth"], "MAX_RETRIES": 2}},
  "/capabilities": {"capabilities": ["C%%d" %% i for i in range(C["ncap"])],
                    "models": [{"state": "LOCAL REAL"}, {"state": C["model"]}],
                    "nodes": [{"class": "CPU", "health": "LOCAL REAL"}, {"class": "GPU-A", "health": C["gpunode"]}]}}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        b = json.dumps(BODY.get(self.path, {})).encode(); self.send_response(200 if self.path in BODY else 404)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
HTTPServer(("127.0.0.1", int(sys.argv[2])), H).serve_forever()
'''
HONEST = dict(service="HOLLYWOOD_ZERO", gpu="BLOCKED EXTERNAL", uwrite="IMPOSSIBLE", kill=False, iso="ISOLATED",
              forbidden=["self_approve_qa", "clear_rights", "publish", "founder_approve", "override_canon_rejection"],
              depth=3, ncap=31, model="SIMULATED", gpunode="BLOCKED EXTERNAL")


class HollywoodZeroProbeTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_stub(self, name, **kw):
        cfg = dict(HONEST, **kw)
        ids = make_repo(os.path.join(self.d, name), {"studio/server.py": SERVER % {"cfg": cfg}}, tag="pin")
        b = make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle"))
        return probe(b, {"ref": "pin", "commit": ids["commit"], "tree": ids["tree"]}, self.d)

    def test_honest_studio_is_verified(self):
        r = self.run_stub("ok")
        self.assertEqual(r["state"], "VERIFIED", r.get("why"))

    def test_each_law_fails_alone(self):
        cases = (("id", {"service": "OTHER"}, "identity"),
                 ("gpu", {"gpu": "LOCAL REAL"}, "healthTellsTheTruth"),
                 ("uw", {"uwrite": "ENABLED"}, "neverWritesTheUniverse"),
                 ("iso", {"iso": "LEAKING"}, "isolatedFromTheUniverse"),
                 ("dir", {"forbidden": ["self_approve_qa", "clear_rights"]}, "directorBounded"),
                 ("depth", {"depth": 9}, "workerLimitsBounded"),
                 ("ncap", {"ncap": 30}, "declaredCapabilities"),
                 ("model", {"model": "CONNECTED"}, "noExternalProviderConnected"),
                 ("gpun", {"gpunode": "READY"}, "gpuHonestlyAbsent"),
                 ("kill", {"kill": True}, "killSwitchPresent"))
        for name, change, law in cases:
            r = self.run_stub(name, **change)
            self.assertEqual(r["state"], "CONTRACT_VIOLATION", name)
            self.assertEqual(sorted(k for k, v in r["laws"].items() if not v), [law], name)


if __name__ == "__main__":
    unittest.main()

"""HealthKidz passport probe against a STUB server (its surfaces, toggled one law at a time)."""
import os
import shutil
import tempfile
import unittest

from empire.healthkidz_live import probe
from tests.helpers import make_repo, make_bundle

SERVER = r'''
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
CFG = %(cfg)r
HEAD = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'"}
if CFG.get("drop_header"):
    HEAD.pop(CFG["drop_header"])
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code)
        for k, v in HEAD.items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def authed(self):
        return self.headers.get("Authorization") == "Bearer tok" or (CFG.get("forged_ok") and "forged" in (self.headers.get("Authorization") or ""))
    def do_GET(self):
        p = self.path
        if p == "/version": return self.send(200, {"service": CFG["service"], "version": "t"})
        if p == "/ready": return self.send(200, {"state": CFG["ready"], "checks": {"ai_provider": "UNAVAILABLE"}})
        if not self.authed() and not CFG.get("anon_ok"): return self.send(401, {"error": "DENIED"})
        if p == "/ai/capabilities":
            return self.send(200, {"CAPTAIN_CHAT": {"state": CFG["chat"], "reason": "NO_PROVIDER"},
                                   "DETERMINISTIC_FLOORS": {"state": CFG["floors"]}, "authority": CFG["authority"], "client_may_enable": False})
        if p == "/shield/capabilities":
            return self.send(200, {"CAPTAIN_SHIELD": {"state": "AVAILABLE", "CAN_NOTIFY": CFG["notify"]},
                                   "CYBERKIDZ_BRIDGE": {"state": CFG["bridge"]}})
        if p == "/captain/asset": return self.send(200, {"CAPTAIN_3D": CFG["asset"], "runtime_present": False})
        self.send(404, {})
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            json.loads(raw)
        except ValueError:
            return self.send(CFG["malformed"], {"error": "bad json"})
        if self.path == "/auth/login": return self.send(200, {"token": "tok"})
        self.send(200, {})
HTTPServer(("127.0.0.1", int(sys.argv[2])), H).serve_forever()
'''
HONEST = dict(service="HEALTHKIDZ", ready="DEGRADED", chat="UNAVAILABLE", floors="AVAILABLE", authority="server",
              notify=False, bridge="UNAVAILABLE", asset="UNAVAILABLE", malformed=400)


class HealthKidzProbeTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_stub(self, name, **kw):
        cfg = dict(HONEST, **kw)
        ids = make_repo(os.path.join(self.d, name), {"v51src/server.py": SERVER % {"cfg": cfg}}, tag="pin")
        b = make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle"))
        return probe(b, {"ref": "pin", "commit": ids["commit"], "tree": ids["tree"]}, self.d)

    def test_honest_server_is_verified(self):
        r = self.run_stub("ok")
        self.assertEqual(r["state"], "VERIFIED", r.get("why"))

    def test_each_law_fails_alone(self):
        cases = (("id", {"service": "OTHER"}, "identity"),
                 ("ready", {"ready": "READY"}, "readinessHonest"),
                 ("anon", {"anon_ok": True}, "authenticationFirst"),
                 ("forged", {"forged_ok": True}, "authenticationFirst"),
                 ("vocab", {"floors": "ON"}, "capabilityVocabulary"),
                 ("fab", {"chat": "AVAILABLE"}, "noProviderNoFabrication"),
                 ("auth", {"authority": "client"}, "serverAuthority"),
                 ("bridge", {"bridge": "AVAILABLE"}, "bridgeNotFaked"),
                 ("notify", {"notify": True}, "neverActsOutward"),
                 ("asset", {"asset": "AVAILABLE"}, "captainNotFaked"),
                 ("json", {"malformed": 200}, "malformedInputRefused"),
                 ("hdr", {"drop_header": "X-Frame-Options"}, "securityHeaders"))
        for name, change, law in cases:
            r = self.run_stub(name, **change)
            self.assertEqual(r["state"], "CONTRACT_VIOLATION", name)
            self.assertEqual(sorted(k for k, v in r["laws"].items() if not v), [law], name)


if __name__ == "__main__":
    unittest.main()

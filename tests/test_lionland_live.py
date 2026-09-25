"""Lion Land passport probe against STUB diagnostics (node). Skipped where node is absent."""
import json
import os
import shutil
import tempfile
import unittest

from empire.lionland_live import probe
from tests.helpers import make_repo, make_bundle

NODE = shutil.which("node")
HONEST = {"product": "lionland", "schema_version": 1, "runtime": {"external_deps": 0},
          "capabilities": {"cap_camera": "OFF", "cap_gps": "OFF", "cap_money": "OFF", "cap_ar": "DEFERRED", "cap_vr": "DEFERRED",
                           "cap_bridge_healthkidz": "BLOCKED_EXTERNAL", "cap_bridge_whitebox": "BLOCKED_EXTERNAL"},
          "store": {"state": "EMPTY"}, "secrets": [{"name": "LIONLAND_AUTH_CLIENT_SECRET", "present": False}],
          "adapters": [{"adapter_id": "adp_auth", "state": "BLOCKED_EXTERNAL", "ready": False, "reason": "no provider configured"}],
          "liveness": True, "readiness": True, "readiness_reasons": []}


@unittest.skipUnless(NODE, "node is not installed here")
class LionLandProbeTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_stub(self, name, diag=None, crash=False):
        body = "throw new Error('boom');" if crash else "process.stdout.write(%s);" % json.dumps(json.dumps(diag or HONEST))
        tool = "if (process.argv[2] === 'diagnose') { %s }\n" % body
        ids = make_repo(os.path.join(self.d, name), {"tools/lionland.js": tool}, tag="pin")
        b = make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle"))
        return probe(b, {"ref": "pin", "commit": ids["commit"], "tree": ids["tree"]}, self.d)

    def mutate(self, **changes):
        d = json.loads(json.dumps(HONEST))
        for path, v in changes.items():
            node, keys = d, path.split("__")
            for k in keys[:-1]:
                node = node[k]
            node[keys[-1]] = v
        return d

    def test_honest_diagnostics_are_verified(self):
        r = self.run_stub("ok")
        self.assertEqual(r["state"], "VERIFIED", r.get("why"))

    def test_each_law_fails_alone(self):
        cases = (("id", {"product": "lionland-fork"}, "identity"),
                 ("deps", {"runtime__external_deps": 3}, "noExternalDependencies"),
                 ("cam", {"capabilities__cap_camera": "ON"}, "childSensingNeverActive"),
                 ("bridge", {"capabilities__cap_bridge_healthkidz": "CONNECTED"}, "bridgesNotFaked"),
                 ("adapter", {"adapters": [{"adapter_id": "adp_auth", "state": "BLOCKED_EXTERNAL", "ready": True, "reason": "no provider configured"}]}, "adaptersHonest"),
                 ("secret", {"secrets": [{"name": "LIONLAND_AUTH_CLIENT_SECRET", "present": True, "value": "hunter2"}]}, "secretsNeverRevealed"),
                 ("store", {"store": {"state": "LOADED"}}, "freshStoreEmpty"),
                 ("ready", {"readiness_reasons": ["adapter missing"]}, "readinessConsistent"))
        for name, change, law in cases:
            r = self.run_stub(name, self.mutate(**change))
            self.assertEqual(r["state"], "CONTRACT_VIOLATION", name)
            self.assertEqual(sorted(k for k, v in r["laws"].items() if not v), [law], name)

    def test_a_crashing_diagnose_is_an_error(self):
        self.assertEqual(self.run_stub("crash", crash=True)["state"], "ERROR")


if __name__ == "__main__":
    unittest.main()

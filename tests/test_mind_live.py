"""The live adapter against STUB MINDs built at test time: honest, lying, incompatible, crashing, tree-writing."""
import os
import shutil
import tempfile
import unittest

from empire.mind_live import probe
from tests.helpers import make_repo, make_bundle

HONEST = r'''
import os
PLATFORM_API_VERSION = "%(api)s"
def _v(ok): return {"valid": ok, "violations": [] if ok else ["no"]}
class MindPlatform:
    def __init__(self, root, universe_id):
        os.makedirs(root, exist_ok=True)
        %(crash)s
    def doctor(self):
        %(touch)s
        return {"PLATFORM_API_VERSION": PLATFORM_API_VERSION, "captain": {"write": "%(write)s", "bridge": "NONE"},
                "hollywood_zero": {"status": "NOT CONNECTED"}, "model_provider": {"state": "NOT_CONFIGURED"},
                "audit_chain_ok": True, "ingestors": [], "truth": "OBSERVATION", "layer_iii": {"active": []}}
    @staticmethod
    def validate_bridge_request(r):
        if %(lie)s: return _v(True)
        return _v(r.get("epistemic_class_required") not in ("FACT", "CANON") and r.get("authority") in (None, "NONE"))
    @staticmethod
    def validate_bridge_response(r):
        if %(lie)s: return _v(True)
        return _v(r.get("authority") == "NONE")
'''


class LiveAdapterTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def stub(self, name, api="1.4.0", lie=False, crash=False, touch=False, write="FORBIDDEN"):
        src = HONEST % {"api": api, "lie": lie, "write": write,
                        "crash": "raise RuntimeError('boom')" if crash else "pass",
                        "touch": "open('leak.txt', 'w').close()" if touch else "pass"}
        ids = make_repo(os.path.join(self.d, name), {"mind_universe/__init__.py": "", "mind_universe/platform.py": src},
                        tag="pin")
        b = make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle"))
        return b, {"ref": "pin", "commit": ids["commit"], "tree": ids["tree"]}

    def test_honest_mind_is_verified(self):
        b, pin = self.stub("honest")
        r = probe(b, pin, self.d, now="T")
        self.assertEqual(r["state"], "VERIFIED", r.get("why"))
        self.assertTrue(all(r["laws"].values()))
        self.assertIn("not a live connection", r["meaning"])

    def test_probe_time_is_the_one_given_or_now(self):
        b, pin = self.stub("t1")
        self.assertEqual(probe(b, pin, self.d, now="T")["at"], "T")
        self.assertRegex(probe(b, pin, self.d)["at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_output_followed_by_a_failing_exit_is_an_error(self):
        b, pin = self.stub("exit1")
        import subprocess as sp
        root = os.path.join(self.d, "exit1")
        with open(os.path.join(root, "mind_universe", "__init__.py"), "w") as f:
            # prints its result (flushed), then exits 1: output alone must never outweigh a failing exit
            f.write("import atexit, os, sys\natexit.register(lambda: (sys.stdout.flush(), os._exit(1)))\n")
        sp.run(["git", "commit", "-qam", "exit1"], cwd=root, env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"), check=True)
        sp.run(["git", "tag", "-f", "pin"], cwd=root, check=True, capture_output=True)
        b2 = make_bundle(root, os.path.join(self.d, "exit1b.bundle"))
        ids = {"commit": sp.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip(),
               "tree": sp.run(["git", "rev-parse", "HEAD^{tree}"], cwd=root, capture_output=True, text=True).stdout.strip()}
        r = probe(b2, {"ref": "pin", "commit": ids["commit"], "tree": ids["tree"]}, self.d)
        self.assertEqual(r["state"], "ERROR")

    def test_lying_validators_are_caught(self):
        b, pin = self.stub("liar", lie=True)
        r = probe(b, pin, self.d)
        self.assertEqual(r["state"], "CONTRACT_VIOLATION")
        self.assertFalse(r["laws"]["bridge.factDemandRefused"])

    def test_broken_self_law_is_caught(self):
        b, pin = self.stub("writer", write="ALLOWED")
        self.assertEqual(probe(b, pin, self.d)["state"], "CONTRACT_VIOLATION")

    def test_incompatible_platform(self):
        b, pin = self.stub("v2", api="2.0.0")
        self.assertEqual(probe(b, pin, self.d)["state"], "INCOMPATIBLE")

    def test_crash_is_error_not_verified(self):
        b, pin = self.stub("crash", crash=True)
        r = probe(b, pin, self.d)
        self.assertEqual(r["state"], "ERROR")
        self.assertIn("boom", r["why"])

    def test_probe_that_changes_mind_tree_is_error(self):
        b, pin = self.stub("toucher", touch=True)
        self.assertEqual(probe(b, pin, self.d)["state"], "ERROR")

    def test_identity_mismatch_refused_before_running(self):
        b, pin = self.stub("idm")
        r = probe(b, dict(pin, tree="0" * 40), self.d)
        self.assertEqual(r["state"], "REFUSED_IDENTITY_MISMATCH")
        self.assertNotIn("laws", r)

    def test_not_configured_and_unavailable(self):
        self.assertEqual(probe(None, {"ref": "x", "commit": "a", "tree": "b"})["state"], "NOT_CONFIGURED")
        b, pin = self.stub("gone")
        self.assertEqual(probe(b, dict(pin, ref="no-such-tag"), self.d)["state"], "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()

"""FR-T1-039: Track 1's HealthKidz full-proof driver, bound to the frozen manifest, against a miniature HealthKidz-shaped
git repository (its gate and recovery verifier stubbed)."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import make_repo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRIVER = os.path.join(ROOT, "empire", "drivers", "healthkidz_master.py")
GATE = '''import json, os, sys
run, phase = sys.argv[1], sys.argv[2]
ev = os.path.join(os.environ["HK_ROOT"], "healthkidz", "master", "evidence"); os.makedirs(ev, exist_ok=True)
p = os.path.join(ev, "master-gate-%s.json" % run)
st = json.load(open(p)) if os.path.exists(p) else {"HEAD": "h", "HEAD_now": "h", "phases": {}}
ok = not (phase == os.environ.get("STUB_BAD_PHASE") and run == os.environ.get("STUB_BAD_RUN"))
if phase == "skeptic" and run == os.environ.get("STUB_SWAP_RUN"):
    open(os.path.join(os.environ["HK_ROOT"], "product.js"), "w").write("substituted during the run")
st["phases"][phase] = {"ok": ok}
json.dump(st, open(p, "w")); sys.exit(0 if ok else 1)
'''
RECOVERY = 'if [ "$STUB_RECOVERY_FAIL" = "1" ]; then echo nope; exit 1; fi\necho "RECOVERY VERIFY OK - stub"\n'
PRODUCT = "the frozen product\n"


class HealthKidzCarrierDriverTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.repo = os.path.join(self.d, "hk")
        self.ids = make_repo(self.repo, {"product.js": PRODUCT, "healthkidz/master/master_gate.py": GATE,
                                         "healthkidz/recovery/verify.sh": RECOVERY}, tag="carrier")
        self.manifest = {"product.js": hashlib.sha256(PRODUCT.encode()).hexdigest()}

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_driver(self, bound=True, manifest=None, **stub):
        env = dict(os.environ, **{k: str(v) for k, v in stub.items()})
        if bound:
            env.update(HK_FROZEN_MANIFEST=json.dumps({"files": manifest or self.manifest}),
                       HK_CARRIER_COMMIT=self.ids["commit"], HK_CARRIER_TREE=self.ids["tree"])
        r = subprocess.run([sys.executable, DRIVER], cwd=self.repo, env=env, capture_output=True, text=True, timeout=120)
        return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])

    def test_bound_and_everything_holding_is_green(self):
        rc, v = self.run_driver()
        self.assertEqual((rc, v["verdict"], v["tests_pass"], v["byteIdentityEveryRun"], v["recoveryVerify"]),
                         (0, "GATE_GREEN", 30, True, True))
        self.assertIn("not at the frozen commit", v["statement"])

    def test_an_unbound_driver_refuses(self):
        rc, v = self.run_driver(bound=False)
        self.assertEqual((rc, v["verdict"], v["failed"]), (1, "GATE_RED", ["NOT_BOUND"]))

    def test_product_bytes_that_differ_from_the_frozen_manifest_are_red(self):
        rc, v = self.run_driver(manifest={"product.js": "0" * 64})
        self.assertEqual((rc, v["verdict"], v["byteIdentityEveryRun"]), (1, "GATE_RED", False))

    def test_a_product_substituted_during_a_run_is_red(self):
        rc, v = self.run_driver(STUB_SWAP_RUN="track1-r2")
        self.assertEqual((rc, v["verdict"]), (1, "GATE_RED"))
        self.assertFalse(v["runs"][1]["byteIdentityAfter"])
        self.assertTrue(v["runs"][0]["byteIdentityAfter"])

    def test_a_failed_recovery_check_or_phase_is_red(self):
        self.assertEqual(self.run_driver(STUB_RECOVERY_FAIL=1)[1]["verdict"], "GATE_RED")
        rc, v = self.run_driver(STUB_BAD_PHASE="skeptic", STUB_BAD_RUN="track1-r3")
        self.assertEqual((rc, v["verdict"], v["failed"]), (1, "GATE_RED", ["skeptic"]))

    def test_a_moved_carrier_is_red(self):
        env_commit = self.ids["commit"]
        subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "moved"], cwd=self.repo, check=True,
                       env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))
        rc, v = self.run_driver()                                  # still bound to the ORIGINAL carrier identity
        self.assertEqual(v["verdict"], "GATE_RED")
        self.assertFalse(v["runs"][0]["carrierStable"])
        self.assertTrue(env_commit)


if __name__ == "__main__":
    unittest.main()

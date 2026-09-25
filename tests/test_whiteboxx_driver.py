"""Track 1's WHITEBOXX gate driver against a miniature WHITEBOXX-shaped repository (its own functions stubbed)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRIVER = os.path.join(ROOT, "empire", "drivers", "whiteboxx_gate.py")
MANIFEST = '''import os
def applicable_set(test_dir, root=None):
    return sorted(n for n in os.listdir(test_dir) if n.startswith("test_") and not n.startswith("test_hist"))
def gate_report(executed, test_dir, root=None):
    app = set(applicable_set(test_dir)); ran = {os.path.basename(p) for p in executed}
    cov = len(app & ran) / len(app) if app else 0.0
    return {"applicable": len(app), "coverage_of_applicable": cov, "may_be_called_full": cov == 1.0,
            "excluded_individually_accounted_for": 1}
'''
CENSUS = '''def verify(root=None, run=True):
    return {"ok": %s, "proven_rows": 2, "proven_verified": 2, "findings": []}
'''


class WhiteboxxDriverTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def repo(self, census_ok=True, failing=False):
        for p, t in (("ops/__init__.py", ""), ("ops/manifest.py", MANIFEST), ("product/__init__.py", ""),
                     ("product/census.py", CENSUS % census_ok),
                     ("tests/test_a.py", "import os, sys\nassert os.environ['WBC_ROOT']\nsys.exit(0)\n"),
                     ("tests/test_b.py", "import sys\nsys.exit(%d)\n" % (1 if failing else 0)),
                     ("tests/test_hist_old.py", "import sys\nsys.exit(1)\n")):      # historical: never run
            os.makedirs(os.path.dirname(os.path.join(self.d, p)) or self.d, exist_ok=True)
            with open(os.path.join(self.d, p), "w") as f:
                f.write(t)
        p = subprocess.run([sys.executable, DRIVER], cwd=self.d, capture_output=True, text=True, timeout=60)
        return p.returncode, json.loads(p.stdout.strip().splitlines()[-1])

    def test_all_applicable_batteries_passing_and_census_ok_is_green(self):
        rc, v = self.repo()
        self.assertEqual((rc, v["verdict"], v["tests_pass"], v["tests_fail"], v["batteries"]), (0, "GATE_GREEN", 2, 0, 2))
        self.assertTrue(v["mayBeCalledFull"])

    def test_a_failing_battery_is_red(self):
        rc, v = self.repo(failing=True)
        self.assertEqual((rc, v["verdict"], v["failed"]), (1, "GATE_RED", ["test_b.py"]))

    def test_a_census_that_does_not_verify_is_red_even_when_batteries_pass(self):
        rc, v = self.repo(census_ok=False)
        self.assertEqual((rc, v["verdict"], v["tests_fail"]), (1, "GATE_RED", 0))


if __name__ == "__main__":
    unittest.main()

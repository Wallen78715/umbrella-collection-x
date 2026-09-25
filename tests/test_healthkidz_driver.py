"""Track 1's HealthKidz full-proof driver against a miniature HealthKidz-shaped repository (its gate stubbed)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRIVER = os.path.join(ROOT, "empire", "drivers", "healthkidz_master.py")
GATE = '''import json, os, sys
run, phase = sys.argv[1], sys.argv[2]
ev = os.path.join(os.environ["HK_ROOT"], "healthkidz", "master", "evidence"); os.makedirs(ev, exist_ok=True)
p = os.path.join(ev, "master-gate-%%s.json" %% run)
st = json.load(open(p)) if os.path.exists(p) else {"HEAD": "h", "HEAD_now": "h", "phases": {}}
ok = not (phase == "%(bad_phase)s" and run == "%(bad_run)s")
st["phases"][phase] = {"ok": ok}; st["HEAD_now"] = "%(head_now)s"
json.dump(st, open(p, "w")); sys.exit(0 if ok else 1)
'''


class HealthKidzDriverTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_driver(self, bad_phase="", bad_run="", head_now="h"):
        p = os.path.join(self.d, "healthkidz", "master", "master_gate.py")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(GATE % {"bad_phase": bad_phase, "bad_run": bad_run, "head_now": head_now})
        r = subprocess.run([sys.executable, DRIVER], cwd=self.d, capture_output=True, text=True, timeout=120)
        return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])

    def test_three_runs_of_ten_phases_all_passing_is_green(self):
        rc, v = self.run_driver()
        self.assertEqual((rc, v["verdict"], v["tests_pass"], v["tests_fail"]), (0, "GATE_GREEN", 30, 0))

    def test_one_failing_phase_in_one_run_is_red(self):
        rc, v = self.run_driver(bad_phase="skeptic", bad_run="track1-r2")
        self.assertEqual((rc, v["verdict"], v["tests_fail"], v["failed"]), (1, "GATE_RED", 1, ["skeptic"]))

    def test_a_head_that_moved_during_a_run_is_red(self):
        rc, v = self.run_driver(head_now="moved")
        self.assertEqual((rc, v["verdict"]), (1, "GATE_RED"))


if __name__ == "__main__":
    unittest.main()

"""H18: product code runs with bounded output, memory and file size (FR-T1-036)."""
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import unittest

from empire.child_run import run_limited, LIMITS
from empire.reproduce import reproduce
from tests.helpers import make_repo, make_bundle


class ChildRunTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def py(self, code, **limits):
        return run_limited([sys.executable, "-c", code], self.d, {"PATH": os.environ["PATH"]}, 60, limits=limits)

    def test_noisy_output_is_kept_as_a_bounded_tail(self):
        before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        p = self.py("import sys; sys.stdout.write('x' * 60_000_000); print('\\nMARKER=last')")
        grown_mb = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before) // 1024
        self.assertEqual(p.returncode, 0)
        self.assertTrue(p.truncated)
        self.assertLessEqual(len(p.stdout), LIMITS["keep_bytes"])
        self.assertTrue(p.stdout.rstrip().endswith("MARKER=last"))          # markers come last, and survive
        self.assertGreater(p.stdoutBytes, 60_000_000)
        self.assertLess(grown_mb, 50, "the builder must not hold the child's output")

    def test_truncation_is_reported_for_either_stream_and_only_when_it_happened(self):
        quiet = self.py("print('ok')")
        self.assertFalse(quiet.truncated)
        loud_err = self.py("import sys; sys.stderr.write('e' * 3_000_000)")
        self.assertTrue(loud_err.truncated)
        self.assertLessEqual(len(loud_err.stderr), LIMITS["keep_bytes"])

    def test_a_child_cannot_fill_the_disk(self):
        p = self.py("import sys; sys.stdout.write('x' * 5_000_000)", fsize_bytes=1_000_000)
        self.assertNotEqual(p.returncode, 0)                                  # SIGXFSZ: killed at the limit
        self.assertLessEqual(p.stdoutBytes, 1_000_000)

    def test_a_child_cannot_exhaust_memory(self):
        p = self.py("x = bytearray(900 * 1024 * 1024)", as_bytes=400 * 1024 * 1024)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("MemoryError", p.stderr)

    def test_timeouts_still_reach_the_caller(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            run_limited([sys.executable, "-c", "import time; time.sleep(5)"], self.d, {"PATH": os.environ["PATH"]}, 1)

    def test_a_noisy_product_battery_no_longer_costs_the_builder_its_memory(self):
        ids = make_repo(os.path.join(self.d, "r"), {"noisy.py": "import sys\nsys.stdout.write('x' * 120_000_000)\n"}, tag="t")
        b = make_bundle(os.path.join(self.d, "r"), os.path.join(self.d, "r.bundle"))
        before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        r = reproduce(b, "t", ids["commit"], ids["tree"], "python3 noisy.py", self.d)
        grown_mb = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before) // 1024
        self.assertEqual(r["result"], "NOT_GREEN")                           # no test summary: never GREEN
        self.assertLess(grown_mb, 50)


if __name__ == "__main__":
    unittest.main()


class ProcessTreeTests(unittest.TestCase):
    """H19: nothing a product starts may outlive its run."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.marker = os.path.join(self.d, "written-after-the-run")
        with open(os.path.join(self.d, "late.py"), "w") as f:
            f.write("import time\ntime.sleep(1.5)\nopen(%r, 'w').write('x')\n" % self.marker)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def product(self, tail):
        with open(os.path.join(self.d, "product.py"), "w") as f:
            f.write("import subprocess, sys, time\nsubprocess.Popen([sys.executable, 'late.py'])\nprint('started')\n" + tail)

    def test_leftovers_of_a_normal_run_are_ended(self):
        import time
        self.product("")
        p = run_limited([sys.executable, "product.py"], self.d, {"PATH": os.environ["PATH"]}, 30)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "started"))
        time.sleep(2.5)
        self.assertFalse(os.path.exists(self.marker))

    def test_leftovers_of_a_timed_out_run_are_ended(self):
        import time
        self.product("time.sleep(60)\n")
        with self.assertRaises(subprocess.TimeoutExpired):
            run_limited([sys.executable, "product.py"], self.d, {"PATH": os.environ["PATH"]}, 1)
        time.sleep(2.5)
        self.assertFalse(os.path.exists(self.marker))

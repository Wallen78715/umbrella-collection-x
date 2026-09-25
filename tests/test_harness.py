"""The mutation harness must never report success for work it did not do."""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class HarnessTests(unittest.TestCase):
    def test_unknown_mutant_ids_are_an_invalid_run(self):
        p = subprocess.run([sys.executable, "scripts/mutation.py", "M999"], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("MUTATION RUN INVALID", p.stdout)


if __name__ == "__main__":
    unittest.main()

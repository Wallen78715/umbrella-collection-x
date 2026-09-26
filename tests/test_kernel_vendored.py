"""THE VENDORED TRACK-2 KERNEL (§010): byte-exact to the verified candidate, and its own 76-test suite green inside the
canonical line. The kernel is a component under the Edge Gates, never a second authority; this battery proves only
that the component is exactly what was verified and still passes its own proofs here."""
import hashlib
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = os.path.join(ROOT, "vendor", "umbrella_track2")


def pinned():
    with open(os.path.join(V, "VENDORED.json")) as f:
        return json.load(f)


class VendoredKernel(unittest.TestCase):
    def test_vk01_every_vendored_file_is_exactly_what_was_verified(self):
        pin, seen = pinned(), {}
        for d, _, fs in os.walk(V):
            for f in fs:
                if "__pycache__" in d or f.endswith(".pyc") or f == "VENDORED.json":
                    continue
                p = os.path.join(d, f)
                with open(p, "rb") as fh:
                    seen[os.path.relpath(p, V)] = hashlib.sha256(fh.read()).hexdigest()
        self.assertEqual(sorted(seen), sorted(pin["files"]))                 # nothing added, nothing missing
        drift = [k for k in seen if seen[k] != pin["files"][k]]
        self.assertEqual(drift, [])                                           # nothing edited in place
        self.assertEqual((pin["source"]["commit"], pin["source"]["tree"]),
                         ("2d32ad971f1a01f7c24c2ca24ff9a74df44f45e0", "d651aa542360e557141a16e06ff26d19069370c8"))
        self.assertNotIn("umbrella/core/triad.py", pin["files"])              # the Empire's own adapters are canonical

    def test_vk02_the_kernel_passes_its_own_suite_here(self):
        env = dict(os.environ, PYTHONPATH=V, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "tests"], cwd=V, env=env,
                           capture_output=True, text=True, timeout=900)
        out = r.stdout + r.stderr
        ran = re.search(r"^Ran (\d+) tests?", out, re.M)
        self.assertEqual(r.returncode, 0, out[-1500:])
        self.assertIsNotNone(ran, out[-500:])
        self.assertEqual(int(ran.group(1)), pinned()["suite"]["tests"])       # a silent drop in coverage is a failure
        self.assertRegex(out, r"(?m)^OK")


if __name__ == "__main__":
    unittest.main()

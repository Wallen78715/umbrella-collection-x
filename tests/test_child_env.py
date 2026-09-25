"""H15: product code run by Track 1 never sees the builder's environment (FR-T1-036)."""
import os
import shutil
import tempfile
import unittest

from empire.child_env import child_env, ALLOWED
from empire.reproduce import reproduce
from empire.track2 import run_suite
from tests.helpers import make_repo, make_bundle

LEAK_TEST = ("import os, unittest\nclass T(unittest.TestCase):\n    def test_no_secret(self):\n"
             "        self.assertNotIn('EMPIRE_TEST_SECRET', os.environ)\n"
             "        self.assertTrue(os.environ['HOME'].startswith(os.environ.get('EXPECT_HOME_PREFIX', '/')))\n")


class ChildEnvTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.environ["EMPIRE_TEST_SECRET"] = "hunter2"

    def tearDown(self):
        os.environ.pop("EMPIRE_TEST_SECRET", None)
        shutil.rmtree(self.d, ignore_errors=True)

    def test_only_allowed_keys_a_fresh_home_and_explicit_extras(self):
        env = child_env("/tmp/h", {"UMBRELLA_MIND_ROOT": "/x"})
        self.assertNotIn("EMPIRE_TEST_SECRET", env)
        self.assertEqual(env["HOME"], "/tmp/h")
        self.assertEqual(env["UMBRELLA_MIND_ROOT"], "/x")
        self.assertTrue(set(env) <= set(ALLOWED) | {"HOME", "PYTHONDONTWRITEBYTECODE", "PYTHONNOUSERSITE",
                                                     "GIT_CONFIG_NOSYSTEM", "UMBRELLA_MIND_ROOT"})

    def repo(self, name):
        ids = make_repo(os.path.join(self.d, name), {"tests/__init__.py": "", "tests/test_leak.py": LEAK_TEST}, tag="t")
        return make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle")), ids

    def test_reproductions_do_not_leak(self):
        b, ids = self.repo("r")
        self.assertEqual(reproduce(b, "t", ids["commit"], ids["tree"], "python3 -m unittest discover -s tests", self.d)["result"],
                         "GREEN")

    def test_track2_runs_do_not_leak(self):
        b, ids = self.repo("t2")
        self.assertEqual(run_suite(b, "t", ids, {}, self.d)["result"], "GREEN")

    def test_probes_do_not_leak(self):
        from empire.probe_common import run_pinned
        ids = make_repo(os.path.join(self.d, "p"), {"x.py": "x = 1\n"}, tag="t")
        b = make_bundle(os.path.join(self.d, "p"), os.path.join(self.d, "p.bundle"))
        code = ("import os, json\nprint('EMPIRE_PROBE_JSON=' + json.dumps({'leak': 'EMPIRE_TEST_SECRET' in os.environ, "
                "'home': os.environ.get('HOME', '')}))\n")
        rec, out = run_pinned("MIND", b, {"ref": "t", "commit": ids["commit"], "tree": ids["tree"]}, code, self.d)
        self.assertIsNotNone(out, rec)
        self.assertFalse(out["leak"])
        self.assertNotEqual(out["home"], os.path.expanduser("~"))


if __name__ == "__main__":
    unittest.main()

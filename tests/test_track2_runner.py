"""The Track-2 suite runner itself, against SYNTHETIC Track-2-like repositories (FR-T1-033 sweep: it had no tests)."""
import os
import shutil
import tempfile
import unittest

from empire.track2 import run_suite
from tests.helpers import make_repo, make_bundle

PASS = "import unittest\nclass A(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n"
WBX = ("import unittest\nclass B(unittest.TestCase):\n    def test_needs_whiteboxx(self):\n"
       "        raise FileNotFoundError('/home/claude/frozen-systems/whiteboxx')\n")
REAL = "import unittest\nclass C(unittest.TestCase):\n    def test_broken(self):\n        self.assertEqual(1, 2)\n"
SETUP = ("import unittest\nclass D(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n"
         "        raise FileNotFoundError('/home/claude/frozen-systems/whiteboxx')\n"
         "    def test_a(self):\n        pass\n    def test_b(self):\n        pass\n")
SUBS = ("import unittest\nclass S(unittest.TestCase):\n    def test_many(self):\n"
        "        for i in range(4):\n            with self.subTest(i=i):\n"
        "                if i >= 2:\n                    raise FileNotFoundError('/home/claude/frozen-systems/whiteboxx')\n")
MOVE = "import unittest\nclass E(unittest.TestCase):\n    def test_writes(self):\n        open('leak.txt', 'w').close()\n"


class Track2RunnerTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        dep = os.path.join(self.d, "dep")
        self.dep_ids = make_repo(dep, {"dep.txt": "frozen\n"}, tag="dpin")
        self.dep_bundle = make_bundle(dep, os.path.join(self.d, "dep.bundle"))

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def t2(self, name, files):
        ids = make_repo(os.path.join(self.d, name), dict({"tests/__init__.py": ""}, **files), tag="t2")
        return make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle")), ids

    def run2(self, name, files, dep_tree=None, expect_tree=None):
        b, ids = self.t2(name, files)
        deps = {"DEP_ROOT": {"bundle": self.dep_bundle, "commit": self.dep_ids["commit"],
                             "tree": dep_tree or self.dep_ids["tree"]},
                "SUB": {"path": "/nowhere/MIND-MASTER.bundle", "label": "SUBSTITUTE: test"}}
        return run_suite(b, "t2", {"commit": ids["commit"], "tree": expect_tree or ids["tree"]}, deps, self.d)

    def test_all_passing_is_green(self):
        r = self.run2("g", {"tests/test_a.py": PASS})
        self.assertEqual((r["result"], r["ran"], r["passed"], r["final"]), ("GREEN", 1, 1, "OK"))
        self.assertEqual(r["dependencies"]["SUB"]["substitute"], "SUBSTITUTE: test")
        self.assertEqual(r["dependencies"]["DEP_ROOT"]["commit"], self.dep_ids["commit"])

    def test_failures_from_a_missing_dependency_are_partial(self):
        r = self.run2("p", {"tests/test_a.py": PASS, "tests/test_b.py": WBX})
        self.assertEqual(r["result"], "PARTIAL_ALL_FAILURES_ATTRIBUTED_TO_MISSING_DEPENDENCIES")
        self.assertEqual(r["causes"], {"WHITEBOXX_ABSENT_DIRECT": 1})
        self.assertTrue(r["final"].startswith("FAILED"))

    def test_a_real_failure_is_never_excused(self):
        r = self.run2("n", {"tests/test_a.py": PASS, "tests/test_b.py": WBX, "tests/test_c.py": REAL})
        self.assertEqual(r["result"], "NOT_GREEN_UNATTRIBUTED_FAILURES")

    def test_setup_failures_count_as_records_and_unstarted_tests(self):
        r = self.run2("s", {"tests/test_a.py": PASS, "tests/test_d.py": SETUP})
        a = r["accounting"]
        self.assertEqual((a["discovered"], a["testsRun"], a["neverStarted"], a["recordsByLevel"]), (3, 1, 2, {"SETUP": 1}))
        self.assertIn("2 tests never started", a["explanation"])

    def test_subtests_one_test_several_records(self):
        r = self.run2("sub", {"tests/test_a.py": PASS, "tests/test_s.py": SUBS})
        a = r["accounting"]
        self.assertEqual((a["testsRun"], a["passed"], a["testsNotPassing"]), (2, 1, 1))
        self.assertEqual(a["recordsByLevel"], {"SUBTEST": 2})                       # two failing subtests, one test
        self.assertEqual(list(a["testsWithMoreThanOneRecord"].values()), [2])
        self.assertTrue(a["identityTestsRun"] and a["identityRecords"])
        self.assertEqual(r["result"], "PARTIAL_ALL_FAILURES_ATTRIBUTED_TO_MISSING_DEPENDENCIES")

    def test_nothing_ran_is_its_own_verdict(self):
        self.assertEqual(self.run2("z", {})["result"], "NOTHING_RAN")

    def test_identities_are_checked_before_anything_runs(self):
        self.assertEqual(self.run2("i1", {"tests/test_a.py": PASS}, dep_tree="0" * 40)["result"], "REFUSED_DEPENDENCY_IDENTITY")
        self.assertEqual(self.run2("i2", {"tests/test_a.py": PASS}, expect_tree="0" * 40)["result"], "REFUSED_IDENTITY_MISMATCH")

    def test_a_suite_that_changes_its_own_tree_is_void(self):
        self.assertEqual(self.run2("v", {"tests/test_e.py": MOVE})["result"], "VOID_SOURCE_MOVED")

    def test_a_package_that_exits_on_import_ran_nothing(self):
        self.assertEqual(self.run2("x", {"tests/__init__.py": "raise SystemExit(7)\n"})["result"], "NOTHING_RAN")

    def test_a_runner_that_cannot_start_is_an_error(self):
        ids = make_repo(os.path.join(self.d, "nt"), {"README.md": "no tests here\n"}, tag="t2")
        b = make_bundle(os.path.join(self.d, "nt"), os.path.join(self.d, "nt.bundle"))
        r = run_suite(b, "t2", ids, {}, self.d)
        self.assertEqual(r["result"], "ERROR")
        self.assertIn("Error", r["detail"])                         # the runner's own error, never a placeholder


if __name__ == "__main__":
    unittest.main()

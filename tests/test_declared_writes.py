"""Reviewed after INTEGRITY_EVENT-3: a product may DECLARE the evidence file its own run writes (Lion Beat's gate writes
docs/GATE-EVIDENCE.json); every other path, HEAD and the tree stay guarded. And gates that print a JSON verdict."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from empire.lock import SourceGuard, SourceMoved
from empire.reproduce import parse_json_verdict, reproduce
from tests.helpers import make_repo, make_bundle, sh

GATE = ("import json, os, sys\nos.makedirs('docs', exist_ok=True)\n"
        "open('docs/GATE-EVIDENCE.json', 'w').write('{}')\n"
        "extra = sys.argv[1] if len(sys.argv) > 1 else ''\n"
        "if extra: open(extra, 'w').write('x')\n"
        "print(json.dumps({'verdict': 'GATE_GREEN', 'tests_pass': 5, 'tests_fail': 0, 'batteries': 2}))\n")


class DeclaredWriteTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.r = os.path.join(self.d, "r")
        make_repo(self.r, {"gate.py": GATE, "docs/README.md": "x"}, tag="t")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def write(self, rel):
        with open(os.path.join(self.r, rel), "w") as f:
            f.write("changed")

    def test_only_the_declared_path_may_change(self):
        with SourceGuard(self.r, may_write=("docs/GATE-EVIDENCE.json",)):
            self.write("docs/GATE-EVIDENCE.json")
        with self.assertRaises(SourceMoved):
            with SourceGuard(self.r, may_write=("docs/GATE-EVIDENCE.json",)):
                self.write("docs/README.md")                    # anything else still voids the run
        sh(self.r, "git", "checkout", "-q", "--", "docs/README.md")

    def test_patterns_and_folders_are_declared_by_the_product_not_widened(self):
        with SourceGuard(self.r, may_write=("docs/master-gate-t1*", "scratch/")):
            self.write("docs/master-gate-t1-a.log")
            os.makedirs(os.path.join(self.r, "scratch"), exist_ok=True)
            self.write("scratch/x.json")
        for f in ("docs/master-gate-t1-a.log",):
            os.remove(os.path.join(self.r, f))
        shutil.rmtree(os.path.join(self.r, "scratch"))
        with self.assertRaises(SourceMoved):
            with SourceGuard(self.r, may_write=("docs/master-gate-t1*", "scratch/")):
                self.write("docs/master-gate-run1.json")                # a historical record: NOT declared
        os.remove(os.path.join(self.r, "docs/master-gate-run1.json"))
        with self.assertRaises(SourceMoved):
            with SourceGuard(self.r, may_write=("scratch/",)):
                self.write("scratchpad.txt")                             # a folder prefix is not a name prefix

    def test_a_commit_is_never_covered_by_a_declaration(self):
        with self.assertRaises(SourceMoved):
            with SourceGuard(self.r, require_clean=False, may_write=("docs/GATE-EVIDENCE.json",)):
                self.write("docs/GATE-EVIDENCE.json")                # even when only the declared file is committed
                sh(self.r, "git", "add", "-A")
                sh(self.r, "git", "commit", "-q", "-m", "moved HEAD")

    def test_without_a_declaration_the_same_write_voids(self):
        with self.assertRaises(SourceMoved):
            with SourceGuard(self.r):
                self.write("docs/GATE-EVIDENCE.json")

    def test_json_verdicts(self):
        ok = parse_json_verdict('noise\n{"verdict": "GATE_GREEN", "tests_pass": 655, "tests_fail": 0, "batteries": 124}\n', "GATE_GREEN")
        self.assertEqual((ok["ran"], ok["ok"], ok["verdict"]), (655, True, "GATE_GREEN"))
        bad = parse_json_verdict('{"verdict": "GATE_GREEN", "tests_pass": 654, "tests_fail": 1}', "GATE_GREEN")
        self.assertEqual((bad["ran"], bad["ok"], bad["failed"]), (655, False, True))       # a failure is never green
        red = parse_json_verdict('{"verdict": "GATE_RED", "tests_pass": 655, "tests_fail": 0}', "GATE_GREEN")
        self.assertFalse(red["ok"])
        self.assertEqual(parse_json_verdict("no verdict here", "GATE_GREEN")["ran"], 0)
        pretty = parse_json_verdict('noise\n{\n  "tests_pass": 28,\n  "tests_fail": 0,\n  "verdict": "GATE_GREEN"\n}\n', "GATE_GREEN")
        self.assertEqual((pretty["ran"], pretty["ok"]), (28, True))                       # Lion Land prints it this way
        red = parse_json_verdict('{\n  "tests_pass": 27,\n  "tests_fail": 1,\n  "verdict": "GATE_RED"\n}', "GATE_GREEN")
        self.assertEqual((red["ran"], red["ok"]), (28, False))
        why = parse_json_verdict('{"verdict": "GATE_RED", "tests_pass": 65, "tests_fail": 2, "failed": ["test_x.py"], '
                                 '"census": {"ok": false}}', "GATE_GREEN")
        self.assertEqual(why["gateDetail"], {"failed": ["test_x.py"], "census": {"ok": False}})

    def test_gate_summary_verdicts(self):
        from empire.reproduce import parse_gate_summary
        ok = parse_gate_summary("GATE GREEN  sha=f6cf  a -> b\nPASS  test_a  3/3  1s\nPASS  test_b  2/2  1s\n", "GATE GREEN")
        self.assertEqual((ok["ran"], ok["ok"], ok["verdict"]), (2, True, "GREEN"))
        red = parse_gate_summary("GATE RED  sha=f\nPASS  test_a  3/3\nFAIL  test_b  -  crash\n", "GATE GREEN")
        self.assertEqual((red["ran"], red["ok"], red["gateDetail"]["failed"]), (2, False, ["test_b"]))
        prob = parse_gate_summary("GATE GREEN  sha=f\nPASS  test_a  3/3\nPROBLEM  required battery not executed: test_c\n", "GATE GREEN")
        self.assertFalse(prob["ok"])                                  # a PROBLEM line is never green, whatever the verdict line
        self.assertFalse(parse_gate_summary("GATE GREEN\n", "GATE GREEN")["ok"])       # nothing ran

    def test_text_marker_verdicts(self):
        from empire.reproduce import parse_text_marker
        ok = parse_text_marker("step 1\nRECOVERY VERIFY OK - all checks\n", "RECOVERY VERIFY OK")
        self.assertEqual((ok["ran"], ok["ok"]), (1, True))
        self.assertFalse(parse_text_marker("  RECOVERY VERIFY OK (quoted, not a result)\nfailed", "RECOVERY VERIFY OK")["ok"])
        self.assertFalse(parse_text_marker("tree dirty before verification", "RECOVERY VERIFY OK")["ok"])

    def test_a_branch_named_candidate_reproduces_from_a_fresh_clone(self):
        sh(self.r, "git", "checkout", "-q", "-b", "build/feature-s2")               # a branch that is not the clone's default
        with open(os.path.join(self.r, "extra.txt"), "w") as f:
            f.write("on the branch")
        sh(self.r, "git", "add", "-A"); sh(self.r, "git", "commit", "-q", "-m", "branch commit")
        ids = {"commit": sh(self.r, "git", "rev-parse", "HEAD"), "tree": sh(self.r, "git", "rev-parse", "HEAD^{tree}")}
        sh(self.r, "git", "checkout", "-q", "-")
        b = make_bundle(self.r, os.path.join(self.d, "br.bundle"))
        r = reproduce(b, "build/feature-s2", ids["commit"], ids["tree"], "%s gate.py" % sys.executable, self.d,
                      may_write=("docs/GATE-EVIDENCE.json",), parser=("json-verdict", "GATE_GREEN"))
        self.assertEqual((r["result"], r["commit"]), ("GREEN", ids["commit"]))

    def test_reproduction_with_a_declared_write_and_a_json_gate(self):
        ids = {"commit": sh(self.r, "git", "rev-parse", "HEAD"), "tree": sh(self.r, "git", "rev-parse", "HEAD^{tree}")}
        b = make_bundle(self.r, os.path.join(self.d, "r.bundle"))
        green = reproduce(b, "t", ids["commit"], ids["tree"], "%s gate.py" % sys.executable, self.d,
                          may_write=("docs/GATE-EVIDENCE.json",), parser=("json-verdict", "GATE_GREEN"))
        self.assertEqual((green["result"], green["ran"]), ("GREEN", 5))
        void = reproduce(b, "t", ids["commit"], ids["tree"], "%s gate.py sneaky.txt" % sys.executable, self.d,
                         may_write=("docs/GATE-EVIDENCE.json",), parser=("json-verdict", "GATE_GREEN"))
        self.assertEqual(void["result"], "VOID_SOURCE_MOVED")                              # an undeclared write


if __name__ == "__main__":
    unittest.main()

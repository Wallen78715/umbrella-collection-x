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


class CommitGuardTests(unittest.TestCase):
    def test_unnamed_non_derived_changes_are_refused(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("commit", os.path.join(ROOT, "scripts", "commit.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(m.unexpected(["a.py", "state/x.json", "scripts/sweep.py"], ["a.py"], ["state/x.json"]),
                         ["scripts/sweep.py"])
        self.assertEqual(m.unexpected(["a.py", "state/x.json"], ["a.py"], ["state/x.json"]), [])


class SweepToolTests(unittest.TestCase):
    """The systematic sweep must reach every operator, including one nested at the same position as another."""

    def load(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("sweep", os.path.join(ROOT, "scripts", "sweep.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def test_nested_operators_at_one_position_are_distinct_sites(self):
        import ast
        sw = self.load()
        src = "x = a or (b and c)\n"
        ss = [s for s in sw.sites(ast.parse(src)) if s[0] == "BOOL"]
        self.assertEqual(sorted(s[4] for s in ss), ["And", "Or"])
        self.assertEqual(len({sw.site_key("m", s) for s in ss}), 2)
        for s in ss:
            m = sw.Mutator(s)
            out = ast.unparse(m.visit(ast.parse(src)))
            self.assertTrue(m.done)
            self.assertNotEqual(out, ast.unparse(ast.parse(src)), s)


class EmbeddedSweepTests(unittest.TestCase):
    """The embedded-code path (reviewed at candidate 14 after INTEGRITY_EVENT-2) must run, count and refuse correctly."""

    def run_sweep(self, *args):
        import tempfile
        res = os.path.join(tempfile.mkdtemp(), "r.json")
        p = subprocess.run([sys.executable, "scripts/sweep.py"] + list(args) + ["--budget", "100", "--results", res],
                           cwd=ROOT, capture_output=True, text=True, timeout=200)
        return p.returncode, p.stdout

    def test_templates_are_reported_not_crashed(self):
        rc, out = self.run_sweep("empire/capability_probe.py", "--embedded", "CHILD")
        self.assertEqual(rc, 0, out)
        self.assertIn("TEMPLATE_NOT_PARSEABLE", out)

    def test_embedded_code_is_swept_inside_the_string(self):
        rc, out = self.run_sweep("empire/mind_live.py", "--embedded", "PROBE")
        self.assertEqual(rc, 0, out)
        self.assertIn("empire/mind_live.py#PROBE:", out)
        self.assertIn("'KILLED'", out)
        self.assertNotIn("BASELINE NOT GREEN", out)


if __name__ == "__main__":
    unittest.main()

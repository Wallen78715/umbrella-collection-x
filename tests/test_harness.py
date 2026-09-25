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


if __name__ == "__main__":
    unittest.main()

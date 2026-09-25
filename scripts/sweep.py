#!/usr/bin/env python3
"""SYSTEMATIC MUTATION SWEEP (FR-T1-033): flip every comparison, boolean operator and `not` in the security-critical
modules, one at a time, and run the owning tests. A SURVIVOR is a condition no test distinguishes: either an untested
guard (a gap to close) or an equivalent mutant (recorded with the reason it is equivalent).

    python3 scripts/sweep.py MODULE [--budget SECONDS] [--results FILE]

Resumable: results accumulate in the results file, keyed by module, line, column and operator, so repeated runs within
the builder's 300-second command limit continue where they stopped. Mutants that do not compile are never counted.
"""
import argparse
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNERS = {
    "empire/truth.py": ["tests.test_journeys", "tests.test_query"],
    "empire/edgegate.py": ["tests.test_gates", "tests.test_campaigns", "tests.test_captain_live"],
    "empire/guards.py": ["tests.test_query", "tests.test_campaigns"],
    "empire/synthesis.py": ["tests.test_synthesis", "tests.test_journeys"],
    "empire/package_spec.py": ["tests.test_package"],
    "empire/universe.py": ["tests.test_universe", "tests.test_fuzz", "tests.test_assets"],
    "empire/resume.py": ["tests.test_resume"],
    "empire/assets.py": ["tests.test_assets", "tests.test_fuzz"],
    "empire/probe_common.py": ["tests.test_mind_live", "tests.test_captain_live"],
    "empire/lock.py": ["tests.test_lock"],
    "empire/intake.py": ["tests.test_intake", "tests.test_fuzz", "tests.test_upload_kit", "tests.test_intake_script"],
    "empire/customs.py": ["tests.test_customs", "tests.test_report_units"],
    "empire/cost.py": ["tests.test_cost", "tests.test_report_units"],
    "empire/query.py": ["tests.test_query", "tests.test_query_units", "tests.test_campaigns"],
    "empire/campaigns.py": ["tests.test_campaigns"],
    "empire/track2.py": ["tests.test_track2", "tests.test_track2_runner"],
    "empire/candidate.py": ["tests.test_package", "tests.test_candidate_units"],
    "empire/identity.py": ["tests.test_identity", "tests.test_census", "tests.test_gates"],
    "empire/reproduce.py": ["tests.test_lock"],
    "empire/mind_live.py": ["tests.test_mind_live"],
    "empire/captain_live.py": ["tests.test_captain_live"],
    "empire/cockpit.py": ["tests.test_state"],
    "empire/journeys.py": ["tests.test_journeys", "tests.test_synthesis", "tests.test_cost", "tests.test_state"],
    "empire/fabric.py": ["tests.test_census", "tests.test_census_units", "tests.test_fabric_units", "tests.test_journeys",
                         "tests.test_state",
                         "tests.test_campaigns", "tests.test_captain_live"],
    "empire/census.py": ["tests.test_census", "tests.test_census_units", "tests.test_gates", "tests.test_customs",
                         "tests.test_cost"],
}
FLIP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE, ast.LtE: ast.Gt,
        ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}


def sites(tree):
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                if type(op) in FLIP:
                    out.append(("CMP", node.lineno, node.col_offset, i, type(op).__name__))
        elif isinstance(node, ast.BoolOp):
            out.append(("BOOL", node.lineno, node.col_offset, 0, type(node.op).__name__))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            out.append(("NOT", node.lineno, node.col_offset, 0, "Not"))
    return sorted(set(out), key=lambda s: (s[1], s[2], s[0], s[3]))


class Mutator(ast.NodeTransformer):
    def __init__(self, site):
        self.site, self.done = site, False

    def _hit(self, node):
        return (node.lineno, node.col_offset) == (self.site[1], self.site[2])

    def visit_Compare(self, node):
        self.generic_visit(node)
        if self.site[0] == "CMP" and self._hit(node) and not self.done:
            node.ops[self.site[3]] = FLIP[type(node.ops[self.site[3]])]()
            self.done = True
        return node

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        if self.site[0] == "BOOL" and self._hit(node) and not self.done:
            node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            self.done = True
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if self.site[0] == "NOT" and self._hit(node) and not self.done:
            self.done = True
            return node.operand
        return node


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("module")
    ap.add_argument("--budget", type=float, default=270)
    ap.add_argument("--results", default="/tmp/sweep-results.json")
    a = ap.parse_args()
    start = time.time()
    results = json.load(open(a.results)) if os.path.exists(a.results) else {}
    with open(os.path.join(ROOT, a.module), encoding="utf-8") as f:
        src = f.read()
    import hashlib
    src_sha = hashlib.sha256(src.encode()).hexdigest()
    stale = [k for k, v in results.items() if k.startswith(a.module + ":") and v.get("srcSha") != src_sha]
    for k in stale:                   # results are only valid for the exact source they were computed against
        del results[k]
    tree = ast.parse(src)
    todo = [s for s in sites(tree) if "%s:%d:%d:%s:%d" % (a.module, s[1], s[2], s[0], s[3]) not in results]
    work = tempfile.mkdtemp(prefix="sweep-")
    try:
        for name in ("empire", "tests", "scripts", "data", "state", "docs", "cockpit", "founder-kit"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(work, name), ignore=shutil.ignore_patterns("__pycache__"))
        target = os.path.join(work, a.module)
        for s in todo:
            if time.time() - start > a.budget:
                break
            key = "%s:%d:%d:%s:%d" % (a.module, s[1], s[2], s[0], s[3])
            m = Mutator(s)
            mutated = m.visit(ast.parse(src))
            if not m.done:
                results[key] = {"outcome": "NOT_APPLIED", "op": s[4], "srcSha": src_sha}
                continue
            code = ast.unparse(mutated)
            try:
                compile(code, a.module, "exec")
            except SyntaxError:
                results[key] = {"outcome": "INVALID_SYNTAX", "op": s[4], "srcSha": src_sha}
                continue
            with open(target, "w", encoding="utf-8") as f:
                f.write(code)
            p = subprocess.run([sys.executable, "-m", "unittest"] + OWNERS[a.module], cwd=work, capture_output=True,
                               text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=240)
            results[key] = {"outcome": "SURVIVED" if p.returncode == 0 else "KILLED", "op": s[4], "srcSha": src_sha,
                            "line": src.splitlines()[s[1] - 1].strip()[:140]}
        with open(target, "w", encoding="utf-8") as f:
            f.write(src)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        with open(a.results, "w") as f:
            json.dump(results, f, indent=1, sort_keys=True)
    mine = {k: v for k, v in results.items() if k.startswith(a.module + ":")}
    left = len(sites(tree)) - len(mine)
    counts = {}
    for v in mine.values():
        counts[v["outcome"]] = counts.get(v["outcome"], 0) + 1
    print("%s: %d sites, %s, %d left" % (a.module, len(sites(tree)), counts, left))
    for k, v in sorted(mine.items()):
        if v["outcome"] == "SURVIVED":
            print("  SURVIVED %s %s | %s" % (k.split(":", 1)[1], v["op"], v.get("line", "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

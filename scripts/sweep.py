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
    "empire/probe_common.py": ["tests.test_mind_live", "tests.test_captain_live", "tests.test_child_env", "tests.test_child_run"],
    "empire/lock.py": ["tests.test_lock"],
    "empire/child_env.py": ["tests.test_child_env"],
    "empire/child_run.py": ["tests.test_child_run"],
    "empire/atomic.py": ["tests.test_atomic"],
    "empire/intake.py": ["tests.test_intake", "tests.test_fuzz", "tests.test_upload_kit", "tests.test_intake_script"],
    "empire/customs.py": ["tests.test_customs", "tests.test_report_units", "tests.test_capability_probe"],
    "empire/cost.py": ["tests.test_cost", "tests.test_report_units"],
    "empire/query.py": ["tests.test_query", "tests.test_query_units", "tests.test_campaigns"],
    "empire/campaigns.py": ["tests.test_campaigns"],
    "empire/track2.py": ["tests.test_track2", "tests.test_track2_runner", "tests.test_child_env", "tests.test_child_run"],
    "empire/candidate.py": ["tests.test_package", "tests.test_candidate_units"],
    "empire/identity.py": ["tests.test_identity", "tests.test_census", "tests.test_gates"],
    "empire/reproduce.py": ["tests.test_lock", "tests.test_child_env", "tests.test_child_run"],
    "empire/mind_live.py": ["tests.test_mind_live"],
    "empire/captain_live.py": ["tests.test_captain_live"],
    "empire/capability_probe.py": ["tests.test_capability_probe"],
    "empire/cockpit.py": ["tests.test_state", "tests.test_cockpit_units"],
    "empire/journeys.py": ["tests.test_journeys", "tests.test_synthesis", "tests.test_cost", "tests.test_state"],
    "empire/fabric.py": ["tests.test_census", "tests.test_census_units", "tests.test_fabric_units", "tests.test_journeys",
                         "tests.test_state",
                         "tests.test_campaigns", "tests.test_captain_live"],
    "empire/census.py": ["tests.test_census", "tests.test_census_units", "tests.test_gates", "tests.test_customs",
                         "tests.test_cost", "tests.test_capability_probe"],
}
FLIP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE, ast.LtE: ast.Gt,
        ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}


class _Sites(ast.NodeVisitor):
    """Post-order, like the Mutator: nested operators that start at the same position get distinct ordinals
    (sweep defect found on cockpit.py: an `and` inside an `or` at one position was never mutated)."""
    def __init__(self):
        self.out, self.seen = [], {}

    def _add(self, kind, node, i, op):
        base = (kind, node.lineno, node.col_offset, i, op)
        n = self.seen.get(base, 0)
        self.seen[base] = n + 1
        self.out.append(base + (n,))

    def generic_visit(self, node):
        super().generic_visit(node)
        if isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                if type(op) in FLIP:
                    self._add("CMP", node, i, type(op).__name__)
        elif isinstance(node, ast.BoolOp):
            self._add("BOOL", node, 0, type(node.op).__name__)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            self._add("NOT", node, 0, "Not")


def sites(tree):
    v = _Sites()
    v.visit(tree)
    return sorted(v.out, key=lambda s: (s[1], s[2], s[0], s[3], s[4], s[5]))


def site_key(module, s):
    return "%s:%d:%d:%s:%d:%s:%d" % (module, s[1], s[2], s[0], s[3], s[4], s[5])


class Mutator(ast.NodeTransformer):
    def __init__(self, site):
        self.site, self.done, self.count = site, False, 0

    def _hit(self, node, op):
        if (node.lineno, node.col_offset, op) != (self.site[1], self.site[2], self.site[4]):
            return False
        n, self.count = self.count, self.count + 1
        return n == self.site[5]

    def visit_Compare(self, node):
        self.generic_visit(node)
        if (self.site[0] == "CMP" and not self.done and len(node.ops) > self.site[3]
                and self._hit(node, type(node.ops[self.site[3]]).__name__)):
            node.ops[self.site[3]] = FLIP[type(node.ops[self.site[3]])]()
            self.done = True
        return node

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        if self.site[0] == "BOOL" and not self.done and self._hit(node, type(node.op).__name__):
            node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            self.done = True
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if self.site[0] == "NOT" and not self.done and isinstance(node.op, ast.Not) and self._hit(node, "Not"):
            self.done = True
            return node.operand
        return node


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("module")
    ap.add_argument("--budget", type=float, default=270)
    ap.add_argument("--results", default="/tmp/sweep-results.json")
    ap.add_argument("--embedded", default=None, help="mutate the Python code held in this module-level string constant")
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
    label = a.module + ("#" + a.embedded if a.embedded else "")
    if a.embedded:
        # code that runs in a child process lives in a string: parse THAT string, mutate inside it, and put it back
        holder = next(n for n in tree.body if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == a.embedded
                                                                                  for t in n.targets))
        inner_src = holder.value.value
        tree = ast.parse(inner_src)            # every embedded script is plain Python (no %-templates remain)

    def render(inner_tree):
        if not a.embedded:
            return ast.unparse(inner_tree)
        outer = ast.parse(src)
        h = next(n for n in outer.body if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == a.embedded
                                                                               for t in n.targets))
        h.value = ast.Constant(ast.unparse(inner_tree) + "\n")
        return ast.unparse(outer)
    stale = [k for k, v in results.items() if k.startswith(label + ":") and v.get("srcSha") != src_sha]
    for k in stale:
        del results[k]
    todo = [s for s in sites(tree) if site_key(label, s) not in results]
    work = tempfile.mkdtemp(prefix="sweep-")
    try:
        for name in ("empire", "tests", "scripts", "data", "state", "docs", "cockpit", "founder-kit"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(work, name), ignore=shutil.ignore_patterns("__pycache__"))
        target = os.path.join(work, a.module)
        if a.embedded and todo:
            with open(target, "w", encoding="utf-8") as f:
                f.write(render(ast.parse(inner_src)))
            b = subprocess.run([sys.executable, "-m", "unittest"] + OWNERS[a.module], cwd=work, capture_output=True,
                               text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=240)
            if b.returncode != 0:
                print("BASELINE NOT GREEN after rewriting %s unmutated: nothing is counted" % label)
                return 2
        for s in todo:
            if time.time() - start > a.budget:
                break
            key = site_key(label, s)
            m = Mutator(s)
            mutated = m.visit(ast.parse(inner_src if a.embedded else src))
            if not m.done:
                results[key] = {"outcome": "NOT_APPLIED", "op": s[4], "srcSha": src_sha}
                continue
            code = render(mutated)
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
                            "line": (inner_src if a.embedded else src).splitlines()[s[1] - 1].strip()[:140]}
        with open(target, "w", encoding="utf-8") as f:
            f.write(src)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        with open(a.results, "w") as f:
            json.dump(results, f, indent=1, sort_keys=True)
    mine = {k: v for k, v in results.items() if k.startswith(label + ":")}
    left = len(sites(tree)) - len(mine)
    counts = {}
    for v in mine.values():
        counts[v["outcome"]] = counts.get(v["outcome"], 0) + 1
    print("%s: %d sites, %s, %d left" % (label, len(sites(tree)), counts, left))
    for k, v in sorted(mine.items()):
        if v["outcome"] == "SURVIVED":
            print("  SURVIVED %s %s | %s" % (k.split(":", 1)[1], v["op"], v.get("line", "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

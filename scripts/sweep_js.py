#!/usr/bin/env python3
"""MUTATION SWEEP FOR THE COCKPIT'S JAVASCRIPT SEARCH (FR-T1-035).

Python's AST cannot parse JavaScript, so this sweep applies operator-level mutations textually, at EVERY occurrence of
each operator in empire/cockpit.py's SEARCH_JS, and runs tests/test_search_js.py (node) against each mutant in a
disposable copy. It refuses to count anything unless node exists and the unmutated copy is green.

    python3 scripts/sweep_js.py [--results FILE]
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

OPS = (  # (find, replace, what it breaks)
    ("!==", "===", "comparison flipped"), ("===", "!==", "comparison flipped"),
    ("&&", "||", "boolean flipped"), ("||", "&&", "boolean flipped"),
    (" > ", " <= ", "bound flipped"), (" < ", " >= ", "bound flipped"),
    ("!terms.length", "terms.length", "empty-query guard inverted"),
    (".every(", ".some(", "all terms -> any term"),
    (".toLowerCase()", "", "case-insensitivity dropped"),
    (".filter(Boolean)", "", "whitespace terms kept"),
    ("r.t + ' ' + ", "", "type not searched"), ("' ' + r.id", "", "id not searched"),
    ("' ' + r.title", "", "title not searched"), ("' ' + r.state", "", "state not searched"),
    ("' ' + r.text", "", "text not searched"),
    ("esc(r.t)", "r.t", "type shown unescaped"), ("esc(r.id)", "r.id", "id shown unescaped"),
    ("esc(r.title)", "r.title", "title shown unescaped"), ("esc(r.state)", "r.state", "state shown unescaped"),
    ("'<':'&lt;'", "'<':'<'", "< not escaped"), ("'>':'&gt;'", "'>':'>'", "> not escaped"),
    ("'&':'&amp;'", "'&':'&'", "& not escaped"), ("'\"':'&quot;'", "'\"':'\"'", "quote not escaped"),
    ("\"'\":'&#39;'", "\"'\":\"'\"", "apostrophe not escaped"),
    ("slice(0, 50)", "slice(0, 51)", "cap off by one"), ("> 50 ?", "> 51 ?", "cap notice off by one"),
    ("hits.length === 1", "hits.length === 2", "singular off by one"),
)


def run_tests(root):
    p = subprocess.run([sys.executable, "-m", "unittest", "tests.test_search_js"], cwd=root, capture_output=True,
                       text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=120)
    return p.returncode == 0 and "\nOK" in p.stderr and "skipped" not in p.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="/tmp/sweep-results.json")
    a = ap.parse_args()
    if not shutil.which("node"):
        print("SWEEP REFUSED: node is not installed; the JavaScript cannot be exercised here")
        return 2
    from empire.cockpit import SEARCH_JS
    with open(os.path.join(ROOT, "empire", "cockpit.py"), encoding="utf-8") as f:
        module_src = f.read()
    assert module_src.count(SEARCH_JS) == 1, "SEARCH_JS must appear exactly once in cockpit.py"
    js_sha = hashlib.sha256(SEARCH_JS.encode()).hexdigest()
    results = json.load(open(a.results)) if os.path.exists(a.results) else {}
    label = "empire/cockpit.py#SEARCH_JS"
    for k in [k for k, v in results.items() if k.startswith(label + ":") and v.get("srcSha") != js_sha]:
        del results[k]
    work = tempfile.mkdtemp(prefix="sweepjs-")
    try:
        for name in ("empire", "tests", "scripts", "data", "state", "docs", "cockpit", "founder-kit"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(work, name), ignore=shutil.ignore_patterns("__pycache__"))
        target = os.path.join(work, "empire", "cockpit.py")
        if not run_tests(work):
            print("BASELINE NOT GREEN: nothing is counted")
            return 2
        for oi, (find, repl, what) in enumerate(OPS):
            start = 0
            occ = 0
            while True:
                i = SEARCH_JS.find(find, start)
                if i < 0:
                    break
                key = "%s:%d:%d" % (label, oi, occ)
                if key not in results:
                    mutated = SEARCH_JS[:i] + repl + SEARCH_JS[i + len(find):]
                    with open(target, "w", encoding="utf-8") as f:
                        f.write(module_src.replace(SEARCH_JS, mutated))
                    results[key] = {"outcome": "SURVIVED" if run_tests(work) else "KILLED", "op": find, "what": what,
                                    "srcSha": js_sha}
                start, occ = i + len(find), occ + 1
            if occ == 0:
                results["%s:%d:absent" % (label, oi)] = {"outcome": "NOT_APPLIED", "op": find, "what": what, "srcSha": js_sha}
        with open(target, "w", encoding="utf-8") as f:
            f.write(module_src)
    finally:
        shutil.rmtree(work, ignore_errors=True)
        with open(a.results, "w") as f:
            json.dump(results, f, indent=1, sort_keys=True)
    mine = {k: v for k, v in results.items() if k.startswith(label + ":")}
    counts = {}
    for v in mine.values():
        counts[v["outcome"]] = counts.get(v["outcome"], 0) + 1
    print("%s: %d mutants, %s" % (label, len(mine), counts))
    for k, v in sorted(mine.items()):
        if v["outcome"] != "KILLED":
            print("  %s %s  %r -> %s" % (v["outcome"], k.split(":", 1)[1], v["op"], v["what"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

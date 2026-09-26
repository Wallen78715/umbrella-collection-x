#!/usr/bin/env python3
"""REACHABILITY AUDIT (FINAL MASSIVE INTEGRATION §019, §021). A planted fault earns credit only if its carrier actually
EXECUTES under its owning check. For each mutant, the owning test module runs in a clean copy with a line tracer loaded
into EVERY Python process (a sitecustomize on PYTHONPATH, so scripts the tests start as subprocesses are traced too); the
mutant is REACHED only if a line inside its anchor's own span executed. Nothing is mutated here.

    python3 scripts/reachability.py [ID ...]      # exit 0 only if every selected mutant is REACHED
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import mutation as MU  # noqa: E402

TRACER = r'''
import atexit, os, sys, threading
_T, _O = os.environ.get("REACH_FILE"), os.environ.get("REACH_OUT")
if _T and _O:
    _T = os.path.realpath(_T)
    _hit, _seen = set(), {}
    def _mine(code):
        f = code.co_filename
        r = _seen.get(f)
        if r is None:
            r = _seen[f] = os.path.realpath(os.path.abspath(f)) == _T
        return r
    def _local(frame, event, arg):
        _hit.add(frame.f_lineno)
        return _local
    def _global(frame, event, arg):
        if _mine(frame.f_code):
            _hit.add(frame.f_lineno)
            return _local
        return None
    sys.settrace(_global)
    threading.settrace(_global)
    def _dump():
        with open("%s.%d" % (_O, os.getpid()), "w") as fh:
            fh.write(" ".join(str(n) for n in sorted(_hit)))
    atexit.register(_dump)
'''


def span(text, anchor):
    i = text.index(anchor)
    first = text[:i].count("\n") + 1
    return set(range(first, first + anchor.count("\n") + 1))


def audit(ids=None):
    base = tempfile.mkdtemp(prefix="t1-reach-")
    results = {}
    try:
        clean = os.path.join(base, "clean")
        MU.copy_tree(clean)
        tdir = os.path.join(base, "tracer")
        os.makedirs(tdir)
        with open(os.path.join(tdir, "sitecustomize.py"), "w") as f:
            f.write(TRACER)
        for mid, rel, anchor, repl, mod, what in MU.MUTANTS:
            if ids and mid not in ids:
                continue
            path = os.path.join(clean, rel)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            if text.count(anchor) != 1:
                results[mid] = {"verdict": "NOT_APPLICABLE", "why": "anchor found %d times" % text.count(anchor)}
                continue
            lines = span(text, anchor)
            out = os.path.join(base, "hits-" + mid)
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", REACH_FILE=path, REACH_OUT=out,
                       PYTHONPATH=os.pathsep.join([tdir] + [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]))
            p = subprocess.run([sys.executable, "-m", "unittest", mod], cwd=clean, env=env, capture_output=True, text=True, timeout=900)
            hit = set()
            for n in os.listdir(base):
                if n.startswith("hits-%s." % mid):
                    with open(os.path.join(base, n)) as f:
                        hit |= {int(x) for x in f.read().split()}
            owner_green = p.returncode == 0 and "\nOK" in p.stderr
            results[mid] = {"verdict": "REACHED" if (lines & hit) and owner_green else ("OWNER_NOT_GREEN" if not owner_green else "UNREACHED"),
                            "owner": mod, "file": rel, "anchorLines": sorted(lines), "executedInSpan": sorted(lines & hit)}
            print("%s %-10s %-26s %s" % (mid, results[mid]["verdict"], mod, what))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    return results


if __name__ == "__main__":
    args = sys.argv[1:]
    out = None
    if "--json" in args:
        i = args.index("--json")
        out, args = args[i + 1], args[:i] + args[i + 2:]
    unknown = [i for i in args if i not in {m[0] for m in MU.MUTANTS}]
    if unknown:
        print("REACHABILITY RUN INVALID: unknown mutants %s" % unknown)
        sys.exit(2)
    r = audit(args)
    n = sum(1 for v in r.values() if v["verdict"] == "REACHED")
    print("REACHABILITY: %d/%d REACHED" % (n, len(r)))
    if out:
        with open(out, "w") as fh:
            json.dump(r, fh, indent=1, sort_keys=True)
    sys.exit(0 if n == len(r) else 1)

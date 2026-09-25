#!/usr/bin/env python3
"""TRACK-1 BATTERY. Green requires: every test ran and passed ('Ran N>0' + 'OK'), the derived state matches the evidence,
and the source did not move while it ran (HEAD, tree and worktree identical before and after).

    python3 scripts/battery.py            # development run
    python3 scripts/battery.py --strict   # evidence run: also refuses a dirty worktree at the start
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire.lock import SourceGuard, SourceMoved  # noqa: E402
from empire.reproduce import parse_unittest  # noqa: E402


def main():
    strict = "--strict" in sys.argv
    from empire.lock import foreign_lock
    held = foreign_lock(ROOT)
    if held:
        print("BATTERY VOID: a writer holds the Track-1 lock (%s); evidence now could be against moving source" % held)
        return 4
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    try:
        with SourceGuard(ROOT, require_clean=strict) as g:
            # unclosed files fail the run (scripts/run_tests.py hooks unraisable ResourceWarnings; FAIL-003)
            t = subprocess.run([sys.executable, "scripts/run_tests.py"], cwd=ROOT,
                               capture_output=True, text=True, env=env)
            d = subprocess.run([sys.executable, "scripts/build_state.py", "--check"], cwd=ROOT, capture_output=True,
                               text=True, env=env)
    except SourceMoved as e:
        print("BATTERY VOID: %s" % e)
        return 4
    parsed = parse_unittest(t.stderr)
    tail = [ln for ln in t.stderr.splitlines() if ln.startswith(("Ran ", "OK", "FAILED"))]
    print("\n".join(tail))
    print(d.stdout.strip())
    print("source: HEAD %s tree %s unchanged%s" % (g.before["head"][:12], g.before["tree"][:12],
                                                    ", clean" if not g.before["status"] else ", DIRTY (development run)"))
    green = t.returncode == 0 and parsed["ran"] > 0 and parsed["ok"] and d.returncode == 0
    if not green:
        sys.stderr.write(t.stderr[-4000:])
    print("TRACK-1 BATTERY: %s" % ("GREEN" if green else "NOT GREEN"))
    return 0 if green else 1


if __name__ == "__main__":
    sys.exit(main())

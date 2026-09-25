"""Track 1's DRIVER for HealthKidz's own FULL PROOF (START-HERE.md step 4 / docs/RELEASE-VERIFY.md): the master gate's
ten phases for THREE separate runs ("three consecutive green runs on the same HEAD constitute a candidate"). It composes
only HealthKidz's own tool, `HK_ROOT=$PWD python3 healthkidz/master/master_gate.py <run> <phase>`, and reads each run's
own recorded verdict (master-gate-<run>.json). Run with the HealthKidz tree as the working directory. Prints ONE JSON
line; exits 0 only when all three runs passed every phase on one unmoved HEAD. Counts are PHASES across runs.
"""
import json
import os
import subprocess
import sys

PHASES = ("inherited-a", "inherited-b", "inherited-c", "pack4", "gates", "pack5", "master", "ui", "secrets", "skeptic")
RUNS = ("track1-r1", "track1-r2", "track1-r3")


def main():
    root = os.getcwd()
    env = dict(os.environ, HK_ROOT=root, PYTHONDONTWRITEBYTECODE="1")
    runs, passed, failed = [], 0, 0
    for run in RUNS:
        codes = {}
        for ph in PHASES:
            try:
                r = subprocess.run([sys.executable, "healthkidz/master/master_gate.py", run, ph], cwd=root, env=env,
                                   capture_output=True, text=True, timeout=1800)
                codes[ph] = r.returncode
            except subprocess.TimeoutExpired:
                codes[ph] = "TIMEOUT"
        state_path = os.path.join(root, "healthkidz", "master", "evidence", "master-gate-%s.json" % run)
        state = json.load(open(state_path)) if os.path.exists(state_path) else {}
        ok_phases = [p for p in PHASES if (state.get("phases") or {}).get(p, {}).get("ok") and codes.get(p) == 0]
        passed += len(ok_phases)
        failed += len(PHASES) - len(ok_phases)
        runs.append({"run": run, "phasesOk": len(ok_phases), "failedPhases": [p for p in PHASES if p not in ok_phases],
                     "overall": state.get("overall"), "headStable": state.get("HEAD") == state.get("HEAD_now")})
    green = failed == 0 and all(r["headStable"] for r in runs)
    print(json.dumps({"verdict": "GATE_GREEN" if green else "GATE_RED", "tests_pass": passed, "tests_fail": failed,
                      "batteries": len(PHASES), "unit": "master-gate phases across three runs", "runs": runs,
                      "failed": sorted({p for r in runs for p in r["failedPhases"]})}, sort_keys=True))
    return 0 if green else 1


if __name__ == "__main__":
    sys.exit(main())

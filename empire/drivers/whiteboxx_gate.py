"""Track 1's DRIVER for WHITEBOXX's own documented verification (pre-external-01 handoff, 00_INDEX.json, "HOW TO
RECONSTRUCT"). WHITEBOXX has no single gate script at 469293d8, so this composes ONLY WHITEBOXX's own functions, in the
order its handoff gives, and adds no judgement of its own:

    ops.manifest.applicable_set   which batteries are CURRENTLY APPLICABLE (WHITEBOXX classifies, not Track 1)
    each applicable battery       run as a script with WBC_ROOT set, exactly as product/census.py runs batteries
    ops.manifest.gate_report      WHITEBOXX's FULL law: every applicable battery ran, every exclusion justified
    product.census.verify         every PROVEN row's battery re-run

Run with the WHITEBOXX tree as the working directory. Prints ONE JSON line; exits 0 only when every applicable battery
passed, WHITEBOXX's own gate report may be called FULL, and its census verifies. Counts are BATTERIES (scripts), not tests.
"""
import json
import os
import subprocess
import sys


def main():
    root = os.getcwd()
    sys.path.insert(0, root)
    os.environ.update(WBC_ROOT=root, PYTHONDONTWRITEBYTECODE="1")
    from ops.manifest import applicable_set, gate_report
    tests = os.path.join(root, "tests")
    passed, failed = [], []
    for name in sorted(applicable_set(tests, root)):
        r = subprocess.run([sys.executable, os.path.join(tests, name)], cwd=root, env=dict(os.environ),
                           capture_output=True, text=True, timeout=900)
        (passed if r.returncode == 0 else failed).append(name)
    report = gate_report([os.path.join(tests, n) for n in passed + failed], tests, root)
    from product.census import verify
    census = verify(root)
    green = not failed and bool(report.get("may_be_called_full")) and bool(census.get("ok"))
    print(json.dumps({"verdict": "GATE_GREEN" if green else "GATE_RED", "tests_pass": len(passed), "tests_fail": len(failed),
                      "batteries": report.get("applicable"), "unit": "batteries (scripts), not individual tests",
                      "coverage": report.get("coverage_of_applicable"), "mayBeCalledFull": report.get("may_be_called_full"),
                      "excludedAccountedFor": report.get("excluded_individually_accounted_for"),
                      "census": {"ok": census.get("ok"), "provenRows": census.get("proven_rows"),
                                 "provenVerified": census.get("proven_verified"), "findings": (census.get("findings") or [])[:5]},
                      "failed": failed[:20]}, sort_keys=True))
    return 0 if green else 1


if __name__ == "__main__":
    sys.exit(main())

"""FR-T1-039 (portable verification carrier): the driver is BOUND to the frozen product's manifest. It reads
HK_FROZEN_MANIFEST (JSON: {"files": {path: sha256}}), HK_CARRIER_COMMIT and HK_CARRIER_TREE from its environment and,
before AND after each complete run, hashes every canonical product file in the working tree against that manifest and
confirms the carrier commit and tree are unchanged; the declared recovery checks run first, on a clean tree. Any
mismatch, anywhere, makes the whole result RED. The tooling it drives exists only at the carrier, never at the frozen
commit, and the result says so.

Track 1's DRIVER for HealthKidz's own FULL PROOF (START-HERE.md step 4 / docs/RELEASE-VERIFY.md): the master gate's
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


def product_identity(root, manifest):
    import hashlib
    out = {}
    for rel, want in sorted(manifest.items()):
        p = os.path.join(root, rel)
        got = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.isfile(p) else None
        out[rel] = got == want
    return out


def carrier_identity(root):
    g = lambda *a: subprocess.run(["git", *a], cwd=root, capture_output=True, text=True).stdout.strip()
    return {"commit": g("rev-parse", "HEAD"), "tree": g("rev-parse", "HEAD^{tree}")}


def main():
    root = os.getcwd()
    env = dict(os.environ, HK_ROOT=root, PYTHONDONTWRITEBYTECODE="1")
    manifest = json.loads(os.environ.get("HK_FROZEN_MANIFEST") or "{}").get("files") or {}
    want_carrier = {"commit": os.environ.get("HK_CARRIER_COMMIT"), "tree": os.environ.get("HK_CARRIER_TREE")}
    if not manifest or not all(want_carrier.values()):
        print(json.dumps({"verdict": "GATE_RED", "tests_pass": 0, "tests_fail": 1, "failed": ["NOT_BOUND"],
                          "why": "the driver is not bound to a frozen product manifest and carrier identity (FR-T1-039)"}))
        return 1
    rv = subprocess.run(["sh", "healthkidz/recovery/verify.sh", want_carrier["commit"][:7]], cwd=root, env=env,
                        capture_output=True, text=True, timeout=1800)
    recovery_ok = rv.returncode == 0 and any(l.startswith("RECOVERY VERIFY OK") for l in rv.stdout.splitlines())
    runs, passed, failed = [], 0, 0
    for run in RUNS:
        before = {"productBytes": product_identity(root, manifest), "carrier": carrier_identity(root)}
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
        after = {"productBytes": product_identity(root, manifest), "carrier": carrier_identity(root)}
        runs.append({"run": run, "phasesOk": len(ok_phases), "failedPhases": [p for p in PHASES if p not in ok_phases],
                     "overall": state.get("overall"), "headStable": state.get("HEAD") == state.get("HEAD_now"),
                     "byteIdentityBefore": all(before["productBytes"].values()), "byteIdentityAfter": all(after["productBytes"].values()),
                     "carrierStable": before["carrier"] == want_carrier and after["carrier"] == want_carrier})
    identity_ok = all(r["byteIdentityBefore"] and r["byteIdentityAfter"] and r["carrierStable"] for r in runs)
    green = failed == 0 and all(r["headStable"] for r in runs) and recovery_ok and identity_ok
    print(json.dumps({"verdict": "GATE_GREEN" if green else "GATE_RED", "tests_pass": passed, "tests_fail": failed,
                      "batteries": len(PHASES), "unit": "master-gate phases across three runs", "runs": runs,
                      "recoveryVerify": recovery_ok, "byteIdentityEveryRun": identity_ok,
                      "carrier": dict(want_carrier, manifestFiles=len(manifest)),
                      "statement": ("verification executed by the portable carrier against frozen-product-equivalent bytes; "
                                    "the tooling exists at the carrier commit, not at the frozen commit"),
                      "failed": sorted({p for r in runs for p in r["failedPhases"]} |
                                       ({"recovery"} if not recovery_ok else set()) |
                                       ({"byte-identity/carrier"} if not identity_ok else set()))}, sort_keys=True))
    return 0 if green else 1


if __name__ == "__main__":
    sys.exit(main())

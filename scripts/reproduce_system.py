#!/usr/bin/env python3
"""Reproduce ONE system's own battery at its registered candidate, from the bundle found by its BYTES in the uploads.

    python3 scripts/reproduce_system.py --system LION_BEAT [--uploads DIR]

The command, its result parser and any paths the product declares its run may write come from the roster
(data/seed/systems.json "battery"), each with its source in the product's own documents. The record is merged into
data/intake/reproductions.json (atomic, under the writer lock).
"""
import argparse
import json
import os
import platform
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire.atomic import write_json  # noqa: E402
from empire.intake import inspect_any, sha256_file, git  # noqa: E402
from empire.lock import hold_writer  # noqa: E402
from empire.reproduce import reproduce  # noqa: E402


def find_by_bytes(uploads, want_sha, wd):
    target = os.path.join(wd, want_sha + ".bundle")
    for name in sorted(os.listdir(uploads)):
        p = os.path.join(uploads, name)
        if os.path.isfile(p) and not name.endswith(".sha256"):
            if sha256_file(p) == want_sha:
                return p
            inspect_any(p, wd, 0)
            if os.path.exists(target) and sha256_file(target) == want_sha:
                return target
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True)
    ap.add_argument("--battery", default="battery", help="which declared battery of the system (e.g. masterBattery)")
    ap.add_argument("--uploads", default="/mnt/user-data/uploads")
    a = ap.parse_args()
    with open(os.path.join(ROOT, "data", "seed", "systems.json"), encoding="utf-8") as f:
        sysrec = next(s for s in json.load(f)["systems"] if s["systemId"] == a.system)
    spec = sysrec[a.battery]
    key = spec.get("key") or sysrec["reproductions"]["current"]
    with open(os.path.join(ROOT, "data", "intake", "facts", sysrec["facts"]["current"].replace("@", "__") + ".json"),
              encoding="utf-8") as f:
        pv = json.load(f)["provenance"]
    lock = hold_writer(ROOT, "reproduce_system")
    work_root = spec.get("workRoot")                 # a product's own rule may refuse /tmp (HealthKidz production safety)
    if work_root:
        os.makedirs(work_root, exist_ok=True)
    wd = tempfile.mkdtemp(prefix="rs-", dir=work_root)
    try:
        bundle = find_by_bytes(a.uploads, pv["bundleSha256"], wd)
        if not bundle:
            print("REFUSED: the candidate bundle %s is not in the uploads" % pv["bundleSha256"][:16])
            return 2
        command = spec["command"].replace("{EMPIRE}", ROOT)       # a Track-1 driver, when the product has no single gate
        route = spec.get("route")          # a product's own declared verification route at another commit (recorded)
        at = route or pv
        extra_env = dict(spec.get("env") or {})
        if route and route.get("productManifest"):
            extra_env.update(HK_FROZEN_MANIFEST=json.dumps({"files": route["productManifest"]}),
                             HK_CARRIER_COMMIT=route["commit"], HK_CARRIER_TREE=route["tree"])
        rec = reproduce(bundle, at["ref"], at["commit"], at["tree"], command, wd, extra_env=extra_env,
                        may_write=tuple(spec.get("mayWrite") or ()), parser=tuple(spec["parser"]) if spec.get("parser") else None)
        if route:
            rec["route"] = dict(route, candidateCommit=pv["commit"], candidateTree=pv["tree"])
            gd = rec.get("gateDetail") or {}
            runs = gd.get("runs") or []
            if route.get("productManifest"):
                rec["carrier"] = {                    # FR-T1-039: WHAT is verified, separate from WHAT verifies it
                    "frozenProductCommit": pv["commit"], "frozenProductTree": pv["tree"],
                    "verificationCarrierCommit": route["commit"], "verificationCarrierTree": route["tree"],
                    "canonicalProductManifest": route["productManifest"],
                    "byteIdentity": bool(gd.get("byteIdentityEveryRun")) and bool(runs),
                    "verifierResult": rec.get("result"), "recoveryVerify": gd.get("recoveryVerify"),
                    "sourceStability": bool(rec.get("sourceUnchanged")) and bool(runs) and all(r.get("carrierStable") for r in runs),
                    "statement": "verification executed by the portable carrier against frozen-product-equivalent bytes; the "
                                 "portable tooling exists at the carrier commit, not at the frozen commit"}
        if work_root:
            rec["workRoot"] = {"path": work_root, "why": spec.get("workRootWhy")}
        rec.update(bundleSha256=pv["bundleSha256"], commandSource=spec["source"], system=a.system,
                   environment={"python": platform.python_version(), "git": git("--version"), "platform": platform.platform(),
                                "node": shutil.which("node") and os.popen("node --version").read().strip()})
        path = os.path.join(ROOT, "data", "intake", "reproductions.json")
        with open(path, encoding="utf-8") as f:
            allrec = json.load(f)
        allrec[key] = rec
        write_json(path, allrec)
        print(a.system, key, rec["result"], "ran=%s" % rec.get("ran"), rec.get("verdict") or "", "seconds=%s" % rec.get("seconds"),
              rec.get("detail", "")[:200])
        return 0
    finally:
        shutil.rmtree(wd, ignore_errors=True)
        lock.release()


if __name__ == "__main__":
    sys.exit(main())

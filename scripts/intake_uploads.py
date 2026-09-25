#!/usr/bin/env python3
"""Run the intake pipeline over a directory of uploaded artifacts and write portable evidence into data/intake/.

    python3 scripts/intake_uploads.py [--uploads DIR] [--reproduce]

Only this script touches the artifacts. Everything downstream (registry, graph, cockpit) is derived from the records
it writes, so a fresh restore of this repository can re-derive the Empire state without the uploads.
"""
import argparse
import glob
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire.intake import run_intake, strip_paths, walk_payloads, git, confirm_duplicate, read_anchor_file, match_anchors  # noqa: E402
from empire.reproduce import reproduce  # noqa: E402

OUT = os.path.join(ROOT, "data", "intake")


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.write("\n")


def find_bundle(records, name):
    for rec in records.values():
        for loc, r in walk_payloads(rec["_raw"]):
            if os.path.basename(loc) == name and r.get("kind") == "GIT_BUNDLE":
                return r["_path"], r
    return None, None


def mirror(bundle, workdir):
    m = tempfile.mkdtemp(prefix="facts-", dir=workdir)
    git("clone", "-q", "--mirror", bundle, m)
    return m


def extract_facts(records, workdir):
    facts = {}
    # ---- MIND passports at the reviewed specimen and at the current candidate (the product's own machine truth)
    for name, ref, fid in (("MIND-INDEPENDENT-REVIEW-d54de94.bundle", "mind-d54de94-review-candidate", "MIND@d54de94"),
                           ("MIND-V31-CLOSURE-CANDIDATE-2.bundle", "mind-v31-closure-candidate-2", "MIND@v31c2")):
        path, rec = find_bundle(records, name)
        if not path:
            facts[fid] = {"state": "ARTIFACT_MISSING"}
            continue
        m = mirror(path, workdir)
        try:
            passport = json.loads(git("show", "%s:mega/MIND_BRAIN_PASSPORT.json" % ref, cwd=m))
            tagmsg = git("for-each-ref", "--format=%(contents)", "refs/tags/" + ref, cwd=m)
            facts[fid] = {"provenance": {"bundleSha256": rec["sha256"], "ref": ref, "path": "mega/MIND_BRAIN_PASSPORT.json",
                                        "commit": rec["tags"][ref]["commit"], "tree": rec["tags"][ref]["tree"]},
                          "passport": passport, "tagMessage": tagmsg.split("-----BEGIN")[0].strip()}
        finally:
            shutil.rmtree(m, ignore_errors=True)
    # ---- UMBRELLA (Track-2 reference): its system manifests and its portfolio registry, as REPORTED claims
    path, rec = find_bundle(records, "umbrella-orchestrator.bundle")
    if path:
        ref = "umbrella-universal-01"
        wt = tempfile.mkdtemp(prefix="umb-", dir=workdir)
        try:
            git("clone", "-q", path, wt)
            git("-c", "advice.detachedHead=false", "checkout", "-q", "--detach", ref, cwd=wt)
            code = ("import json,sys; sys.path.insert(0,'.'); from umbrella import manifests as M; "
                    "print(json.dumps({k: getattr(M,k) for k in ('MIND_MANIFEST','WHITEBOXX_MANIFEST','CAPTAIN_MIND_MANIFEST')}))")
            p = subprocess.run([sys.executable, "-I", "-B", "-c", code], cwd=wt, capture_output=True, text=True, timeout=60)
            manifests = json.loads(p.stdout) if p.returncode == 0 else {"error": p.stderr[-400:]}
            registry = {}
            for f in sorted(glob.glob(os.path.join(wt, "docs", "portfolio", "registry", "*.json"))):
                with open(f, encoding="utf-8") as fh:
                    d = json.load(fh)
                registry[os.path.basename(f)[:-5]] = {k: d.get(k) for k in ("name", "class", "maturity", "review", "source",
                                                                             "blockers", "notes", "capabilities", "stage")}
            modules = sorted(f for f in git("ls-tree", "-r", "--name-only", "HEAD", cwd=wt).splitlines()
                             if f.startswith("umbrella/") and f.endswith(".py"))
            testsfiles = sorted(f for f in git("ls-tree", "-r", "--name-only", "HEAD", cwd=wt).splitlines()
                                if f.startswith("tests/") and f.endswith(".py"))
            facts["UMBRELLA@universal-01"] = {"modules": modules, "testFiles": testsfiles,
                "provenance": {"bundleSha256": rec["sha256"], "ref": ref, "commit": rec["branches"]["heads/" + ref]["commit"],
                               "tree": rec["branches"]["heads/" + ref]["tree"],
                               "paths": ["umbrella/manifests.py", "docs/portfolio/registry/*.json"]},
                "epistemicState": "REPORTED", "manifests": manifests, "portfolioRegistry": registry}
        finally:
            shutil.rmtree(wt, ignore_errors=True)
    return facts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uploads", default="/mnt/user-data/uploads")
    ap.add_argument("--reproduce", action="store_true", help="also run each MIND candidate's own battery and checks")
    a = ap.parse_args()
    with open(os.path.join(ROOT, "data", "seed", "uploads.json"), encoding="utf-8") as f:
        seed = json.load(f)["uploads"]
    workdir = tempfile.mkdtemp(prefix="track1-intake-")
    records, index = {}, {}
    try:
        anchors_found = []
        for name in sorted(os.listdir(a.uploads)):
            path = os.path.join(a.uploads, name)
            if not os.path.isfile(path):
                continue
            if name.endswith(".sha256"):
                anchors_found.append(read_anchor_file(path))
                continue
            s = seed.get(name)
            rec = run_intake(path, workdir, anchors=(s or {}).get("anchors"), expectations=(s or {}).get("expectations"),
                             classification=(s or {}).get("classification"), register=s is not None)
            if s is None:
                rec["notes"].append("no seed entry: stopped before classification (unknown artifacts are never guessed)")
            rec["_raw"] = rec["inspection"]
            records[name] = rec
        # duplicate claims are CHECKED, not believed: the original's sha must appear as a payload of the duplicate
        for name, rec in records.items():
            cls = rec.get("classification") or {}
            if cls.get("class") == "DUPLICATE":
                orig = records.get(cls["duplicateOf"])
                rec["duplicateCheck"] = {"original": cls["duplicateOf"],
                                         "confirmed": bool(orig) and confirm_duplicate(rec, orig["sha256"])}
                if not rec["duplicateCheck"]["confirmed"]:
                    rec["problems"].append("DUPLICATE claim not confirmed by hash")
                    rec["stoppedAt"] = "CLASSIFIED"
        # standalone checksum files anchor OUTER packages; matched by content hash, never by file name
        anchor_index, unmatched = match_anchors(anchors_found, {n: r["sha256"] for n, r in records.items()})
        for x in anchor_index:
            for h in x["matchedUploads"]:
                records[h].setdefault("externalAnchors", []).append({"anchorFile": x["anchorFile"], "claimedName": x["name"]})
        dump(os.path.join(OUT, "ANCHORS.json"), {"anchors": anchor_index, "unmatched": unmatched})
        repro = {}
        if not a.reproduce and os.path.exists(os.path.join(OUT, "reproductions.json")):
            pass            # previous reproductions stay the evidence; they are pinned by commit+tree, not by upload name
        if a.reproduce:
            env = {"python": platform.python_version(), "git": git("--version"), "platform": platform.platform()}
            cmd = ("sh scripts/battery.sh && python3 scripts/mind_brain_passport.py --check && "
                   "python3 scripts/mind_package_manifest.py --check")
            for bname, ref in (("MIND-INDEPENDENT-REVIEW-d54de94.bundle", "mind-d54de94-review-candidate"),
                               ("MIND-V31-CLOSURE-CANDIDATE-2.bundle", "mind-v31-closure-candidate-2")):
                p, r = find_bundle(records, bname)
                if p:
                    t = r["tags"][ref]
                    out = reproduce(p, ref, t["commit"], t["tree"], cmd, workdir)
                    out.update(bundleSha256=r["sha256"], environment=env)
                    repro[ref] = out
            # Captain Mind: the Track-2 line pins it at a commit inside the MIND history. Reproduce its own battery at that
            # pin from the ANCHORED review bundle (sidecar + external checksum), never from a checksum-pending one.
            p, r = find_bundle(records, "MIND-INDEPENDENT-REVIEW-d54de94.bundle")
            if p:
                out = reproduce(p, "3018537ed5e2cc9ae651870de77bd1a2ae88b798", "3018537ed5e2cc9ae651870de77bd1a2ae88b798",
                                "5960465fa527f7f1c02279d3734e1982a070bd15", "python3 -m unittest discover -s tests", workdir)
                out.update(bundleSha256=r["sha256"], environment=env,
                           pinSource="UMBRELLA@universal-01 umbrella/manifests.py CAPTAIN_MIND_MANIFEST (REPORTED)")
                repro["captain-mind@3018537"] = out
            dump(os.path.join(OUT, "reproductions.json"), repro)
        facts = extract_facts(records, workdir)
        for fid, fact in facts.items():
            dump(os.path.join(OUT, "facts", fid.replace("@", "__") + ".json"), fact)
        for name, rec in records.items():
            rec.pop("_raw")
            dump(os.path.join(OUT, "artifacts", name + ".json"), strip_paths(rec))
            index[name] = {"externalAnchors": rec.get("externalAnchors", []), "sha256": rec["sha256"], "stagesPassed": rec["stagesPassed"], "stoppedAt": rec["stoppedAt"],
                           "class": (rec.get("classification") or {}).get("class"), "problems": rec["problems"],
                           "blockers": rec.get("eligibilityBlockers", [])}
        dump(os.path.join(OUT, "INDEX.json"), index)
        for n, i in index.items():
            print("%-50s %-18s %s %s" % (n, i["class"], "ELIGIBLE" if not i["stoppedAt"] else "HELD at " + i["stoppedAt"],
                                        "; ".join(i["problems"] + i["blockers"])))
        for ref, r in repro.items():
            print("reproduce %s: %s ran=%s" % (ref, r["result"], r.get("ran")))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()

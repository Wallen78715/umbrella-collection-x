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
from empire.intake import (run_intake, strip_paths, walk_payloads, git, read_anchor_file, match_anchors,  # noqa: E402
                           collapse_duplicates, sha256_file)
from empire.reproduce import reproduce  # noqa: E402

OUT = os.path.join(ROOT, "data", "intake")


def record_file(name):
    """Evidence file for a record: flat (no directories from member paths) and unique."""
    import hashlib
    flat = "".join(c if c.isalnum() or c in "._-() []" else "_" for c in name)[:120]
    return "%s-%s.json" % (flat, hashlib.sha256(name.encode()).hexdigest()[:8]) if flat != name else name + ".json"


def dump(path, obj):
    from empire.atomic import write_json
    write_json(path, obj)                                  # atomic: a crash never leaves half-written evidence (H16)


def prepare_uploads(uploads, workdir):
    """Every regular upload, plus files rebuilt from verified parts (founder-kit/prepare_upload.py). Manifests are
    recognised by CONTENT; parts are matched by sha256; a failed rebuild leaves its parts visible as ordinary uploads."""
    from empire.intake import reassemble, PARTS_FORMAT
    files = [(n, os.path.join(uploads, n)) for n in sorted(os.listdir(uploads)) if os.path.isfile(os.path.join(uploads, n))]
    by_sha = {}
    for n, p in files:
        by_sha.setdefault(sha256_file(p), p)
    manifests = []
    for n, p in files:
        if os.path.getsize(p) < (1 << 20):
            try:
                with open(p, encoding="utf-8") as f:
                    m = json.load(f)
            except (ValueError, UnicodeDecodeError, OSError):
                continue
            if isinstance(m, dict) and m.get("format") == PARTS_FORMAT:
                manifests.append((n, p, m))
    consumed, extra, results = set(), [], []
    for n, p, m in manifests:
        out = os.path.join(workdir, "rebuilt-%d-%s" % (len(results), os.path.basename(str(m.get("name", "x")))))
        r = reassemble(m, by_sha, out)
        results.append(dict({k: v for k, v in r.items() if k != "path"}, manifest=n))
        consumed.add(p)
        if r["state"] == "REASSEMBLED":
            consumed |= {by_sha[x] for x in r["partShas"]}
            extra.append(("%s [rebuilt from %d parts]" % (m["name"], r["parts"]), out))
    return [(n, p) for n, p in files if p not in consumed] + extra, results


def explode_estates(records, seed, claims, workdir):
    """FR-T1-029: an UNCLASSIFIED archive that directly contains other packages is a preservation/intake ESTATE, not a
    live repository. Each package inside is taken in individually, found by content (seed by its own sha256), and
    inherits the estate's anchoring: bytes fixed by the estate's checksum are fixed for everything inside."""
    done = set()
    while True:                        # estates inside estates (a transfer wrapper around the Master Archive) recurse
        todo = [n for n in sorted(records) if n not in done]
        if not todo:
            return
        pre = collapse_duplicates(records)
        for name in todo:
            done.add(name)
            _explode_one(records, name, pre, seed, claims, workdir)


def _explode_one(records, name, pre, seed, claims, workdir):
    if True:
        rec = records[name]
        if rec.get("classification") or pre.get(name, {}).get("class") == "DUPLICATE":
            return
        if rec.get("memberOf") and not rec.get("soleContentOfWrapper"):
            return                     # only a transfer wrapper is unwrapped; product packages inside an estate stay whole
        kids = {m: r for m, r in (rec["inspection"].get("nested") or {}).items()
                if r.get("kind") in ("ZIP", "GIT_BUNDLE", "TAR")}
        if not kids:
            return
        # anchored by an uploaded checksum, or by the checksum of the estate that contains it (bytes fixed above)
        estate_anchored = claims.get(rec["sha256"]) == rec["sha256"] or bool(rec.get("inheritedAnchor"))
        side_ok = {sc["claimed"] for sc in rec["inspection"].get("sidecars", []) if sc["ok"]}
        rec["classification"] = {"class": "ESTATE_ARCHIVE",
                                 "why": "archive of %d packages, each taken in individually (FR-T1-029)" % len(kids)}
        rec["stagesPassed"] = [x for x in rec["stagesPassed"] if x not in ("CLASSIFIED", "REGISTERED")] + ["CLASSIFIED", "REGISTERED"]
        rec["problems"] = [p for p in rec["problems"] if p not in ("no classification supplied", "not registered")]
        rec["stoppedAt"], rec["eligibilityBlockers"] = "ELIGIBLE_FOR_ONBOARDING", [
            "estate archive: a preservation/intake estate, never a live repository (FR-T1-029)"]
        rec["members"] = []
        for m, r in sorted(kids.items()):
            msha = r["sha256"]
            s = seed.get(msha) or track1_self(r["_path"], workdir)
            anchors = dict(claims, **((s or {}).get("anchors") or {}))
            if msha in side_ok:
                anchors[msha] = msha                  # the estate's checksum list names THIS member: its own hash
            anchored_here = estate_anchored or msha in side_ok
            mrec = run_intake(r["_path"], workdir, anchors=anchors, expectations=(s or {}).get("expectations"),
                              classification=(s or {}).get("classification"), register=s is not None,
                              container_anchored=estate_anchored and msha not in side_ok)
            if s is None:
                mrec["notes"].append("no seed entry for these bytes: UNCLASSIFIED (unknown artifacts are never guessed)")
            mrec["memberOf"], mrec["_raw"] = name, mrec["inspection"]
            mrec["inheritedAnchor"] = anchored_here
            mrec["soleContentOfWrapper"] = len(kids) == 1
            if mrec["inspection"].get("kind") == "GIT_BUNDLE":
                mrec["inspection"]["_path"] = r["_path"]
            mname = "%s::%s" % (name, m)
            records[mname] = mrec
            rec["members"].append(mname)


def track1_self(path, workdir):
    """Track 1's own bundle, recognised by CONTENT (candidate tags inside git), never by its file name."""
    from empire.intake import inspect
    from empire.resume import self_classification
    cls = self_classification(inspect(path, workdir))
    return {"anchors": {}, "expectations": [], "classification": cls} if cls else None


def _bundles(records):
    """Every git bundle in the intake, canonical (non-duplicate) and anchored copies first. Order is by trust, and
    bytes decide identity: two copies with equal sha256 are the same bundle whatever they are called."""
    seen, out = set(), []
    for n in sorted(records, key=lambda n: ((records[n].get("classification") or {}).get("class") == "DUPLICATE", n)):
        rec = records[n]
        for _, r in walk_payloads(rec["_raw"]):
            if r.get("kind") == "GIT_BUNDLE" and r["sha256"] not in seen:
                seen.add(r["sha256"])
                out.append((rec.get("hashState") == "VERIFIED_AGAINST_ANCHOR", r))
    return [r for _, r in sorted(out, key=lambda t: not t[0])]


def find_bundle(records, ref=None, commit=None, workdir=None):
    """Locate a bundle by what it CONTAINS: a tag or branch name inside git, or a commit object."""
    for r in _bundles(records):
        if ref and (ref in r.get("tags", {}) or ("heads/" + ref) in r.get("branches", {})):
            return r["_path"], r
    if commit:
        for r in _bundles(records):
            m = tempfile.mkdtemp(prefix="has-", dir=workdir)
            try:
                git("clone", "-q", "--mirror", r["_path"], m)
                if subprocess.run(["git", "cat-file", "-e", commit + "^{commit}"], cwd=m,
                                  stderr=subprocess.DEVNULL).returncode == 0:
                    return r["_path"], r
            finally:
                shutil.rmtree(m, ignore_errors=True)
    return None, None


def mirror(bundle, workdir):
    m = tempfile.mkdtemp(prefix="facts-", dir=workdir)
    git("clone", "-q", "--mirror", bundle, m)
    return m


def lineage(records, commits, workdir):
    """FR-T1-020 (lineage): record git ancestry between every pair of known candidate commits, from any bundle that
    carries both. Newer means DESCENDANT, never 'labelled current' and never 'later file name'."""
    pairs = {}
    for r in _bundles(records):
        if r.get("structureError"):
            continue                                   # a thin or unreadable bundle proves no lineage (recorded as such)
        try:
            m = mirror(r["_path"], workdir)
        except IntakeError:
            continue
        try:
            present = [c for c in commits if subprocess.run(["git", "cat-file", "-e", c + "^{commit}"], cwd=m,
                                                            stderr=subprocess.DEVNULL).returncode == 0]
            for a in present:
                for b in present:
                    if a != b and (a, b) not in pairs and subprocess.run(
                            ["git", "merge-base", "--is-ancestor", a, b], cwd=m).returncode == 0:
                        pairs[(a, b)] = {"ancestor": a, "descendant": b, "provenBy": r["sha256"]}
        finally:
            shutil.rmtree(m, ignore_errors=True)
    return {"pairs": [pairs[k] for k in sorted(pairs)], "commits": sorted(commits)}


def extract_facts(records, workdir):
    facts = {}
    # ---- MIND passports at the reviewed specimen and at the current candidate (the product's own machine truth)
    for ref, fid in (("mind-d54de94-review-candidate", "MIND@d54de94"), ("mind-v31-closure-candidate-2", "MIND@v31c2")):
        path, rec = find_bundle(records, ref=ref)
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
    path, rec = find_bundle(records, ref="umbrella-universal-01")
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
    # ---- any system whose roster names a candidate bundle BY ITS BYTES and a ref to resolve inside it
    with open(os.path.join(ROOT, "data", "seed", "systems.json"), encoding="utf-8") as f:
        roster = json.load(f)["systems"]
    for sysrec in roster:
        for fid, spec in (sysrec.get("candidateFacts") or {}).items():
            found = next((r for r in _bundles(records) if r.get("sha256") == spec["bundleSha256"]), None)
            if found is None:
                facts[fid] = {"state": "ARTIFACT_MISSING", "wanted": spec}
                continue
            ref = spec["ref"]
            entry = (found.get("tags") or {}).get(ref) or (found.get("branches") or {}).get("heads/" + ref)
            if not entry:
                facts[fid] = {"state": "REF_ABSENT", "wanted": spec}
                continue
            facts[fid] = {"provenance": {"bundleSha256": found["sha256"], "ref": ref, "commit": entry["commit"],
                                        "tree": entry["tree"], "system": sysrec["systemId"]},
                          "found": "by the bundle's bytes (sha256), ref resolved inside git"}
    return facts


def _code_provenance():
    """Which code produced this run (INTEGRITY_EVENT-4 follow-up): the commit, and whether any CODE was uncommitted."""
    import subprocess as _sp
    head = _sp.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    st = _sp.run(["git", "status", "--porcelain", "--", "empire", "scripts", "tests"], cwd=ROOT, capture_output=True, text=True).stdout
    return {"commit": head, "uncommittedCode": sorted(l[3:] for l in st.splitlines())}


class PartialUploadSet(Exception):
    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uploads", default="/mnt/user-data/uploads")
    ap.add_argument("--reproduce", action="store_true", help="also run each MIND candidate's own battery and checks")
    ap.add_argument("--out", default=None, help="write evidence here instead of data/intake (rehearsals)")
    a = ap.parse_args()
    global OUT
    if a.out:
        OUT = a.out
    from empire.lock import hold_writer
    lock = hold_writer(ROOT, "intake_uploads")
    with open(os.path.join(ROOT, "data", "seed", "uploads.json"), encoding="utf-8") as f:
        seed = json.load(f)["artifacts"]          # keyed by sha256 of the uploaded bytes (FR-T1-020)
    workdir = tempfile.mkdtemp(prefix="track1-intake-")
    records, index = {}, {}
    refused = False
    # ALL-OR-NOTHING (after the first Master Archive run crashed midway): the run writes into a staging copy of the
    # evidence directory, which replaces the real one only when the whole run has succeeded
    final_out, staged = OUT, OUT.rstrip("/") + ".staging-%d" % os.getpid()
    if os.path.isdir(final_out):
        shutil.copytree(final_out, staged)
    OUT = staged
    ok = False
    try:
        uploads, reassembly = prepare_uploads(a.uploads, workdir)
        # FAIL CLOSED ON A PARTIAL UPLOAD SET (FINAL MASSIVE INTEGRATION §020/§023): a run REPLACES the index, the
        # anchors and the lineage with what THIS set of uploads shows, so running over a directory that lacks artifacts
        # already indexed would silently drop them -- and a recomputed lineage can change which candidate is admitted.
        prev_index = os.path.join(staged, "INDEX.json")
        if os.path.exists(prev_index):
            with open(prev_index, encoding="utf-8") as f:
                before = {v["sha256"] for v in json.load(f).values() if v.get("sha256")}
            now = {sha256_file(path) for _n, path in uploads}
            absent = sorted(before - now)
            if absent:
                raise PartialUploadSet("REFUSED: %d artifact(s) already in the evidence index are not in %s; a run over a partial "
                                       "upload set would drop them from INDEX, ANCHORS and LINEAGE. Supply the complete set, or "
                                       "rehearse into an empty --out directory. First missing: %s" % (len(absent), a.uploads, absent[0][:16]))
        # every standalone checksum file is read FIRST: its claims anchor bytes wherever they are found (by content)
        anchors_found = [read_anchor_file(p) for n, p in uploads if n.endswith(".sha256")]
        claims = {c["sha256"]: c["sha256"] for af in anchors_found for c in af["claims"]}
        for name, path in uploads:
            if name.endswith(".sha256"):
                continue
            s = seed.get(sha256_file(path)) or track1_self(path, workdir)
            rec = run_intake(path, workdir, anchors=dict(claims, **((s or {}).get("anchors") or {})),
                             expectations=(s or {}).get("expectations"),
                             classification=(s or {}).get("classification"), register=s is not None)
            if s is None:
                rec["notes"].append("no seed entry for these bytes: UNCLASSIFIED (unknown artifacts are never guessed)")
            rec["_raw"] = rec["inspection"]
            if rec["inspection"].get("kind") == "GIT_BUNDLE":
                rec["inspection"]["_path"] = path       # a BARE bundle upload is located like a nested one (rehearsal R1)
            records[name] = rec
        explode_estates(records, seed, claims, workdir)
        # duplicates collapse by CONTENT, computed, never declared (FR-T1-020)
        for name, rel in collapse_duplicates(records).items():
            rec = records[name]
            rec["collapse"] = rel
            if rel.get("class") == "DUPLICATE":
                rec["classification"] = {"class": "DUPLICATE", "duplicateOf": rel["canonical"], "relation": rel["relation"],
                                         "why": "content-hash collapse: %s of %s…" % (rel["relation"], rel["canonicalSha256"][:12])}
                rec["duplicateCheck"] = {"original": rel["canonical"], "confirmed": True, "by": "sha256"}
                rec["stagesPassed"] = [x for x in rec["stagesPassed"] if x not in ("CLASSIFIED", "REGISTERED")] + ["CLASSIFIED", "REGISTERED"]
                rec["problems"] = [p for p in rec["problems"] if p not in ("no classification supplied", "not registered")]
                rec["stoppedAt"], rec["eligibilityBlockers"] = "ELIGIBLE_FOR_ONBOARDING", ["class DUPLICATE is preserved, not onboarded"]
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
            for ref in ("mind-d54de94-review-candidate", "mind-v31-closure-candidate-2"):
                p, r = find_bundle(records, ref=ref)
                if p:
                    t = r["tags"][ref]
                    out = reproduce(p, ref, t["commit"], t["tree"], cmd, workdir)
                    out.update(bundleSha256=r["sha256"], environment=env)
                    repro[ref] = out
            # Captain Mind: the Track-2 line pins it at a commit inside the MIND history. Reproduce its own battery at that
            # pin from the ANCHORED review bundle (sidecar + external checksum), never from a checksum-pending one.
            p, r = find_bundle(records, commit="3018537ed5e2cc9ae651870de77bd1a2ae88b798", workdir=workdir)
            if p:
                out = reproduce(p, "3018537ed5e2cc9ae651870de77bd1a2ae88b798", "3018537ed5e2cc9ae651870de77bd1a2ae88b798",
                                "5960465fa527f7f1c02279d3734e1982a070bd15", "python3 -m unittest discover -s tests", workdir)
                out.update(bundleSha256=r["sha256"], environment=env,
                           pinSource="UMBRELLA@universal-01 umbrella/manifests.py CAPTAIN_MIND_MANIFEST (REPORTED)")
                repro["captain-mind@3018537"] = out
            dump(os.path.join(OUT, "reproductions.json"), repro)
        facts = extract_facts(records, workdir)
        known = set()
        if os.path.exists(os.path.join(OUT, "reproductions.json")):
            with open(os.path.join(OUT, "reproductions.json"), encoding="utf-8") as f:
                known = {r["commit"] for r in json.load(f).values() if r.get("commit")}
        known |= {f["provenance"]["commit"] for f in facts.values() if "commit" in (f.get("provenance") or {})}
        facts["LINEAGE"] = lineage(records, sorted(known), workdir)
        for fid, fact in facts.items():
            dump(os.path.join(OUT, "facts", fid.replace("@", "__") + ".json"), fact)
        for name, rec in records.items():
            rec.pop("_raw")
            rec["recordName"] = name                    # the key; the FILE name is made flat and safe (rehearsal R3)
            dump(os.path.join(OUT, "artifacts", record_file(name)), strip_paths(rec))
            index[name] = {"externalAnchors": rec.get("externalAnchors", []), "sha256": rec["sha256"], "stagesPassed": rec["stagesPassed"], "stoppedAt": rec["stoppedAt"],
                           "class": (rec.get("classification") or {}).get("class"), "problems": rec["problems"],
                           "blockers": rec.get("eligibilityBlockers", [])}
        dump(os.path.join(OUT, "INDEX.json"), index)
        import time as _t
        dump(os.path.join(OUT, "RUN.json"), {"code": _code_provenance(), "at": _t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime()), "uploads": len(index),
                                             "reassembly": reassembly,
                                             "anchorFiles": len(anchors_found),
                                             "duplicates": sum(1 for i in index.values() if i["class"] == "DUPLICATE"),
                                             "reproduced": bool(a.reproduce)})
        for n, i in index.items():
            print("%-50s %-18s %s %s" % (n, i["class"], "ELIGIBLE" if not i["stoppedAt"] else "HELD at " + i["stoppedAt"],
                                        "; ".join(i["problems"] + i["blockers"])))
        for ref, r in repro.items():
            print("reproduce %s: %s ran=%s" % (ref, r["result"], r.get("ran")))
        ok = True
    except PartialUploadSet as e:
        sys.stderr.write(str(e) + "\n")
        refused = True
    finally:
        OUT = final_out
        if ok:
            old = final_out.rstrip("/") + ".old-%d" % os.getpid()
            if os.path.isdir(final_out):
                os.replace(final_out, old)
            os.replace(staged, final_out)
            shutil.rmtree(old, ignore_errors=True)
        else:
            shutil.rmtree(staged, ignore_errors=True)          # a failed run leaves the evidence exactly as it was
        shutil.rmtree(workdir, ignore_errors=True)
        lock.release()
    if refused:
        sys.exit(5)                                    # a refusal is never an exit 0


if __name__ == "__main__":
    main()

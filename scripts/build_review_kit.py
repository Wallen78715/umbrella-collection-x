#!/usr/bin/env python3
"""Build a blind review kit for a candidate (FINAL MASSIVE INTEGRATION §028):
    python3 scripts/build_review_kit.py KIT_DIR TAG TESTED OUT NAME
Package A: the neutral contract, blindness rules, result template, reproduce script, CANDIDATE-IDENTITY.json and the
candidate's bundle. Package B: the builder's suspected weaknesses, the reconciliation guide and the builder's evidence
VERBATIM from the tag (listed in KIT_DIR/EVIDENCE.txt). Refuses to finish if A leaks builder material, B misses a
suspected weakness, or B's evidence differs from the tag."""
import hashlib, json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEAK = re.compile(r"\b(F-U\d+|D-T2-\d+|H-T2-\d+)\b|INTEGRITY[_-]EVENT|REPRODUCTION-FINDING|SUSPECTED")


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def evidence_list(kit):
    with open(os.path.join(kit, "EVIDENCE.txt")) as f:
        return [l.strip() for l in f if l.strip()]


def build(kit, tag, tested, out, name):
    A, B = os.path.join(out, name + "-A"), os.path.join(out, name + "-B")
    for d in (A, B):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(A, "inputs")); os.makedirs(os.path.join(B, "builder-evidence"))
    subprocess.run(["git", "bundle", "create", "-q", os.path.join(A, "inputs", "umbrella-empire-canonical.bundle"), "--all"], cwd=ROOT, check=True)
    for f in sorted(os.listdir(os.path.join(kit, "package-a"))):
        shutil.copy(os.path.join(kit, "package-a", f), A)
    os.chmod(os.path.join(A, "reproduce.sh"), 0o755)
    with open(os.path.join(A, "SHA256SUMS"), "w") as f:
        f.write("%s  inputs/umbrella-empire-canonical.bundle\n" % sha(os.path.join(A, "inputs", "umbrella-empire-canonical.bundle")))   # verifiable from the package root
    ident = {"tag": tag, "tagObject": git("rev-parse", "refs/tags/" + tag).strip(), "commit": git("rev-parse", tag + "^{commit}").strip(),
             "tree": git("rev-parse", tag + "^{tree}").strip(), "testedCode": tested}
    with open(os.path.join(A, "CANDIDATE-IDENTITY.json"), "w") as f:
        json.dump(ident, f, indent=1)
    with open(os.path.join(A, "README.txt"), "w") as f:
        f.write("INDEPENDENT REVIEW -- PACKAGE A (blind first pass) for %s\n1. Read BLINDNESS.md, then CONTRACT.md.\n"
                "2. ./reproduce.sh quick   3. Attack the claim; report with RESULT-TEMPLATE.md.\n4. ./reproduce.sh full    "
                "5. Then ask for Package B and reconcile.\nNeeds git, Python 3.12 and the Python package `cryptography`. No network.\n" % tag)
    for f in sorted(os.listdir(os.path.join(kit, "package-b"))):
        shutil.copy(os.path.join(kit, "package-b", f), B)
    for rel in evidence_list(kit):
        with open(os.path.join(B, "builder-evidence", os.path.basename(rel)), "w") as fh:
            fh.write(git("show", "%s:%s" % (tag, rel)))
    for rel in post_list(kit):                                        # evidence made AFTER the tag, verbatim from HEAD
        with open(os.path.join(B, "builder-evidence", "post-candidate-" + os.path.basename(rel)), "w") as fh:
            fh.write(git("show", "HEAD:%s" % rel))
    return A, B, ident


def post_list(kit):
    p = os.path.join(kit, "EVIDENCE-POST.txt")
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return [l.strip() for l in f if l.strip()]


def check(A, B, kit, tag):
    v, texts = [], {}
    for base in (A, B):
        for d, _, fs in os.walk(base):
            for f in fs:
                if not f.endswith(".bundle"):
                    with open(os.path.join(d, f), errors="ignore") as fh:
                        texts[(base, os.path.relpath(os.path.join(d, f), base))] = fh.read()
    with open(os.path.join(B, "SUSPECTED-WEAKNESSES.md")) as fh:
        markers = re.findall(r"\*\*(.+?)\*\*", fh.read())
    if len(markers) < 5:
        v.append("B lists too few suspected weaknesses (%d)" % len(markers))
    for (base, n), body in texts.items():
        if base != A:
            continue
        if re.search(r"builder-evidence|SUSPECTED-WEAKNESSES|RECONCILIATION", n):
            v.append("A carries builder material: %s" % n)
        for m in markers:
            if m.lower() in body.lower():                               # case never hides a leak
                v.append("A reveals the suspected weakness %r in %s" % (m, n))
        if LEAK.search(body):
            v.append("A cites a builder finding in %s" % n)
    for rel in evidence_list(kit):
        if texts.get((B, "builder-evidence/" + os.path.basename(rel))) != git("show", "%s:%s" % (tag, rel)):
            v.append("B's %s differs from the candidate tag" % os.path.basename(rel))
    for rel in post_list(kit):
        if texts.get((B, "builder-evidence/post-candidate-" + os.path.basename(rel))) != git("show", "HEAD:%s" % rel):
            v.append("B's post-candidate %s differs from HEAD" % os.path.basename(rel))
    return v, markers


if __name__ == "__main__":
    kit, tag, tested, out, name = sys.argv[1:6]
    A, B, ident = build(kit, tag, tested, out, name)
    problems, markers = check(A, B, kit, tag)
    print(json.dumps({"A": A, "B": B, "identity": ident, "suspectedWeaknesses": len(markers), "problems": problems}, indent=1))
    sys.exit(1 if problems else 0)

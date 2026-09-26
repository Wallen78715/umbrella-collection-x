"""End-to-end runs of scripts/intake_uploads.py on synthetic uploads, into a scratch output (never data/intake)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.helpers import make_repo, make_bundle, sh, sha

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class IntakeScriptTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.up = os.path.join(self.d, "uploads")
        os.makedirs(self.up)
        r = os.path.join(self.d, "r")
        make_repo(r)
        sh(r, "git", "branch", "-m", "track1-empire-01")
        sh(r, "git", "tag", "-a", "track1-empire-01-candidate-1", "-m", "c1")
        make_bundle(r, os.path.join(self.up, "umbrella-empire-track1 (1).bundle"))

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_intake(self):
        out = os.path.join(self.d, "out")
        p = subprocess.run([sys.executable, "scripts/intake_uploads.py", "--uploads", self.up, "--out", out], cwd=ROOT,
                           capture_output=True, text=True, timeout=240)
        self.assertEqual(p.returncode, 0, p.stdout[-800:] + p.stderr[-1500:])
        with open(os.path.join(out, "INDEX.json")) as f:
            return json.load(f)

    def test_a_partial_upload_set_is_refused_and_leaves_the_evidence_untouched(self):
        first = self.run_intake()                                        # the complete set
        out = os.path.join(self.d, "out")
        with open(os.path.join(out, "INDEX.json")) as f:
            before = f.read()
        bundle = os.path.join(self.up, "umbrella-empire-track1 (1).bundle")
        moved = os.path.join(self.d, "elsewhere.bundle")
        os.replace(bundle, moved)
        with open(os.path.join(self.up, "note.txt"), "w") as f:
            f.write("an unrelated upload")
        p = subprocess.run([sys.executable, "scripts/intake_uploads.py", "--uploads", self.up, "--out", out], cwd=ROOT,
                           capture_output=True, text=True, timeout=240)
        self.assertEqual(p.returncode, 5, p.stdout[-400:] + p.stderr[-800:])          # refused -- never an exit 0
        self.assertIn("REFUSED", p.stderr)
        with open(os.path.join(out, "INDEX.json")) as f:
            self.assertEqual(f.read(), before)                                        # the evidence is untouched
        os.replace(moved, bundle)                                                     # the complete set again
        second = self.run_intake()
        self.assertEqual(len(second), len(first) + 1)                                 # the new upload joins; nothing drops

    def test_estate_members_are_taken_in_individually_and_inherit_its_anchor(self):
        import zipfile
        o = os.path.join(self.d, "p")
        make_repo(o, tag="p1")
        pb = make_bundle(o, os.path.join(self.d, "p.bundle"))
        pkg = os.path.join(self.d, "PRODUCT.zip")
        with zipfile.ZipFile(pkg, "w") as z:
            z.write(pb, "p.bundle")                                   # no sidecar inside the package
        estate = os.path.join(self.up, "ESTATE.zip")
        with zipfile.ZipFile(estate, "w") as z:
            z.write(pkg, "10_PRODUCTS/PRODUCT.zip")
            z.write(pkg, "10_PRODUCTS/PRODUCT (1).zip")               # a duplicate inside the estate
            z.writestr("art/LOGO_CANON_FINAL.png", b"\x89PNG fake")
        h = sha(estate)
        with open(os.path.join(self.up, "ESTATE.zip.sha256"), "w") as f:
            f.write("%s  ESTATE.zip\n" % h)
        idx = self.run_intake()
        self.assertEqual(idx["ESTATE.zip"]["class"], "ESTATE_ARCHIVE")
        members = {n: i for n, i in idx.items() if n.startswith("ESTATE.zip::")}
        self.assertEqual(len(members), 2)
        classes = sorted(str(i["class"]) for i in members.values())
        self.assertEqual(classes, ["DUPLICATE", "None"])              # unknown bytes stay unclassified; copy collapses
        arts = {}
        for fn in os.listdir(os.path.join(self.d, "out", "artifacts")):
            with open(os.path.join(self.d, "out", "artifacts", fn), encoding="utf-8") as f:
                a = json.load(f)
            arts[a["recordName"]] = a
        self.assertFalse([x for x in os.listdir(os.path.join(self.d, "out", "artifacts"))
                          if os.path.isdir(os.path.join(self.d, "out", "artifacts", x))])        # flat evidence (R3)
        member_states = [a["hashState"] for k, a in arts.items() if a.get("memberOf")]
        # FR-T1-038: the estate's checksum anchors the estate; members it does not name are container-anchored only
        self.assertTrue(member_states and all(s == "CONTAINER_ANCHORED" for s in member_states), member_states)

    def test_an_estate_inside_a_transfer_wrapper_is_opened_level_by_level(self):
        import zipfile
        o = os.path.join(self.d, "p")
        make_repo(o, tag="p1")
        pb = make_bundle(o, os.path.join(self.d, "p.bundle"))
        pkg = os.path.join(self.d, "PRODUCT.zip")
        with zipfile.ZipFile(pkg, "w") as z:
            z.write(pb, "p.bundle")
        pkg2 = os.path.join(self.d, "OTHER.zip")
        with zipfile.ZipFile(pkg2, "w") as z:
            z.writestr("notes.md", "other product")                       # documents only: nothing nested to authenticate
        estate = os.path.join(self.d, "MASTER.zip")
        with zipfile.ZipFile(estate, "w") as z:
            z.write(pkg, "03-PRODUCT/PRODUCT.zip")
            z.write(pkg2, "04-OTHER/OTHER.zip")
            z.writestr("00-READ-ME-FIRST.md", "# estate")
            z.writestr("SHA256SUMS.txt", "%s  04-OTHER/OTHER.zip\n" % sha(pkg2))       # names ONE member only
        wrapper = os.path.join(self.up, "wetransfer_master.zip")
        with zipfile.ZipFile(wrapper, "w") as z:
            z.write(estate, "MASTER.zip")
            z.writestr("MASTER.zip.sha256", "%s  MASTER.zip\n" % sha(estate))
        idx = self.run_intake()
        classes = {n.split("::")[-1]: i["class"] for n, i in idx.items() if n.startswith("wetransfer")}
        self.assertEqual(classes["wetransfer_master.zip"], "DUPLICATE")             # transport: a wrapper of the estate
        self.assertEqual(classes["MASTER.zip"], "ESTATE_ARCHIVE")                    # the estate inside was opened too
        self.assertIn("03-PRODUCT/PRODUCT.zip", classes)
        self.assertFalse([n for n in idx if n.endswith("PRODUCT.zip::p.bundle")])     # product packages stay whole
        arts = {}
        for fn in os.listdir(os.path.join(self.d, "out", "artifacts")):
            with open(os.path.join(self.d, "out", "artifacts", fn), encoding="utf-8") as f:
                a = json.load(f)
            arts[a["recordName"]] = a
        product = next(a for n, a in arts.items() if n.endswith("::03-PRODUCT/PRODUCT.zip"))
        self.assertEqual(product["hashState"], "CONTAINER_ANCHORED")               # two levels of containers only
        named = next(a for n, a in arts.items() if n.endswith("::04-OTHER/OTHER.zip"))
        self.assertEqual(named["hashState"], "VERIFIED_AGAINST_ANCHOR")             # named in the estate's SHA256SUMS
        # a bundle INSIDE a named package would still need its own recorded hash (FR-T1-038; see test_intake)

    def test_bare_bundle_upload_is_taken_in_and_recognised_as_track1(self):
        idx = self.run_intake()
        self.assertEqual([i["class"] for i in idx.values()], ["TRACK1_SELF"])


if __name__ == "__main__":
    unittest.main()

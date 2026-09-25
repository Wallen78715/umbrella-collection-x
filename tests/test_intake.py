import os
import shutil
import tempfile
import unittest

from empire.intake import run_intake, confirm_duplicate, inspect_zip, unsafe_member, collapse_duplicates
from tests.helpers import make_repo, make_bundle, make_zip, sha, sh


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.ids = make_repo(os.path.join(self.d, "r"), tag="cand-1")
        self.bundle = make_bundle(os.path.join(self.d, "r"), os.path.join(self.d, "x.bundle"))
        self.exp = [{"tag": "cand-1", "commit": self.ids["commit"], "tree": self.ids["tree"], "source": "test"}]
        self.cls = {"class": "VERIFIED", "why": "test"}

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def pkg(self, sidecar_sha=None, extra=None):
        side = ("%s  x.bundle\n" % (sidecar_sha or sha(self.bundle))).encode()
        members = {"x.bundle": self.bundle, "x.bundle.sha256": side}
        members.update(extra or {})
        return make_zip(os.path.join(self.d, "p%d.zip" % len(os.listdir(self.d))), members)

    def test_verified_package_becomes_eligible(self):
        r = run_intake(self.pkg(), self.d, expectations=self.exp, classification=self.cls, register=True)
        self.assertIsNone(r["stoppedAt"], r)
        self.assertEqual(r["stagesPassed"][-1], "ELIGIBLE_FOR_ONBOARDING")
        self.assertEqual(r["hashState"], "VERIFIED_AGAINST_ANCHOR")

    def test_checksum_mismatch_stops_at_hash(self):
        r = run_intake(self.pkg(sidecar_sha="0" * 64), self.d, expectations=self.exp, classification=self.cls, register=True)
        self.assertEqual(r["stoppedAt"], "HASH_VERIFIED")
        self.assertTrue(any("MISMATCH" in p for p in r["problems"]))

    def test_unanchored_bundle_is_not_eligible(self):
        z = make_zip(os.path.join(self.d, "u.zip"), {"x.bundle": self.bundle})
        r = run_intake(z, self.d, expectations=self.exp, classification=self.cls, register=True)
        self.assertEqual(r["hashState"], "RECORDED_UNANCHORED")
        self.assertEqual(r["stoppedAt"], "ELIGIBLE_FOR_ONBOARDING")
        self.assertIn("no independent checksum anchor", r["eligibilityBlockers"])

    def test_external_anchor_counts_and_must_match(self):
        z = make_zip(os.path.join(self.d, "u.zip"), {"x.bundle": self.bundle})
        ok = run_intake(z, self.d, anchors={sha(self.bundle): sha(self.bundle)}, expectations=self.exp,
                        classification=self.cls, register=True)
        self.assertIsNone(ok["stoppedAt"])
        by_name = run_intake(z, self.d, anchors={"x.bundle": sha(self.bundle)}, expectations=self.exp,
                             classification=self.cls, register=True)
        self.assertEqual(by_name["hashState"], "RECORDED_UNANCHORED")       # a NAME anchors nothing (FR-T1-020)

    def test_identity_claim_mismatch_stops(self):
        wrong = [dict(self.exp[0], tree="a" * 40)]
        r = run_intake(self.pkg(), self.d, expectations=wrong, classification=self.cls, register=True)
        self.assertEqual(r["stoppedAt"], "IDENTITY_VERIFIED")

    def test_claimed_ref_absent_stops(self):
        r = run_intake(self.pkg(), self.d, expectations=[{"tag": "nope", "commit": self.ids["commit"]}],
                       classification=self.cls, register=True)
        self.assertEqual(r["stoppedAt"], "IDENTITY_VERIFIED")

    def test_corrupt_bundle_fails_structure(self):
        bad = os.path.join(self.d, "x.bundle")
        with open(bad, "r+b") as f:
            f.seek(-40, 2)
            f.write(b"\0" * 40)
        r = run_intake(self.pkg(), self.d, expectations=self.exp, classification=self.cls, register=True)
        self.assertIn(r["stoppedAt"], ("STRUCTURE_VERIFIED", "IDENTITY_VERIFIED"))

    def test_path_traversal_member_refused(self):
        self.assertTrue(unsafe_member("../../etc/passwd"))
        self.assertTrue(unsafe_member("/abs"))
        z = make_zip(os.path.join(self.d, "t.zip"), {"../evil.txt": b"x"})
        rec = inspect_zip(z, self.d)
        self.assertIn("../evil.txt", rec["unsafeMembers"])
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.d), "evil.txt")))
        r = run_intake(z, self.d, classification=self.cls, register=True)
        self.assertEqual(r["stoppedAt"], "STRUCTURE_VERIFIED")

    def test_unknown_format_is_not_guessed(self):
        p = os.path.join(self.d, "f.bin")
        with open(p, "wb") as f:
            f.write(b"hello world, not an archive")
        r = run_intake(p, self.d, classification=self.cls, register=True)
        self.assertEqual(r["stoppedAt"], "STRUCTURE_VERIFIED")

    def test_unclassified_artifact_stops_before_classification(self):
        r = run_intake(self.pkg(), self.d, expectations=self.exp)
        self.assertEqual(r["stoppedAt"], "CLASSIFIED")

    def test_duplicate_and_track2_classes_never_onboard(self):
        for cls in ("DUPLICATE", "HISTORICAL", "TRACK2_REFERENCE"):
            r = run_intake(self.pkg(), self.d, expectations=self.exp, classification={"class": cls}, register=True)
            self.assertEqual(r["stoppedAt"], "ELIGIBLE_FOR_ONBOARDING", cls)

    def test_duplicate_claim_is_hash_checked(self):
        inner = self.pkg()
        wrapper = make_zip(os.path.join(self.d, "w.zip"), {"inner.zip": inner})
        r = run_intake(wrapper, self.d, classification={"class": "DUPLICATE"}, register=True)
        self.assertTrue(confirm_duplicate(r, sha(inner)))
        self.assertFalse(confirm_duplicate(r, "e" * 64))

    def test_external_anchor_files_match_by_content_not_name(self):
        from empire.intake import read_anchor_file, match_anchors
        pkg = self.pkg()
        af = os.path.join(self.d, "a.sha256")
        with open(af, "w") as f:
            f.write("%s  SomeOtherName.zip\n%s  ghost.zip\nnot a checksum line\n" % (sha(pkg), "c" * 64))
        rec = read_anchor_file(af)
        self.assertEqual(len(rec["claims"]), 2)
        out, unmatched = match_anchors([rec], {"upload.zip": sha(pkg)})
        self.assertEqual(out[0]["matchedUploads"], ["upload.zip"])
        self.assertFalse(out[0]["nameMatches"])
        self.assertEqual([u["name"] for u in unmatched], ["ghost.zip"])

    def test_a_container_checksum_is_catalogued_not_bundle_authentication(self):
        # FR-T1-038: a checksum of a ZIP proves the ZIP; a bundle inside is authenticated only by its OWN recorded hash
        z = make_zip(os.path.join(self.d, "v31.zip"), {"x.bundle": self.bundle})          # no inner sidecar
        self.assertEqual(run_intake(z, self.d, classification=self.cls, register=True)["hashState"], "RECORDED_UNANCHORED")
        r = run_intake(z, self.d, anchors={sha(z): sha(z)}, expectations=self.exp, classification=self.cls, register=True)
        self.assertEqual(r["hashState"], "CONTAINER_ANCHORED")
        self.assertEqual(r["inspection"]["nested"]["x.bundle"]["anchorBasis"], "CONTAINER")
        self.assertIn("FR-T1-038", " ".join(r.get("eligibilityBlockers", [])))
        own = run_intake(z, self.d, anchors={sha(self.bundle): sha(self.bundle)}, expectations=self.exp,
                         classification=self.cls, register=True)
        self.assertEqual(own["hashState"], "VERIFIED_AGAINST_ANCHOR")                   # the bundle's own hash
        self.assertEqual(own["inspection"]["nested"]["x.bundle"]["anchorBasis"], "OWN_HASH")
        estate = make_zip(os.path.join(self.d, "estate.zip"), {"v31.zip": z, "v31.zip.sha256": ("%s  v31.zip\n" % sha(z)).encode()})
        self.assertEqual(run_intake(estate, self.d, classification=self.cls, register=True)["hashState"], "CONTAINER_ANCHORED")
        other = make_zip(os.path.join(self.d, "o.zip"), {"x.bundle": self.bundle, "pad.txt": b"1"})
        self.assertEqual(run_intake(other, self.d, anchors={sha(z): sha(z)}, classification=self.cls,
                                    register=True)["hashState"], "RECORDED_UNANCHORED")    # an anchor for OTHER bytes

    def test_renamed_bundle_is_still_anchored_by_its_bytes(self):
        renamed = os.path.join(self.d, "renamed (1).bundle")
        shutil.copy(self.bundle, renamed)
        side = ("%s  x.bundle\n" % sha(self.bundle)).encode()        # the sidecar names the ORIGINAL file name
        z = make_zip(os.path.join(self.d, "r.zip"), {"renamed (1).bundle": renamed, "x.bundle.sha256": side})
        r = run_intake(z, self.d, expectations=self.exp, classification=self.cls, register=True)
        self.assertEqual(r["hashState"], "VERIFIED_AGAINST_ANCHOR")

    def test_documents_and_media_are_indexed_not_trusted(self):
        z = self.pkg(extra={"docs/WORK-BIBLE.md": b"# rules", "art/captain.png": b"\x89PNG", "misc.bin": b"x"})
        r = run_intake(z, self.d, expectations=self.exp, classification=self.cls, register=True)
        kinds = {d["name"]: d["kind"] for d in r["inspection"]["documents"]}
        self.assertEqual(kinds, {"docs/WORK-BIBLE.md": "DOCUMENT", "art/captain.png": "MEDIA", "misc.bin": "OTHER"})

    def test_archive_bomb_limits_refuse(self):
        import empire.intake as I
        old = I.MAX_MEMBERS
        try:
            I.MAX_MEMBERS = 1
            z = self.pkg()
            r = run_intake(z, self.d, classification=self.cls, register=True)
            self.assertEqual(r["stoppedAt"], "STRUCTURE_VERIFIED")
            self.assertIn("members", r["problems"][0])
        finally:
            I.MAX_MEMBERS = old

    def test_deep_nesting_is_followed(self):
        inner = self.pkg()
        for i in range(4):
            inner = make_zip(os.path.join(self.d, "n%d.zip" % i), {"level%d.zip" % i: inner})
        r = run_intake(inner, self.d, expectations=self.exp, classification=self.cls, register=True)
        self.assertEqual(r["hashState"], "VERIFIED_AGAINST_ANCHOR")
        self.assertEqual(r["identityConfirmed"][0]["commit"], self.ids["commit"])

    def test_checksum_files_from_macos_windows_and_powershell(self):
        from empire.intake import read_anchor_file
        h = sha(self.bundle)
        spaced = " ".join(h[i:i + 2] for i in range(0, 64, 2))
        for text in ("%s  x.bundle\n" % h,                                        # shasum -a 256 / sha256sum
                     "%s *x.bundle\n" % h.upper(),                                # binary-mode marker, upper case
                     "SHA256 hash of x.bundle:\n%s\nCertUtil: -hashfile command completed successfully.\n" % h.upper(),
                     "SHA256 hash of x.bundle:\n%s\nCertUtil: -hashfile command completed successfully.\n" % spaced,
                     "\nAlgorithm       Hash      Path\n---------       ----      ----\nSHA256          %s       C:\\x.bundle\n" % h.upper(),
                     "%s\n" % h.upper()):
            p = os.path.join(self.d, "h.sha256")
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual([c["sha256"] for c in read_anchor_file(p)["claims"]], [h], text)
        with open(p, "w", encoding="utf-16") as f:                                 # PowerShell 5: UTF-16 with BOM
            f.write("\r\nAlgorithm       Hash      Path\r\n---------       ----      ----\r\nSHA256          %s       C:\\x.bundle\r\n" % h.upper())
        self.assertEqual([c["sha256"] for c in read_anchor_file(p)["claims"]], [h])

    def test_bundle_description_is_complete(self):
        r = run_intake(self.pkg(), self.d, expectations=self.exp, classification=self.cls, register=True)
        b = r["inspection"]["nested"]["x.bundle"]
        self.assertIn("refs/tags/cand-1", b["heads"])
        t = b["tags"]["cand-1"]
        self.assertTrue(t["tagObject"] and t["taggerDate"])
        sh(os.path.join(self.d, "r"), "git", "tag", "light")                        # a lightweight tag has no tag object
        light = make_bundle(os.path.join(self.d, "r"), os.path.join(self.d, "l.bundle"))
        lt = run_intake(light, self.d)["inspection"]["tags"]["light"]
        self.assertEqual(lt["objectType"], "commit")
        self.assertNotIn("tagObject", lt)

    def test_member_size_and_ratio_limits_refuse(self):
        import empire.intake as I
        old = (I.MAX_MEMBER_BYTES, I.RATIO_MIN_BYTES)
        try:
            I.MAX_MEMBER_BYTES = 10
            self.assertIn("size/ratio", run_intake(self.pkg(), self.d, classification=self.cls, register=True)["problems"][0])
            I.MAX_MEMBER_BYTES, I.RATIO_MIN_BYTES = old[0], 100
            import zipfile
            z = os.path.join(self.d, "ratio.zip")
            with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("zeros.bin", b"\0" * 200000)                              # compresses far beyond MAX_RATIO
            self.assertIn("size/ratio", run_intake(z, self.d, classification=self.cls, register=True)["problems"][0])
            with zipfile.ZipFile(os.path.join(self.d, "ok.zip"), "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("random.bin", os.urandom(200000))                          # incompressible: fine
            self.assertNotEqual(run_intake(os.path.join(self.d, "ok.zip"), self.d, classification=self.cls,
                                           register=True)["stoppedAt"], "STRUCTURE_VERIFIED")
        finally:
            I.MAX_MEMBER_BYTES, I.RATIO_MIN_BYTES = old

    def test_identity_claims_by_branch(self):
        ok = [{"branch": "main", "commit": self.ids["commit"], "source": "t"}]
        self.assertIsNone(run_intake(self.pkg(), self.d, expectations=ok, classification=self.cls, register=True)["stoppedAt"])
        bad = [{"branch": "main", "commit": "f" * 40, "source": "t"}]
        r = run_intake(self.pkg(), self.d, expectations=bad, classification=self.cls, register=True)
        self.assertEqual(r["stoppedAt"], "IDENTITY_VERIFIED")
        self.assertTrue(r["problems"][0].startswith("main: commit"))
        missing = [{"branch": "nope", "commit": self.ids["commit"]}]
        self.assertIn("claimed ref nope not present",
                      run_intake(self.pkg(), self.d, expectations=missing, classification=self.cls, register=True)["problems"])

    def test_stage_labels_and_notes_say_how_much_was_checked(self):
        r = run_intake(self.pkg(), self.d, expectations=self.exp, classification=self.cls, register=True)
        self.assertIn("HASH_VERIFIED", r["stagesPassed"])
        self.assertIn("IDENTITY_VERIFIED", r["stagesPassed"])
        z = make_zip(os.path.join(self.d, "u2.zip"), {"x.bundle": self.bundle})
        u = run_intake(z, self.d, classification=self.cls, register=True)
        self.assertIn("HASH_RECORDED", u["stagesPassed"])
        self.assertIn("IDENTITY_OBSERVED", u["stagesPassed"])
        self.assertTrue(any("identity is OBSERVED, not confirmed" in n for n in u["notes"]))

    def test_top_level_problems_are_located_at_the_root(self):
        p = os.path.join(self.d, "junk.zip")
        with open(p, "wb") as f:
            f.write(b"PK\x03\x04" + b"\0" * 40)
        self.assertTrue(run_intake(p, self.d, classification=self.cls, register=True)["problems"][0].startswith("/: "))

    def test_mirror_restores_every_ref(self):
        r = run_intake(self.pkg(), self.d, expectations=self.exp, classification=self.cls, register=True)
        b = r["inspection"]["nested"]["x.bundle"]
        self.assertEqual(b["refsMissingAfterRestore"], [])
        self.assertTrue(b["fsck"]["ok"])
        self.assertEqual(b["tags"]["cand-1"]["objectType"], "tag")


if __name__ == "__main__":
    unittest.main()


class CollapseTests(unittest.TestCase):
    """FR-T1-020: duplicates collapse by content hash, not by name."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        make_repo(os.path.join(self.d, "r"), tag="t")
        self.b = make_bundle(os.path.join(self.d, "r"), os.path.join(self.d, "x.bundle"))

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def rec(self, path):
        return run_intake(path, self.d)

    def test_identical_wrapper_contains(self):
        pkg = make_zip(os.path.join(self.d, "pkg.zip"), {"x.bundle": self.b})
        same = os.path.join(self.d, "pkg (1).zip")
        shutil.copy(pkg, same)
        wrap = make_zip(os.path.join(self.d, "files.zip"), {"pkg.zip": pkg, "pkg.zip.sha256": ("%s  pkg.zip\n" % sha(pkg)).encode()})
        more = make_zip(os.path.join(self.d, "estate.zip"), {"pkg.zip": pkg, "notes.md": b"# more"})
        other = make_zip(os.path.join(self.d, "other.zip"), {"y.txt": b"unrelated"})
        recs = {os.path.basename(p): self.rec(p) for p in (pkg, same, wrap, more, other)}
        out = collapse_duplicates(recs)
        self.assertEqual(out["pkg.zip"], {"class": "DUPLICATE", "relation": "IDENTICAL", "canonical": "pkg (1).zip",
                                          "canonicalSha256": sha(pkg)})
        self.assertEqual((out["files.zip"]["relation"], out["files.zip"]["canonical"]), ("WRAPPER", "pkg (1).zip"))
        self.assertEqual(out["estate.zip"], {"relation": "CONTAINS", "contains": ["pkg (1).zip"]})
        self.assertNotIn("other.zip", out)
        self.assertNotIn("pkg (1).zip", out)

    def test_same_name_different_bytes_is_not_a_duplicate(self):
        a = make_zip(os.path.join(self.d, "a", "same.zip") if os.makedirs(os.path.join(self.d, "a")) is None else "", {"f": b"1"})
        b = make_zip(os.path.join(self.d, "b.zip"), {"f": b"2"})
        out = collapse_duplicates({"same.zip": self.rec(a), "same (1).zip": self.rec(b)})
        self.assertEqual(out, {})

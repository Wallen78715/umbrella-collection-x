"""Tar archives and nested estates (the real Master Archive delivery, 2026-09-25): synthetic cases."""
import io
import os
import shutil
import tarfile
import tempfile
import unittest
import zipfile

import empire.intake as I
from empire.intake import run_intake, inspect
from tests.helpers import make_repo, make_bundle, sha


def add(tf, name, data, kind=tarfile.REGTYPE, linkname=""):
    ti = tarfile.TarInfo(name)
    ti.type, ti.linkname, ti.size = kind, linkname, len(data) if kind == tarfile.REGTYPE else 0
    tf.addfile(ti, io.BytesIO(data) if kind == tarfile.REGTYPE else None)


class TarIntakeTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.ids = make_repo(os.path.join(self.d, "r"), tag="cand-1")
        self.bundle = make_bundle(os.path.join(self.d, "r"), os.path.join(self.d, "x.bundle"))
        with open(self.bundle, "rb") as f:
            self.bb = f.read()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def tar(self, name, members, mode="w:gz"):
        p = os.path.join(self.d, name)
        with tarfile.open(p, mode) as tf:
            for m in members:
                add(tf, *m)
        return p

    def test_tar_with_bundle_and_sidecar_is_inspected_and_anchored(self):
        p = self.tar("pkg.tar.gz", [("pkg/x.bundle", self.bb), ("pkg/x.bundle.sha256", ("%s  x.bundle\n" % sha(self.bundle)).encode()),
                                    ("pkg/README.md", b"# hi")])
        r = run_intake(p, self.d, classification={"class": "VERIFIED"}, register=True)
        self.assertEqual(r["inspection"]["kind"], "TAR")
        self.assertEqual(r["inspection"]["nested"]["pkg/x.bundle"]["kind"], "GIT_BUNDLE")
        self.assertEqual(r["hashState"], "VERIFIED_AGAINST_ANCHOR")
        self.assertEqual([d["name"] for d in r["inspection"]["documents"]], ["pkg/README.md"])

    def test_bzip2_xz_and_plain_tars_are_recognised_by_content(self):
        for mode, name in (("w:bz2", "a.tar.bz2"), ("w:xz", "a.tar.xz"), ("w", "a.data")):
            self.assertEqual(inspect(self.tar(name, [("f.txt", b"x")], mode), self.d)["kind"], "TAR", name)

    def test_unsafe_duplicate_and_special_members(self):
        bad = inspect(self.tar("bad.tar.gz", [("../escape.txt", b"x")]), self.d)
        self.assertIn("unsafe member paths", bad["structureError"])
        dup = inspect(self.tar("dup.tar.gz", [("a.txt", b"1"), ("a.txt", b"2")]), self.d)
        self.assertIn("duplicate member name", dup["structureError"])
        ln = inspect(self.tar("ln.tar.gz", [("a.txt", b"1"), ("evil", b"", tarfile.SYMTYPE, "/etc/passwd")]), self.d)
        self.assertEqual(ln["specialMembers"], ["evil"])                      # recorded, never followed
        self.assertNotIn("structureError", ln)

    def test_compression_bombs_are_refused_while_streaming(self):
        old = I.RATIO_MIN_BYTES
        try:
            I.RATIO_MIN_BYTES = 1000
            r = inspect(self.tar("bomb.tar.gz", [("zeros.bin", b"\0" * 3_000_000)]), self.d)
            self.assertIn("size/ratio", r["structureError"])
        finally:
            I.RATIO_MIN_BYTES = old

    def test_corrupt_tar_is_refused_not_crashed(self):
        p = self.tar("c.tar.gz", [("a.txt", b"x" * 5000)])
        with open(p, "r+b") as f:
            f.seek(20)
            f.write(b"\0" * 30)
        self.assertIn("structureError", inspect(p, self.d))

    def test_a_tar_inside_a_zip_is_reached(self):
        t = self.tar("inner.tar.gz", [("x.bundle", self.bb)])
        z = os.path.join(self.d, "outer.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.write(t, "inner.tar.gz")
        r = inspect(z, self.d)
        self.assertEqual(r["nested"]["inner.tar.gz"]["kind"], "TAR")
        self.assertEqual(r["nested"]["inner.tar.gz"]["nested"]["x.bundle"]["kind"], "GIT_BUNDLE")

    def test_a_manifest_naming_absent_files_is_a_finding_but_a_mismatch_still_fails(self):
        z = os.path.join(self.d, "pkg.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("x.bundle", self.bb)
            zf.writestr("x.bundle.sha256", "%s  x.bundle\n" % sha(self.bundle))
            zf.writestr("evidence/session.sha256", "%s  delivered-elsewhere.pdf\n" % ("a" * 64))
        r = run_intake(z, self.d, classification={"class": "VERIFIED"}, register=True)
        self.assertEqual(r["hashState"], "VERIFIED_AGAINST_ANCHOR")
        self.assertEqual(r["inspection"]["absentReferences"][0]["names"], "delivered-elsewhere.pdf")
        bad = os.path.join(self.d, "bad.zip")
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("x.bundle", self.bb)
            zf.writestr("x.bundle.sha256", "%s  x.bundle\n" % ("b" * 64))            # claims different bytes
        rb = run_intake(bad, self.d, classification={"class": "VERIFIED"}, register=True)
        self.assertNotEqual(rb.get("hashState"), "VERIFIED_AGAINST_ANCHOR")
        self.assertTrue(any(p.startswith("CHECKSUM MISMATCH") for p in rb["problems"]))    # a mismatch still stops

    def test_sha256sums_lists_anchor_what_they_cover(self):
        z = os.path.join(self.d, "estate.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("x.bundle", self.bb)
            zf.writestr("SHA256SUMS.txt", "%s  ./x.bundle\n" % sha(self.bundle))
        r = run_intake(z, self.d, classification={"class": "VERIFIED"}, register=True)
        self.assertEqual(r["hashState"], "VERIFIED_AGAINST_ANCHOR")
        self.assertTrue(any(s["sidecar"] == "SHA256SUMS.txt" and s["ok"] for s in r["inspection"]["sidecars"]))


if __name__ == "__main__":
    unittest.main()

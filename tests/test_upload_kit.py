"""founder-kit/prepare_upload.py round trip and intake-side reassembly by content."""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest

from empire.intake import reassemble, sha256_file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("kit", os.path.join(ROOT, "founder-kit", "prepare_upload.py"))
kit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kit)


class UploadKitTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.src = os.path.join(self.d, "ARCHIVE.zip")
        with open(self.src, "wb") as f:
            f.write(os.urandom(3 * 1024 * 1024 + 123))
        self.out = os.path.join(self.d, "ready")
        os.makedirs(self.out)
        kit.prepare(self.src, self.out, 1024 * 1024)
        with open(os.path.join(self.out, "ARCHIVE.zip.parts.json")) as f:
            self.m = json.load(f)
        self.avail = {sha256_file(os.path.join(self.out, p["file"])): os.path.join(self.out, p["file"]) for p in self.m["parts"]}

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_round_trip_is_byte_exact_and_anchored(self):
        self.assertEqual(len(self.m["parts"]), 4)
        r = reassemble(self.m, self.avail, os.path.join(self.d, "rebuilt"))
        self.assertEqual(r["state"], "REASSEMBLED")
        self.assertEqual(sha256_file(r["path"]), sha256_file(self.src))
        with open(os.path.join(self.out, "ARCHIVE.zip.sha256")) as f:
            self.assertTrue(f.read().startswith(sha256_file(self.src)))

    def test_renamed_parts_still_match_by_content(self):
        renamed = {}
        for i, (h, p) in enumerate(sorted(self.avail.items())):
            q = os.path.join(self.d, "download (%d)" % i)
            shutil.copy(p, q)
            renamed[h] = q
        self.assertEqual(reassemble(self.m, renamed, os.path.join(self.d, "r2"))["state"], "REASSEMBLED")

    def test_missing_tampered_or_lying_manifest_produces_nothing(self):
        few = dict(list(self.avail.items())[:2])
        self.assertEqual(reassemble(self.m, few, os.path.join(self.d, "a"))["state"], "PARTS_INCOMPLETE")
        bad = dict(self.m, sha256="0" * 64)
        r = reassemble(bad, self.avail, os.path.join(self.d, "b"))
        self.assertEqual(r["state"], "WHOLE_MISMATCH")
        self.assertFalse(os.path.exists(os.path.join(self.d, "b")))
        p0 = self.m["parts"][0]
        swapped = dict(self.avail)
        with open(os.path.join(self.d, "evil"), "wb") as f:
            f.write(b"x" * p0["size"])
        swapped[p0["sha256"]] = os.path.join(self.d, "evil")       # a file claiming to be part 1
        self.assertEqual(reassemble(self.m, swapped, os.path.join(self.d, "c"))["state"], "PART_MISMATCH")
        self.assertEqual(reassemble({"format": "other"}, self.avail, os.path.join(self.d, "e"))["state"], "MANIFEST_INVALID")

    def test_small_files_are_not_split(self):
        small = os.path.join(self.d, "small.zip")
        with open(small, "wb") as f:
            f.write(b"tiny")
        files = kit.prepare(small, self.out, 1024 * 1024)
        self.assertEqual(files, ["small.zip", "small.zip.sha256"])


if __name__ == "__main__":
    unittest.main()

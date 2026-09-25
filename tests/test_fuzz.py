"""HARDENING (FR-T1-033): deterministic fuzzing of every surface that takes untrusted input.
Invariants: nothing crashes with anything but its own refusal type, and nothing becomes trusted from garbage."""
import json
import os
import random
import shutil
import tempfile
import unittest

from empire.intake import run_intake, read_anchor_file, reassemble, sha256_file
from empire.package_spec import validate
from empire import universe as U
from empire.assets import check_translation, rights_state, classify_asset
from tests.helpers import make_repo, make_bundle, make_zip, sha

HEX = "0123456789abcdef"


def junk(rng, depth=0):
    """A random JSON-ish value."""
    k = rng.randrange(9 if depth < 3 else 5)
    makers = [lambda: None, lambda: True, lambda: rng.randrange(-5, 10 ** 6), lambda: rng.random(),
              lambda: "".join(rng.choice("aZ09 ./:\\\u00e9\u202e\x00") for _ in range(rng.randrange(12))),
              lambda: "".join(rng.choice(HEX) for _ in range(64)),
              lambda: [junk(rng, depth + 1) for _ in range(rng.randrange(4))],
              lambda: {rng.choice(["commit", "tree", "sha256", "file", "parts", "name", "format", "x"]): junk(rng, depth + 1)
                       for _ in range(rng.randrange(5))},
              lambda: "track1-parts/1"]
    return makers[k]()          # lazily: building every branch eagerly recursed forever (first harness bug)


class FuzzTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.rng = random.Random(20260925)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_byte_flipped_packages_never_crash_and_never_verify_changed_bytes(self):
        make_repo(os.path.join(self.d, "r"), tag="t")
        b = make_bundle(os.path.join(self.d, "r"), os.path.join(self.d, "x.bundle"))
        pkg = make_zip(os.path.join(self.d, "p.zip"), {"x.bundle": b, "x.bundle.sha256": ("%s  x.bundle\n" % sha(b)).encode()})
        with open(pkg, "rb") as f:
            good = f.read()
        for i in range(120):
            data = bytearray(good)
            for _ in range(self.rng.randrange(1, 4)):
                data[self.rng.randrange(len(data))] ^= 1 << self.rng.randrange(8)
            p = os.path.join(self.d, "f%d.zip" % i)
            with open(p, "wb") as f:
                f.write(bytes(data))
            r = run_intake(p, self.d, classification={"class": "VERIFIED"}, register=True)       # must not raise
            if r.get("hashState") == "VERIFIED_AGAINST_ANCHOR":
                bundles = [x for x in r["inspection"].get("nested", {}).values() if x.get("kind") == "GIT_BUNDLE"]
                self.assertTrue(all(x["sha256"] == sha(b) for x in bundles), i)     # verified only if bytes are intact
            os.remove(p)

    def test_hostile_zip_headers_are_refused_not_crashed(self):
        import struct
        import zipfile
        cases = {}
        for name, patcher in (("version", lambda b, i: struct.pack_into("<H", b, i + 6, 148)),
                              ("encrypted", lambda b, i: (b.__setitem__(6, b[6] | 1), b.__setitem__(i + 8, b[i + 8] | 1))),
                              ("method", lambda b, i: (struct.pack_into("<H", b, 8, 93), struct.pack_into("<H", b, i + 10, 93)))):
            p = os.path.join(self.d, name + ".zip")
            with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("a.txt", b"hello" * 50)
            with open(p, "rb") as f:
                b = bytearray(f.read())
            patcher(b, b.find(b"PK\x01\x02"))
            with open(p, "wb") as f:
                f.write(bytes(b))
            r = run_intake(p, self.d, classification={"class": "VERIFIED"}, register=True)
            cases[name] = (r["stoppedAt"], r["problems"][0] if r["problems"] else "")
        self.assertEqual({v[0] for v in cases.values()}, {"STRUCTURE_VERIFIED"}, cases)
        self.assertIn("not a readable zip", cases["version"][1])
        self.assertIn("is encrypted", cases["encrypted"][1])                   # a named reason, not a generic failure
        self.assertIn("unsupported compression", cases["method"][1])

    def test_duplicate_member_names_are_refused(self):
        import warnings
        import zipfile
        p = os.path.join(self.d, "dup.zip")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("x.bundle", b"one")
                z.writestr("x.bundle", b"two")
        r = run_intake(p, self.d, classification={"class": "VERIFIED"}, register=True)
        self.assertIn("duplicate member names", r["problems"][0])

    def test_no_bundle_and_no_anchor_is_not_verified(self):
        p = make_zip(os.path.join(self.d, "docs.zip"), {"WORK-BIBLE.md": b"# rules"})
        self.assertEqual(run_intake(p, self.d, classification={"class": "VERIFIED"}, register=True)["hashState"], "RECORDED_UNANCHORED")
        self.assertEqual(run_intake(p, self.d, anchors={sha(p): sha(p)}, classification={"class": "VERIFIED"},
                                    register=True)["hashState"], "VERIFIED_AGAINST_ANCHOR")

    def test_random_files_never_crash_or_verify(self):
        for i in range(60):
            p = os.path.join(self.d, "r%d.bin" % i)
            head = self.rng.choice([b"", b"PK\x03\x04", b"# v2 git bundle\n", b"PK\x05\x06"])
            with open(p, "wb") as f:
                f.write(head + os.urandom(self.rng.randrange(0, 3000)))
            r = run_intake(p, self.d, classification={"class": "VERIFIED"}, register=True)
            self.assertNotEqual(r.get("hashState"), "VERIFIED_AGAINST_ANCHOR", i)

    def test_checksum_files_yield_only_wellformed_claims(self):
        for i in range(200):
            p = os.path.join(self.d, "a.sha256")
            raw = self.rng.choice([os.urandom(self.rng.randrange(200)),
                                   ("".join(self.rng.choice(HEX + "G \n*") for _ in range(self.rng.randrange(300)))).encode(),
                                   b"\xff\xfe" + os.urandom(self.rng.randrange(100))])
            with open(p, "wb") as f:
                f.write(raw)
            for c in read_anchor_file(p)["claims"]:
                self.assertRegex(c["sha256"], r"^[0-9a-f]{64}$")

    def test_part_manifests_never_crash_or_fake_a_rebuild(self):
        part = os.path.join(self.d, "part")
        with open(part, "wb") as f:
            f.write(b"abc")
        avail = {sha256_file(part): part}
        for i in range(300):
            m = junk(self.rng)
            if isinstance(m, dict) and self.rng.random() < 0.5:
                m.update(format="track1-parts/1", sha256="".join(self.rng.choice(HEX) for _ in range(64)),
                         parts=self.rng.choice([[{"file": "p", "sha256": sha256_file(part), "size": 3}], "x", [1, None], []]))
            r = reassemble(m if isinstance(m, dict) else {"parts": m}, avail, os.path.join(self.d, "out%d" % i))
            self.assertNotEqual(r["state"], "REASSEMBLED", m)                      # random wholes never match

    def test_package_validator_never_crashes(self):
        for i in range(400):
            m = junk(self.rng)
            if isinstance(m, dict) and self.rng.random() < 0.5:
                m.update({k: junk(self.rng) for k in ("spec", "track", "candidate", "tests", "mutation", "limitations",
                                                        "reviewState", "exportedApis", "recovery", "builder",
                                                        "compatibilityContract", "migrationNotes", "externalBlockers")})
            self.assertIsInstance(validate(m), list)

    def test_claim_verifier_refuses_garbage_without_crashing(self):
        v = U.ClaimVerifier("C", {"I": b"k"}, {"I": {"a": "u"}}, {("I", "s"): "l"})
        for i in range(400):
            c = junk(self.rng)
            try:
                v.verify(c)
            except U.ContractRefused:
                continue
            self.fail("garbage verified: %r" % (c,))

    def test_text_contracts_never_crash(self):
        for i in range(300):
            a, b = junk(self.rng), junk(self.rng)
            try:
                self.assertIsInstance(check_translation(a, b, "xx"), list)
            except U.ContractRefused:
                pass
            r = rights_state(junk(self.rng) if self.rng.random() < 0.7 else None, junk(self.rng) if self.rng.random() < 0.5 else {})
            self.assertIn(r["state"], ("CLEARED", "NOT_CLEARED", "UNKNOWN"))
            self.assertEqual(classify_asset(junk(self.rng), junk(self.rng), junk(self.rng), [])["class"], "UNKNOWN_PROVENANCE")


if __name__ == "__main__":
    unittest.main()

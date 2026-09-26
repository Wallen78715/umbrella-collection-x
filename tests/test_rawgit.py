"""Raw git repositories carried as plain files inside archives: reconstruction takes only content-addressed parts,
never config or hooks, refuses odd paths, detects corruption, and derives the same bundle bytes every time."""
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from empire import rawgit
from empire.intake import inspect_zip
from tests.helpers import make_repo

MARK = "/tmp/empire-rawgit-hook-ran"


class RawGitTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.repo = os.path.join(self.d, "src")
        self.ids = make_repo(self.repo, {"product.py": "print('frozen')\n"}, tag="freeze-1")
        subprocess.run(["git", "gc", "-q"], cwd=self.repo, check=True)      # packs, like a real carried repository
        g = os.path.join(self.repo, ".git")
        with open(os.path.join(g, "config"), "a") as f:                   # a HOSTILE config and hook
            f.write("[core]\n\tfsmonitor = touch %s\n\thooksPath = hooks\n" % MARK)
        os.makedirs(os.path.join(g, "hooks"), exist_ok=True)
        with open(os.path.join(g, "hooks", "post-checkout"), "w") as f:
            f.write("#!/bin/sh\ntouch %s\n" % MARK)
        os.chmod(os.path.join(g, "hooks", "post-checkout"), 0o755)
        if os.path.exists(MARK):
            os.remove(MARK)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)
        if os.path.exists(MARK):
            os.remove(MARK)

    def carrier(self, extra=None):
        z = os.path.join(self.d, "carrier.zip")
        with zipfile.ZipFile(z, "w") as zf:
            for dp, _, fs in os.walk(os.path.join(self.repo, ".git")):
                for fn in fs:
                    full = os.path.join(dp, fn)
                    zf.write(full, "product/" + os.path.relpath(full, self.repo))
            for name, data in (extra or {}).items():
                zf.writestr(name, data)
        return z

    def test_only_content_addressed_parts_are_wanted(self):
        self.assertTrue(rawgit.wanted("p/.git/HEAD"))
        self.assertTrue(rawgit.wanted("p/.git/refs/tags/freeze-1"))
        self.assertTrue(rawgit.wanted("p/.git/objects/pack/pack-" + "a" * 40 + ".pack"))
        for bad in ("p/.git/config", "p/.git/hooks/post-checkout", "p/.git/info/attributes", "p/.git/index",
                    "p/.git/logs/HEAD", "p/.git/refs/../config", "p/.git/objects/zz/nothex", "p/src/main.py"):
            self.assertFalse(rawgit.wanted(bad), bad)

    def test_a_carried_repository_is_reconstructed_as_a_derived_bundle_without_running_its_config_or_hooks(self):
        wd = os.path.join(self.d, "wd"); os.makedirs(wd)
        rec = inspect_zip(self.carrier(), wd)
        sub = rec["nested"]["product/.git#reconstructed.bundle"]
        self.assertEqual(sub["kind"], "GIT_BUNDLE")
        self.assertEqual(sub["tags"]["freeze-1"]["commit"], self.ids["commit"])
        self.assertEqual(sub["derived"]["fsck"], "OK")
        self.assertEqual(sub["derived"]["carrierSha256"], rec["sha256"])
        self.assertFalse(os.path.exists(MARK))                              # neither the fsmonitor nor the hook ran

    def test_the_derived_bundle_is_the_same_bytes_every_time(self):
        a = inspect_zip(self.carrier(), os.path.join(self.d, "w1") if os.makedirs(os.path.join(self.d, "w1")) is None else "")
        b = inspect_zip(self.carrier(), os.path.join(self.d, "w2") if os.makedirs(os.path.join(self.d, "w2")) is None else "")
        k = "product/.git#reconstructed.bundle"
        self.assertEqual(a["nested"][k]["sha256"], b["nested"][k]["sha256"])

    def test_a_corrupt_carried_object_is_a_finding_not_a_bundle(self):
        pack = next(os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(self.repo, ".git", "objects", "pack"))
                    for f in fs if f.endswith(".pack"))
        with open(pack, "rb") as f:                                            # closed: the runner fails on leaks
            data = bytearray(f.read())
        data[len(data) // 2] ^= 0xFF
        os.chmod(pack, 0o644)
        with open(pack, "wb") as f:
            f.write(bytes(data))
        wd = os.path.join(self.d, "wd"); os.makedirs(wd)
        rec = inspect_zip(self.carrier(), wd)
        self.assertNotIn("product/.git#reconstructed.bundle", rec["nested"])
        self.assertTrue(rec.get("carriedRepositoryFindings"))


if __name__ == "__main__":
    unittest.main()


class RawGitHardeningTests(unittest.TestCase):
    """Added in review after INTEGRITY_EVENT-4: attacking the unreviewed tests found two gaps (M124, M125)."""

    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_a_subtly_malformed_commit_that_bundle_creation_accepts_is_still_refused_by_strict_fsck(self):
        from empire import rawgit
        src = os.path.join(self.d, "src")
        subprocess.run(["git", "init", "-q", src], check=True)
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        tree = subprocess.run(["git", "-C", src, "mktree"], input="", capture_output=True, text=True, check=True).stdout.strip()
        body = "tree %s\nauthor t <t@t> not-a-date +0000\ncommitter t <t@t> 1 +0000\n\nmalformed date\n" % tree
        bad = subprocess.run(["git", "-C", src, "hash-object", "-t", "commit", "--literally", "-w", "--stdin"], input=body,
                             capture_output=True, text=True, check=True, env=env).stdout.strip()
        subprocess.run(["git", "-C", src, "update-ref", "refs/heads/main", bad], check=True)
        parts = {}
        g = os.path.join(src, ".git")
        for dp, _, fs in os.walk(g):
            for f in fs:
                rel = os.path.relpath(os.path.join(dp, f), g).replace(os.sep, "/")
                if rawgit.wanted(".git/" + rel):
                    parts[rel] = os.path.join(dp, f)
        bundle, facts = rawgit.reconstruct(".git", parts, self.d)
        self.assertIsNone(bundle)                                              # refused, not trusted
        self.assertTrue(facts["fsck"].startswith("FAILED"), facts)             # and it was fsck that refused it

    def test_a_rebuilt_repository_is_never_anchored_as_if_it_had_its_own_hash(self):
        from empire.census import _bundle_hash_state
        derived = {"kind": "GIT_BUNDLE", "sha256": "d" * 64, "derived": {"carrierSha256": "c" * 64}}
        carrier = {"sha256": "c" * 64, "nested": {"x/.git#reconstructed.bundle": derived},
                   "sidecars": [{"claimed": "c" * 64, "ok": True}]}
        inp = {"artifacts": {"cyberkidz.zip": {"inspection": carrier, "classification": {"class": "VERIFIED"}}},
               "anchorClaims": set(), "seedAnchors": set()}
        st = _bundle_hash_state(inp, "d" * 64)
        self.assertEqual(st["anchor"], "CARRIER_HASH_VERIFIED")               # the carrier, never the repository itself
        from empire.census import ANCHORED
        self.assertNotIn(st["anchor"], ANCHORED)                               # and it can never admit on its own
        carrier["sidecars"] = []
        self.assertEqual(_bundle_hash_state(inp, "d" * 64)["anchor"], "CONTAINER_ANCHORED")

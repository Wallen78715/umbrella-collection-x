"""COLLECTION-X §015: each drill shows what recovers and what deliberately does not; identity and authority never
regenerate from a backup; a compromised identity is rejected; a stale passport is 'was true, now stale'."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import census, recovery_drills as RD  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)
INP = census.load_inputs(ROOT)


class RecoveryDrills(unittest.TestCase):
    def test_rc01_a_repository_is_restored_from_a_bundle_without_authority_or_keys(self):
        d = tempfile.mkdtemp(prefix="drill-")
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q", d], check=True)
        with open(os.path.join(d, "f"), "w") as f:
            f.write("x")
        subprocess.run(["git", "add", "f"], cwd=d, check=True); subprocess.run(["git", "commit", "-q", "-m", "x"], cwd=d, check=True, env=env)
        with open(os.path.join(d, ".git", "empire-writer-session"), "w") as f:
            f.write("bound")                                                     # authority in the ORIGINAL only
        bundle = os.path.join(d, "r.bundle"); subprocess.run(["git", "bundle", "create", "-q", bundle, "--all"], cwd=d, check=True)
        r = RD.repository_loss(bundle)
        self.assertIn("code", r["restored"])
        self.assertIn("writer authority (binding absent: True)", r["notRestored"])
        with open(bundle, "r+b") as f:                                       # flip a byte inside the pack: always a real corruption
            data = f.read(); at = data.index(b"PACK") + 16
            f.seek(at); f.write(bytes([data[at] ^ 0xFF]))
        self.assertEqual(RD.repository_loss(bundle)["restored"], [])              # a corrupt archive restores nothing

    def test_rc02_lost_evidence_is_absent_not_reinvented(self):
        r = RD.evidence_loss(S)
        self.assertTrue(r["observed"]["stateStillDerives"])
        self.assertTrue(any("RE-RUN" in x for x in r["notRestored"]))

    def test_rc03_a_missing_product_and_a_compromised_identity_leave_nothing_trusted(self):
        m = RD.missing_product(S)
        self.assertEqual((m["observed"]["identity"], m["observed"]["exports"]), ("UNKNOWN", 0))
        c = RD.compromised_identity(INP)
        self.assertEqual(c["observed"]["connectionState"], "NOT_CONFIGURED")
        self.assertTrue(c["observed"]["blockers"])

    def test_rc04_a_stale_passport_is_was_true_now_stale(self):
        r = RD.stale_passport(S)
        self.assertEqual((r["observed"]["epistemic"], r["observed"]["freshness"]), ("WAS_TRUE_NOW_STALE", "STALE"))
        self.assertTrue(all("law" in RD.run_all(S, INP) for _ in [0]))


if __name__ == "__main__":
    unittest.main()

import os
import shutil
import tempfile
import unittest

from empire.resume import choose
from tests.helpers import make_repo, make_bundle, sh, sha


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.r = os.path.join(self.d, "r")
        make_repo(self.r)
        sh(self.r, "git", "branch", "-m", "track1-empire-01")
        sh(self.r, "git", "tag", "-a", "track1-empire-01-candidate-1", "-m", "c1")
        self.b1 = make_bundle(self.r, os.path.join(self.d, "t1.bundle"))

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def advance(self, name):
        sh(self.r, "git", "commit", "-q", "--allow-empty", "-m", name)
        return make_bundle(self.r, os.path.join(self.d, name + ".bundle"))

    def test_newest_by_ancestry_and_stale_flagged(self):
        b2 = self.advance("t2")
        out = choose([(sha(self.b1), self.b1), (sha(b2), b2)], self.d)
        self.assertEqual((out["newest"], out["stale"]), (sha(b2), [sha(self.b1)]))

    def test_renamed_identical_copy_is_the_same_tip(self):
        copy = os.path.join(self.d, "umbrella-empire-track1 (1).bundle")
        shutil.copy(self.b1, copy)
        b2 = self.advance("t2")
        out = choose([(sha(self.b1), self.b1), (sha(b2), b2)], self.d)
        self.assertEqual(out["newest"], sha(b2))

    def test_different_bundles_with_the_same_tip_are_listed_as_copies(self):
        only_branch = os.path.join(self.d, "branch-only.bundle")
        sh(self.r, "git", "bundle", "create", "-q", only_branch, "track1-empire-01")
        self.assertNotEqual(sha(only_branch), sha(self.b1))                        # different bytes, same tip
        out = choose([(sha(self.b1), self.b1), (sha(only_branch), only_branch)], self.d)
        self.assertEqual(out["stale"], [])
        self.assertEqual(len(out["sameTipCopies"]), 1)
        self.assertNotIn(out["newest"], out["sameTipCopies"])

    def test_fork_is_refused(self):
        sh(self.r, "git", "checkout", "-q", "-b", "side")
        sh(self.r, "git", "commit", "-q", "--allow-empty", "-m", "side")
        side_tip = sh(self.r, "git", "rev-parse", "HEAD")
        sh(self.r, "git", "checkout", "-q", "track1-empire-01")
        b2 = self.advance("main2")
        # build a second repository whose track1-empire-01 branch is the side line
        other = os.path.join(self.d, "o")
        sh(self.d, "git", "clone", "-q", self.r, other)
        sh(other, "git", "checkout", "-q", "-B", "track1-empire-01", side_tip)
        bf = make_bundle(other, os.path.join(self.d, "fork.bundle"))
        out = choose([(sha(b2), b2), (sha(bf), bf)], self.d)
        self.assertIsNone(out["newest"])
        self.assertEqual(sorted(out["fork"]), sorted([sha(b2), sha(bf)]))

    def test_intake_classifies_track1_self_by_content_and_never_onboards_it(self):
        from empire.intake import inspect, run_intake
        from empire.resume import self_classification
        renamed = os.path.join(self.d, "some upload (2).bundle")
        shutil.copy(self.b1, renamed)
        cls = self_classification(inspect(renamed, self.d))
        self.assertEqual(cls["class"], "TRACK1_SELF")
        r = run_intake(renamed, self.d, anchors={sha(self.b1): sha(self.b1)}, classification=cls, register=True)
        self.assertEqual(r["stoppedAt"], "ELIGIBLE_FOR_ONBOARDING")
        self.assertTrue(any("never onboarded" in b for b in r["eligibilityBlockers"]))

    def test_not_a_track1_bundle_is_ignored(self):
        o = os.path.join(self.d, "x")
        make_repo(o)
        ob = make_bundle(o, os.path.join(self.d, "x.bundle"))
        self.assertIsNone(choose([(sha(ob), ob)], self.d)["newest"])


if __name__ == "__main__":
    unittest.main()

import unittest

from empire.state import build_state
from empire.track2 import attribute, parse, CAUSES

S = build_state()


class Track2AttributionTests(unittest.TestCase):
    def test_each_cause_needs_its_evidence(self):
        self.assertEqual(attribute("FileNotFoundError: '/home/claude/frozen-systems/whiteboxx'"), "WHITEBOXX_ABSENT_DIRECT")
        self.assertEqual(attribute("umbrella.rpc.WorkerUnavailable: the worker exited"), "WHITEBOXX_ABSENT_WORKER_IMPORT")
        self.assertEqual(attribute("KeyError: 'challenge'"), "WHITEBOXX_ABSENT_SESSION_AUTHORITY")
        self.assertEqual(attribute("No such file: '/mnt/user-data/uploads/MIND-MASTER.bundle'"), "MIND_MASTER_BUNDLE_ABSENT")
        self.assertEqual(attribute("AssertionError: 3 != 4"), "UNATTRIBUTED")      # a real failure is never excused

    def test_parse_counts(self):
        out = ("test_a (m.C.test_a) ... ok\ntest_b (m.C.test_b) ... FAIL\n" + "=" * 70 +
               "\nFAIL: test_b (m.C.test_b)\n" + "-" * 70 + "\nAssertionError: no\n\n" + "-" * 70 +
               "\nRan 2 tests in 0.1s\n\nFAILED (failures=1)\n")
        p = parse(out)
        self.assertEqual((p["ran"], p["passed"], p["attribution"]), (2, 1, {"m.C.test_b": "UNATTRIBUTED"}))

    def test_lane_reports_partial_evidence_and_stays_unadopted(self):
        t = S["track2Intake"]
        self.assertEqual(t["verdict"], "NOT_ADOPTABLE_YET")
        self.assertTrue(t["checks"]["tests"].startswith("PARTIAL_ALL_FAILURES_ATTRIBUTED_TO_MISSING_DEPENDENCIES"))
        self.assertEqual(t["suite"]["ran"], 132)
        self.assertNotIn("UNATTRIBUTED", t["suite"]["causes"])
        self.assertIn("SUBSTITUTE", t["suite"]["dependencies"]["UMBRELLA_MIND_BUNDLE"]["substitute"])
        self.assertIn("not a reproduction of Track 2's gate", t["suite"]["nature"])
        self.assertIn(S["systems"]["UMBRELLA_TRACK2"]["admitted"], (None,))

    def test_track2_findings_are_recorded_for_their_owner(self):
        f = [i for i in S["incidents"] if i["kind"] == "OWNING_SYSTEM_FINDING" and "UMBRELLA_TRACK2" in i["systems"]]
        self.assertEqual(len(f), 2)


if __name__ == "__main__":
    unittest.main()

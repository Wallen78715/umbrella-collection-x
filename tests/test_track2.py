import unittest

from empire.state import build_state
from empire.track2 import attribute, account, CAUSES

S = build_state()


class Track2AttributionTests(unittest.TestCase):
    def test_each_cause_needs_its_evidence(self):
        self.assertEqual(attribute("FileNotFoundError: '/home/claude/frozen-systems/whiteboxx'"), "WHITEBOXX_ABSENT_DIRECT")
        self.assertEqual(attribute("umbrella.rpc.WorkerUnavailable: the worker exited"), "WHITEBOXX_ABSENT_WORKER_IMPORT")
        self.assertEqual(attribute("KeyError: 'challenge'"), "WHITEBOXX_ABSENT_SESSION_AUTHORITY")
        self.assertEqual(attribute("No such file: '/mnt/user-data/uploads/MIND-MASTER.bundle'"), "MIND_MASTER_BUNDLE_ABSENT")
        self.assertEqual(attribute("AssertionError: 3 != 4"), "UNATTRIBUTED")      # a real failure is never excused

    def test_accounting_separates_setup_records_from_tests(self):
        o = {"discovered": 6, "testsRun": 4, "success": ["a", "b"], "skipped": [], "expectedFailure": [],
             "unexpectedSuccess": [], "failures": 1, "errors": 2,
             "records": [{"level": "TEST", "id": "c", "kind": "FAIL"}, {"level": "TEST", "id": "d", "kind": "ERROR"},
                         {"level": "SETUP", "id": "setUpClass (m.K)", "kind": "ERROR"}]}
        a = account(o)
        self.assertEqual((a["passed"], a["testsNotPassing"], a["records"], a["neverStarted"]), (2, 2, 3, 2))
        self.assertEqual(a["recordsByLevel"], {"SETUP": 1, "TEST": 2})
        self.assertTrue(a["identityTestsRun"] and a["identityRecords"])

    def test_one_test_with_several_subtest_failures_counts_once(self):
        o = {"discovered": 2, "testsRun": 2, "success": ["a", "b"], "skipped": [], "expectedFailure": [],
             "unexpectedSuccess": [], "failures": 2, "errors": 0,
             "records": [{"level": "SUBTEST", "id": "b", "kind": "FAIL"}, {"level": "SUBTEST", "id": "b", "kind": "FAIL"}]}
        a = account(o)
        self.assertEqual((a["passed"], a["testsNotPassing"], a["testsWithMoreThanOneRecord"]), (1, 1, {"b": 2}))
        self.assertTrue(a["identityTestsRun"])

    def test_lane_reports_partial_evidence_and_stays_unadopted(self):
        t = S["track2Intake"]
        self.assertEqual(t["verdict"], "VERIFIED_IN_PART / NOT_YET_ADOPTABLE")          # FR-T1-024
        self.assertTrue(t["checks"]["tests"].startswith("PARTIAL_ALL_FAILURES_ATTRIBUTED_TO_MISSING_DEPENDENCIES"))
        a = t["suite"]["accounting"]
        self.assertEqual((a["discovered"], a["neverStarted"], a["testsRun"], a["passed"], a["testsNotPassing"], a["records"]),
                         (188, 0, 188, 187, 1, 1))  # real WHITEBOXX from the Master Archive (was: 56 never started, 76 passed)                                   # FR-T1-023 reconciliation
        self.assertEqual(a["recordsByLevel"], {"TEST": 1})
        self.assertEqual(t["suite"]["causes"], {"MIND_MASTER_SUBSTITUTE_REFUSED": 1})     # Track 2 refuses stand-ins
        self.assertEqual(t["suite"]["dependencies"]["UMBRELLA_WBX_ROOT"]["commit"], "469293d8642844288186b33772b48ec6c1871119")
        self.assertTrue(a["identityTestsRun"] and a["identityRecords"])
        self.assertNotIn("UNATTRIBUTED", t["suite"]["causes"])
        self.assertIn("SUBSTITUTE", t["suite"]["dependencies"]["UMBRELLA_MIND_BUNDLE"]["substitute"])
        self.assertIn("not a reproduction of Track 2's gate", t["suite"]["nature"])
        self.assertIn(S["systems"]["UMBRELLA_TRACK2"]["admitted"], (None,))

    def test_track2_findings_are_recorded_for_their_owner(self):
        f = [i for i in S["incidents"] if i["kind"] == "OWNING_SYSTEM_FINDING" and "UMBRELLA_TRACK2" in i["systems"]]
        self.assertEqual(len(f), 2)


class AttributionPrecisionTests(unittest.TestCase):
    """Found with the real WHITEBOXX supplied (Master Archive): a refused MIND-MASTER substitute was labelled
    'WHITEBOXX absent' because the traceback merely mentioned WHITEBOXX."""

    def test_a_refused_mind_master_substitute_is_named_for_what_it_is(self):
        from empire.track2 import attribute
        block = ("File umbrella/portfolio/registry.py ... whiteboxx manifest loaded ...\nRegistryViolation: bundle sha256 "
                 "94c8ab6f does not match the expected f54f6cbc06aeccb3")
        self.assertEqual(attribute(block), "MIND_MASTER_SUBSTITUTE_REFUSED")

    def test_a_present_dependency_is_never_blamed_as_absent(self):
        from empire.track2 import attribute
        block = "FileNotFoundError: /home/claude/frozen-systems/whiteboxx/backbone"
        self.assertEqual(attribute(block), "WHITEBOXX_ABSENT_DIRECT")
        self.assertEqual(attribute(block, present=("UMBRELLA_WBX_ROOT",)), "UNATTRIBUTED")
        self.assertEqual(attribute("worker exited 1", present=("UMBRELLA_WBX_ROOT",)), "UNATTRIBUTED")
        self.assertEqual(attribute("KeyError: 'challenge'", present=("UMBRELLA_WBX_ROOT",)), "UNATTRIBUTED")


if __name__ == "__main__":
    unittest.main()

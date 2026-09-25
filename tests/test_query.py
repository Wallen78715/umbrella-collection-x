import copy
import unittest

from empire.state import build_state
from empire.query import ask, impact, whatif_disconnect, whatif_upgrade
from empire.guards import accept_evidence, ruling_in_force, readiness_lint
from empire.truth import TruthViolation

S = build_state()


class SearchTests(unittest.TestCase):
    def test_where_is_captain_used(self):
        a = ask(S, "Where is Captain used?")
        self.assertEqual(a["owners"], ["CAPTAIN_MIND"])
        self.assertIn("MIND", a["mayRequestByContract"])
        self.assertIn("LION_BEAT", a["mentionedBy"])          # 'Dance With Captain' is a stated Lion Beat capability

    def test_which_depend_on_mind(self):
        a = ask(S, "Which products depend on MIND?")
        self.assertEqual(a["byContract"], sorted(sid for sid, s in S["systems"].items() if s.get("admitted") and sid != "MIND"))   # every other ADMITTED system, by contract
        self.assertTrue(a["pinnedByTrack2"])

    def test_external_assets_and_assurance(self):
        self.assertIn("LION_BEAT", ask(S, "Which projects need external assets?")["systems"])
        self.assertIn("MIND", ask(S, "What still lacks independent assurance?")["systems"])

    def test_which_share_my_lion(self):
        self.assertEqual(ask(S, "Which systems share My Lion?")["systems"], ["LION_BEAT", "LION_LAND"])

    def test_unknown_question_is_refused_not_guessed(self):
        self.assertEqual(ask(S, "Should we raise prices?")["state"], "UNKNOWN")


class ImpactTests(unittest.TestCase):
    def test_mind_candidate_change_impact(self):
        i = impact(S, {"kind": "CANDIDATE_CHANGED", "system": "MIND"})
        self.assertIn("mind.report", i["capabilities"])
        self.assertEqual(i["requestersToRepin"], sorted(sid for sid, s in S["systems"].items() if s.get("admitted") and sid != "MIND"))
        self.assertEqual(i["externalPins"], ["UMBRELLA_TRACK2"])
        self.assertIn("EXP-CW-01", i["labExperiments"])
        self.assertIn("empire/census.py", i["files"])

    def test_ruling_change_impact(self):
        i = impact(S, {"kind": "RULING_CHANGED", "ruling": "FR-T1-006"})
        self.assertEqual(i["systems"], ["LION_BEAT"])
        self.assertIn("data/founder/rulings.json", i["files"])
        self.assertEqual(impact(S, {"kind": "RULING_CHANGED", "ruling": "FR-NOPE"})["state"], "UNKNOWN")


class WhatIfTests(unittest.TestCase):
    def test_disconnect_mind_is_isolated_and_labelled(self):
        w = whatif_disconnect(S, "MIND")
        self.assertEqual(w["label"], "SIMULATION")
        self.assertTrue(w["otherSystemsRecordsUnchanged"])
        self.assertTrue(any(e.startswith("CAPTAIN_MIND -> mind.") for e in w["lostContractEdges"]))
        self.assertEqual(w["gainedContractEdges"], [])

    def test_whatif_never_mutates_the_twin(self):
        before = copy.deepcopy(S)
        for sid in S["systems"]:
            whatif_disconnect(S, sid)
        self.assertEqual(before, S)

    def test_every_single_disconnect_is_isolated(self):
        for sid in S["systems"]:
            self.assertTrue(whatif_disconnect(S, sid)["otherSystemsRecordsUnchanged"], sid)

    def test_upgrade_simulation_uses_the_policy(self):
        w = whatif_upgrade(S, "MIND", "1.5.0")
        self.assertEqual(w["empireCallersAt1.4.0"], "ACCEPTED")
        self.assertEqual(w["track2PinnedCallerAt1.3.0"], "ACCEPTED")
        w = whatif_upgrade(S, "MIND", "2.0.0")
        self.assertEqual((w["empireCallersAt1.4.0"], w["track2PinnedCallerAt1.3.0"]), ("REFUSED", "REFUSED"))


class GuardTests(unittest.TestCase):
    def test_evidence_is_refused_until_the_producer_is_admitted(self):
        # H20: WHITEBOXX now has a registered candidate, but a candidate is not trust (passport before trust)
        with self.assertRaises(TruthViolation) as cm:
            accept_evidence({"producer": "WHITEBOXX", "state": "VERIFIED_EVIDENCE", "coveredScope": ["a"],
                             "assertedScope": ["a"], "provenance": "x"}, S["systems"])
        self.assertIn("PRODUCER_NOT_ADMITTED", str(cm.exception))
        with self.assertRaises(TruthViolation) as cm:
            accept_evidence({"producer": "LION_PAWS", "state": "OBSERVED", "coveredScope": ["a"],
                             "assertedScope": ["a"], "provenance": "x"}, S["systems"])
        self.assertIn("PRODUCER_ARTIFACT_MISSING", str(cm.exception))

    def test_evidence_scope_cannot_be_widened(self):
        systems = copy.deepcopy(S["systems"])
        systems["WHITEBOXX"]["candidates"] = [{"label": "current"}]           # simulate its arrival AND admission:
        systems["WHITEBOXX"]["admitted"] = "whiteboxx:simulated-admission"      # arrival alone is not trust (H20)
        ok = {"producer": "WHITEBOXX", "state": "VERIFIED_EVIDENCE", "coveredScope": ["bundle-integrity"],
              "assertedScope": ["bundle-integrity"], "provenance": "wbx:1"}
        self.assertTrue(accept_evidence(ok, systems)["accepted"])
        with self.assertRaises(TruthViolation):
            accept_evidence(dict(ok, assertedScope=["bundle-integrity", "product-is-safe"]), systems)
        with self.assertRaises(TruthViolation):
            accept_evidence(dict(ok, provenance=None), systems)

    def test_mind_output_is_never_evidence(self):
        with self.assertRaises(TruthViolation):
            accept_evidence({"producer": "MIND", "state": "VERIFIED_EVIDENCE", "coveredScope": ["x"],
                             "assertedScope": ["x"], "provenance": "m"}, S["systems"])

    def test_old_or_unknown_ruling_cannot_be_revived(self):
        rulings = S["rulings"] + [{"id": "FR-OLD", "status": "SUPERSEDED", "wording": "old"}]
        self.assertEqual(ruling_in_force(rulings, "FR-T1-006")["id"], "FR-T1-006")
        for rid in ("FR-OLD", "FR-INVENTED"):
            with self.assertRaises(TruthViolation):
                ruling_in_force(rulings, rid)

    def test_missing_asset_cannot_be_presented_ready(self):
        self.assertEqual(readiness_lint(S["systems"]), [])
        systems = copy.deepcopy(S["systems"])
        systems["LION_BEAT"]["readiness"]["PRODUCT"] = "READY"
        self.assertTrue(readiness_lint(systems))              # H21: registered but not admitted cannot be READY
        systems = copy.deepcopy(S["systems"])
        systems["LION_PAWS"]["readiness"]["PRODUCT"] = "READY"
        self.assertTrue(readiness_lint(systems))              # and nothing received certainly cannot


if __name__ == "__main__":
    unittest.main()

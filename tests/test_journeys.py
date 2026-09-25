import copy
import unittest

from empire.state import build_state
from empire.journeys import founder_brief, founder_decisions, captain_relay, NO_TECH, STOP_CATEGORIES, mind_synthesis
from empire.truth import TruthViolation, EPISTEMIC, forbid_strengthening, originate
from empire.fabric import GRAPH_EDGES

S = build_state()


class BriefTests(unittest.TestCase):
    def test_brief_answers_every_no_tech_question(self):
        b = founder_brief(S)
        self.assertEqual(list(b["answers"]), list(NO_TECH))
        for q, lines in b["answers"].items():
            self.assertTrue(lines, q)
            for ln in lines:
                self.assertIn(ln["state"], EPISTEMIC)

    def test_brief_does_not_fake_mind_synthesis(self):
        self.assertEqual(founder_brief(S)["mindSynthesis"]["state"], "NOT_AVAILABLE")
        self.assertEqual(founder_brief(S, available={"MIND": True})["mindSynthesis"]["state"], "NOT_AVAILABLE")

    def test_synthesis_unavailable_is_distinct_from_not_implemented(self):
        s = copy.deepcopy(S)
        next(c for c in s["capabilities"] if c["capabilityId"] == "mind.general_reasoning")["state"] = "IMPLEMENTED"
        self.assertEqual(mind_synthesis(s, {})["state"], "UNAVAILABLE")
        self.assertEqual(mind_synthesis(s, {"MIND": True})["state"], "AVAILABLE_BY_CONTRACT")

    def test_money_is_unknown_not_zero(self):
        self.assertEqual(founder_brief(S)["answers"]["WHAT NEEDS MONEY?"][0]["state"], "UNKNOWN")

    def test_nothing_goes_to_market(self):
        self.assertTrue(founder_brief(S)["answers"]["WHAT CAN GO TO MARKET?"][0]["text"].startswith("Nothing"))

    def test_broken_record_degrades_only_itself(self):
        s = copy.deepcopy(S)
        s["truthTable"][0]["commit"] = None          # MIND's row becomes unreadable
        lines = founder_brief(s)["answers"]["WHERE ARE WE?"]
        self.assertIn("RECORD_UNREADABLE", lines[0]["text"])
        self.assertEqual(len(lines), len(S["truthTable"]))
        self.assertTrue(all("RECORD_UNREADABLE" not in ln["text"] for ln in lines[1:]))

    def test_brief_is_labelled_a_snapshot(self):
        self.assertEqual(founder_brief(S)["snapshot"]["kind"], "OFFLINE_SNAPSHOT")


class DecisionTests(unittest.TestCase):
    def test_only_human_authority_items(self):
        ds = founder_decisions(S)
        self.assertTrue(ds)
        for d in ds:
            self.assertIn(d["category"], STOP_CATEGORIES)
            self.assertTrue(d["meanwhile"])

    def test_engineering_trivia_excluded(self):
        text = " ".join(d["question"] for d in founder_decisions(S))
        for trivia in ("hygiene", "duplicate", "ResourceWarning"):
            self.assertNotIn(trivia, text)


class CaptainTests(unittest.TestCase):
    R = {"text": "the scene has a continuity gap", "state": "MODEL_OUTPUT", "provenance": "mind.report@v31c2"}

    def test_captain_cannot_strengthen_mind(self):
        for stronger in ("REPORTED", "OBSERVED", "VERIFIED_EVIDENCE", "FOUNDER_DECISION"):
            with self.assertRaises(TruthViolation):
                captain_relay(self.R, stronger)

    def test_captain_may_weaken_and_says_whose_it_is(self):
        out = captain_relay(self.R, "HYPOTHESIS")
        self.assertTrue(out["say"].startswith("MIND thinks it possible"))
        self.assertEqual(captain_relay(self.R)["say"].split(" ")[:2], ["MIND", "suggests"])

    def test_captain_needs_provenance(self):
        with self.assertRaises(TruthViolation):
            captain_relay(dict(self.R, provenance=None))

    def test_origination_ceilings(self):
        with self.assertRaises(TruthViolation):
            originate("MIND", "VERIFIED_EVIDENCE")
        with self.assertRaises(TruthViolation):
            originate("CAPTAIN_MIND", "FOUNDER_DECISION")
        with self.assertRaises(TruthViolation):
            originate("UNREGISTERED", "UNKNOWN")
        self.assertEqual(originate("FOUNDER", "FOUNDER_DECISION")["state"], "FOUNDER_DECISION")
        with self.assertRaises(TruthViolation):
            forbid_strengthening("UNKNOWN", "OBSERVED")


class GraphTests(unittest.TestCase):
    def test_edge_types_are_in_vocabulary(self):
        for e in S["graph"]["edges"]:
            self.assertIn(e["type"], GRAPH_EDGES)

    def test_missing_systems_never_request(self):
        missing = {sid for sid, s in S["systems"].items() if not s["candidates"]}
        for e in S["graph"]["edges"]:
            if e["type"] == "MAY_REQUEST":
                self.assertNotIn(e["from"], missing)
                self.assertFalse(e["deliverable"])

    def test_every_cross_system_write_is_forbidden(self):
        writes = [e for e in S["graph"]["edges"] if e["type"] == "MAY_NOT_WRITE"]
        self.assertTrue(writes)
        self.assertFalse([e for e in S["graph"]["edges"] if e["type"] == "MAY_WRITE"])


if __name__ == "__main__":
    unittest.main()

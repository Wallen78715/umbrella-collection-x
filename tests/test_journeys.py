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
        self.assertEqual(founder_brief(S)["mindSynthesis"]["state"], "BLOCKED_CAPABILITY_ABSENT")
        self.assertEqual(founder_brief(S, available={"MIND": True})["mindSynthesis"]["state"], "BLOCKED_CAPABILITY_ABSENT")

    def test_synthesis_unavailable_is_distinct_from_not_implemented(self):
        s = copy.deepcopy(S)
        next(c for c in s["capabilities"] if c["capabilityId"] == "mind.portfolio_synthesis")["state"] = "IMPLEMENTED"
        self.assertEqual(mind_synthesis(s, {"MIND": True})["state"], "AWAITING_PASSPORT_PROBE")
        s["gates"]["MIND"]["exported"]["mind.portfolio_synthesis"] = {"kind": "READ"}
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
    def test_answered_questions_leave_the_decision_list(self):
        ds = founder_decisions(S)
        self.assertEqual([d for d in ds if not d["id"].startswith("D-Q-")], [])        # incidents and interpretations: all answered
        self.assertEqual([d["id"] for d in ds if d["id"].startswith("D-Q-")],             # open questions: exactly the unresolved ones
                         ["D-" + q["id"] for q in S["openQuestions"]])
        answered = {i["key"]: i.get("answeredBy") for i in S["incidents"]}
        self.assertEqual(answered["PROSE_MACHINE_DISAGREEMENT:MIND"], "FR-T1-011")
        self.assertEqual(answered["STALE_METADATA:LION_BEAT"], "FR-T1-012")
        self.assertEqual(answered["UNANCHORED_ARTIFACT:MIND"], "FR-T1-014")
        self.assertEqual(answered["PROSE_MACHINE_DISAGREEMENT:CAPTAIN_MIND,MIND"], "FR-T1-015")

    def test_an_interpretation_is_not_a_decision_unless_it_asks(self):
        s = copy.deepcopy(S)
        s["openQuestions"] = []                                                     # isolate the interpretation channel
        s["rulings"].append({"id": "FR-X", "trackOneInterpretation": "some reading", "wording": "w", "status": "CURRENT"})
        self.assertEqual(founder_decisions(s), [])
        s["rulings"][-1]["confirmationQuestion"] = "Did you mean X?"
        self.assertEqual([d["question"] for d in founder_decisions(s)], ["Did you mean X?"])

    def test_unanswered_incident_returns_as_a_decision(self):
        s = copy.deepcopy(S)
        s["rulings"] = [r for r in s["rulings"] if r["id"] != "FR-T1-013"]
        for r in s["rulings"]:
            r.pop("resolvedBy", None)
        for i in s["incidents"]:
            if i["key"] == "STALE_METADATA:LION_BEAT":
                i["needsFounder"], i["kind"] = True, "STALE_METADATA"
        ids = [d["id"] for d in founder_decisions(s)]
        self.assertIn("D-FR-T1-010", ids)
        self.assertTrue(any(x.startswith("D-INC") for x in ids))

    def test_each_incident_gets_its_own_question(self):
        s = copy.deepcopy(S)
        for i in s["incidents"]:
            i["needsFounder"] = i["key"] in ("PROSE_MACHINE_DISAGREEMENT:MIND", "PROSE_MACHINE_DISAGREEMENT:CAPTAIN_MIND,MIND",
                                             "STALE_METADATA:LION_BEAT", "UNANCHORED_ARTIFACT:MIND")
        q = {d["id"]: d for d in founder_decisions(s)}
        by_key = {i["key"]: q["D-" + i["id"]] for i in s["incidents"] if "D-" + i["id"] in q}
        self.assertIn("screenplay", by_key["PROSE_MACHINE_DISAGREEMENT:MIND"]["question"])
        self.assertIn("relay", by_key["PROSE_MACHINE_DISAGREEMENT:CAPTAIN_MIND,MIND"]["question"])
        self.assertEqual(by_key["STALE_METADATA:LION_BEAT"]["category"], "canon")
        u = by_key["UNANCHORED_ARTIFACT:MIND"]
        self.assertIn("6f1a07532165", u["question"])
        self.assertNotIn("Captain", u["question"])                  # no stale claim about what the bundle carries
        self.assertEqual(len({d["question"] for d in by_key.values()}), 4)

    def test_an_unknown_incident_kind_is_asked_about_in_its_own_words(self):
        s = copy.deepcopy(S)
        s["incidents"] = [{"id": "INC-X", "key": "NEW_KIND:LION_LAND", "kind": "NEW_KIND", "systems": ["LION_LAND"],
                           "summary": "Lion Land and Lion Beat disagree about world names", "needsFounder": True}]
        d = founder_decisions(s)[0]
        self.assertIn("Lion Land and Lion Beat disagree", d["question"])

    def test_only_human_authority_items(self):
        s = copy.deepcopy(S)
        for i in s["incidents"]:
            i["needsFounder"] = i["kind"] in ("UNANCHORED_ARTIFACT", "PROSE_MACHINE_DISAGREEMENT", "STALE_METADATA")
        ds = founder_decisions(s)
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

    def test_relay_is_labelled_a_harness_never_captain(self):
        out = captain_relay(self.R)
        self.assertTrue(out["relayedBy"].startswith("SIMULATED / FEDERATION HARNESS"))
        self.assertFalse(out["isCaptain"])
        self.assertFalse([c for c in S["capabilities"] if "relay" in c["capabilityId"]])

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
        owners = {c["capabilityId"]: c["owner"] for c in S["capabilities"]}
        for e in S["graph"]["edges"]:
            if e["type"] == "MAY_REQUEST":
                self.assertNotIn(e["from"], missing)
                owner = owners.get(e["to"])
                if e["deliverable"]:                                 # deliverable ONLY through a connected gate
                    self.assertEqual(S["gates"][owner]["connectionState"], "CONNECTED", e)

    def test_every_cross_system_write_is_forbidden(self):
        writes = [e for e in S["graph"]["edges"] if e["type"] == "MAY_NOT_WRITE"]
        self.assertTrue(writes)
        self.assertFalse([e for e in S["graph"]["edges"] if e["type"] == "MAY_WRITE"])


if __name__ == "__main__":
    unittest.main()

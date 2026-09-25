"""Portfolio search, impact and what-if details (systematic sweep, FR-T1-033)."""
import copy
import unittest

from empire.state import build_state
from empire.query import where_used, depends_on, ask, impact, whatif_disconnect

S = build_state()


class SearchDetailTests(unittest.TestCase):
    def test_owners_match_by_name_or_id_and_mentions_exclude_owners(self):
        self.assertEqual(where_used(S, "captain_mind")["owners"], ["CAPTAIN_MIND"])       # by id
        self.assertEqual(where_used(S, "hollywood zero")["owners"], ["HOLLYWOOD_ZERO"])    # by name
        self.assertEqual(where_used(S, "commander")["owners"], ["CAPTAIN_MIND"])           # in the name only, not the id
        m = where_used(S, "captain")["mentionedBy"]
        self.assertIn("LION_BEAT", m)                                                       # 'Dance With Captain'
        self.assertNotIn("WHITEBOXX", m)                                                    # nothing of it mentions Captain
        w = where_used(S, "lion")
        self.assertTrue({"LION_BEAT", "LION_LAND", "LION_PAWS", "LION_EMPIRE_HQ"} <= set(w["owners"]))
        self.assertFalse(set(w["mentionedBy"]) & set(w["owners"]))

    def test_may_request_lists_only_requesters_of_the_owners_capabilities(self):
        self.assertEqual(where_used(S, "mind")["owners"], ["MIND"])                          # exact name wins over "Captain Mind"
        self.assertEqual(where_used(S, "mind")["mayRequestByContract"], sorted(sid for sid, s in S["systems"].items() if s.get("admitted") and sid != "MIND"))
        self.assertIn("LION_LAND", where_used(S, "mind")["mayRequestByContract"])      # admitted from the Master Archive
        self.assertEqual(where_used(S, "lion beat")["mayRequestByContract"], [])

    def test_dependencies_by_requirement_and_by_pin(self):
        hz = depends_on(S, "HOLLYWOOD_ZERO")
        self.assertEqual(hz["capabilitiesRequiring"], ["mind.hz_exchange"])
        self.assertFalse(hz["pinnedByTrack2"])
        self.assertTrue(depends_on(S, "WHITEBOXX")["pinnedByTrack2"])
        self.assertEqual(depends_on(S, "MIND")["capabilitiesRequiring"], [])

    def test_where_questions_need_the_word_used(self):
        self.assertEqual(ask(S, "Where is Captain?")["state"], "UNKNOWN")


class ImpactDetailTests(unittest.TestCase):
    def test_candidate_change_lists_only_own_incidents_and_assessed_readiness(self):
        i = impact(S, {"kind": "CANDIDATE_CHANGED", "system": "CAPTAIN_MIND"})
        for inc in i["incidents"]:
            self.assertIn("CAPTAIN_MIND", next(x for x in S["incidents"] if x["id"] == inc)["systems"])
        self.assertNotIn("PRODUCT", i["readinessToReassess"])                                # NOT_ASSESSED stays out
        self.assertIn("TECHNOLOGY", i["readinessToReassess"])

    def test_ruling_change_lists_the_decisions_it_affects(self):
        s = copy.deepcopy(S)
        s["rulings"].append({"id": "FR-X", "systems": ["MIND"], "section": "t", "status": "CURRENT", "wording": "w",
                             "trackOneInterpretation": "a reading", "confirmationQuestion": "Did you mean X?"})
        self.assertEqual(impact(s, {"kind": "RULING_CHANGED", "ruling": "FR-X"})["decisionsAffected"], ["D-FR-X"])
        self.assertEqual(impact(S, {"kind": "RULING_CHANGED", "ruling": "FR-T1-006"})["decisionsAffected"], [])


class WhatIfDetailTests(unittest.TestCase):
    def test_disconnecting_mind_reports_the_real_synthesis_route(self):
        w = whatif_disconnect(S, "MIND")
        self.assertEqual(w["mindSynthesis"], "BLOCKED_CAPABILITY_ABSENT")
        self.assertIn("EXP-CW-01", w["labExperimentsAffected"])
        self.assertNotIn("EXP-SU-01", w["labExperimentsAffected"])

    def test_only_contract_request_edges_are_compared(self):
        w = whatif_disconnect(S, "LION_BEAT")
        self.assertEqual((w["lostContractEdges"], w["gainedContractEdges"]), ([], []))
        self.assertTrue(w["otherSystemsRecordsUnchanged"])

    def test_isolation_check_covers_gates_as_well_as_records(self):
        import empire.query as Q
        real = Q.build_gate

        def leaky(system, caps):
            g = real(system, caps)
            if system["systemId"] == "CAPTAIN_MIND":
                g = dict(g, status="TAMPERED")                        # a disconnect that leaks into another gate
            return g
        Q.build_gate = leaky
        try:
            self.assertFalse(whatif_disconnect(S, "MIND")["otherSystemsRecordsUnchanged"])
        finally:
            Q.build_gate = real


if __name__ == "__main__":
    unittest.main()

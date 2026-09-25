import copy
import unittest

from empire.state import build_state
from empire.edgegate import evaluate, compatible, ReplayGuard

S = build_state()
REG, G = S["systems"], S["gates"]
MIND = G["MIND"]


def key(sid, label=None):
    if label is None:
        return REG[sid]["admitted"]
    return next(c["identityKey"] for c in REG[sid]["candidates"] if c["label"] == label)


def req(**kw):
    r = {"requester": {"systemId": "CAPTAIN_MIND", "identityKey": key("CAPTAIN_MIND")}, "capability": "mind.report",
         "apiVersion": "1.4.0", "nonce": "n1"}
    r.update(kw)
    return r


class GateTests(unittest.TestCase):
    def test_contract_accept_is_not_delivery(self):
        v = evaluate(MIND, req(), REG)
        self.assertEqual((v["verdict"], v["deliverable"]), ("ACCEPT_BY_CONTRACT", False))

    def test_spoofed_identity_refused(self):
        v = evaluate(MIND, req(requester={"systemId": "CAPTAIN_MIND", "identityKey": "forged"}), REG)
        self.assertIn("SPOOFED_IDENTITY", v["reasons"])

    def test_stale_candidate_refused(self):
        # the checksum-pending V3.1 may not act for MIND; only the admitted candidate may
        v = evaluate(G["CAPTAIN_MIND"], req(requester={"systemId": "MIND", "identityKey": key("MIND", "current")},
                                            capability="captain_mind.status"), REG)
        self.assertIn("CANDIDATE_NOT_ADMITTED", v["reasons"])
        v = evaluate(G["CAPTAIN_MIND"], req(requester={"systemId": "MIND", "identityKey": key("MIND")},
                                            capability="captain_mind.status"), REG)
        self.assertEqual(v["verdict"], "ACCEPT_BY_CONTRACT")
        self.assertEqual(MIND["identity"]["candidateId"], "mind-d54de94-review-candidate")
        self.assertEqual(MIND["pendingSuccessor"], "mind-v31-closure-candidate-2")

    def test_unadmitted_system_cannot_act(self):
        reg = copy.deepcopy(REG)
        reg["CAPTAIN_MIND"]["admitted"] = None
        self.assertIn("REQUESTER_NOT_ADMITTED", evaluate(MIND, req(), reg)["reasons"])

    def test_unknown_and_missing_requesters_refused(self):
        self.assertIn("UNKNOWN_REQUESTER", evaluate(MIND, req(requester={"systemId": "EVIL"}), REG)["reasons"])
        self.assertIn("REQUESTER_ARTIFACT_MISSING",
                      evaluate(MIND, req(requester={"systemId": "LION_PAWS", "identityKey": None}), REG)["reasons"])
        self.assertIn("REQUESTER_NOT_ADMITTED",                 # a candidate is not an admitted requester
                      evaluate(MIND, req(requester={"systemId": "LION_BEAT", "identityKey": None}), REG)["reasons"])

    def test_track2_is_not_an_empire_participant(self):
        v = evaluate(MIND, req(requester={"systemId": "UMBRELLA_TRACK2", "identityKey": key("UMBRELLA_TRACK2")}), REG)
        self.assertIn("NOT_AN_EMPIRE_PARTICIPANT", v["reasons"])

    def test_cross_system_write_needs_founder_decision(self):
        self.assertIn("WRITE_REQUIRES_FOUNDER_DECISION", evaluate(MIND, req(capability="mind.ingest"), REG)["reasons"])
        d = {"D-1": {"status": "CURRENT", "systems": ["MIND"], "capabilities": ["mind.ingest"]}}
        self.assertEqual(evaluate(MIND, req(capability="mind.ingest", founderDecisionId="D-1"), REG, decisions=d)["verdict"],
                         "ACCEPT_BY_CONTRACT")
        for bad in ({"status": "SUPERSEDED", "systems": ["MIND"], "capabilities": ["mind.ingest"]},
                    {"status": "CURRENT", "systems": ["LION_BEAT"], "capabilities": ["mind.ingest"]},
                    {"status": "CURRENT", "systems": ["MIND"], "capabilities": ["mind.anchor"]}):
            v = evaluate(MIND, req(capability="mind.ingest", founderDecisionId="D-1"), REG, decisions={"D-1": bad})
            self.assertIn("WRITE_REQUIRES_FOUNDER_DECISION", v["reasons"], bad)

    def test_committed_decision_register_authorises_nothing(self):
        self.assertEqual(S["decisions"], {})

    def test_version_policy_fails_closed(self):
        self.assertTrue(compatible("1.3.0", "1.4.0"))
        self.assertTrue(compatible("1.4.9", "1.4.0"))
        for bad in ("1.5.0", "2.0.0", "0.4.0", "1.4", "", None, "v1.4.0"):
            self.assertFalse(compatible(bad, "1.4.0"), bad)
            self.assertIn("VERSION_INCOMPATIBLE", evaluate(MIND, req(apiVersion=bad), REG)["reasons"])

    def test_mind_cannot_be_asked_for_evidence_or_decisions(self):
        for wanted in ("VERIFIED_EVIDENCE", "FOUNDER_DECISION", "OBSERVED"):
            self.assertIn("ABOVE_TRUTH_CEILING", evaluate(MIND, req(wantsTruthState=wanted), REG)["reasons"])
        self.assertIn("UNKNOWN_TRUTH_STATE", evaluate(MIND, req(wantsTruthState="TOTALLY_TRUE"), REG)["reasons"])

    def test_child_data_needs_grant_and_child_class(self):
        self.assertIn("CHILD_DATA_NOT_PERMITTED", evaluate(MIND, req(dataClasses=["CHILD_DATA"]), REG)["reasons"])
        g = copy.deepcopy(G["LION_BEAT"])
        g["exported"] = {"lion_beat.x": {"kind": "READ"}}
        g["identity"] = {"identityKey": "k"}
        grants = {("CAPTAIN_MIND", "LION_BEAT", "CHILD_DATA"): True}
        v = evaluate(g, req(capability="lion_beat.x", dataClasses=["CHILD_DATA"]), REG, grants=grants)
        self.assertNotIn("CHILD_DATA_NOT_PERMITTED", v["reasons"])       # child-class requester + grant + child gate
        v = evaluate(g, req(capability="lion_beat.x", dataClasses=["CHILD_DATA"]), REG)
        self.assertIn("CHILD_DATA_NOT_PERMITTED", v["reasons"])          # same, without the grant
        adult = {"systemId": "MIND", "identityKey": key("MIND")}             # a non-child-facing requester, even granted
        v = evaluate(g, req(requester=adult, capability="lion_beat.x", dataClasses=["CHILD_DATA"]), REG,
                     grants={("MIND", "LION_BEAT", "CHILD_DATA"): True})
        self.assertIn("CHILD_DATA_NOT_PERMITTED", v["reasons"])

    def test_shared_database_request_refused(self):
        self.assertIn("SHARED_DATABASE_FORBIDDEN", evaluate(MIND, req(sharedDatabase=True), REG)["reasons"])

    def test_replay_refused(self):
        rg = ReplayGuard()
        self.assertEqual(evaluate(MIND, req(), REG, replay=rg)["verdict"], "ACCEPT_BY_CONTRACT")
        self.assertIn("REPLAY_OR_MISSING_NONCE", evaluate(MIND, req(), REG, replay=rg)["reasons"])
        self.assertIn("REPLAY_OR_MISSING_NONCE", evaluate(MIND, req(nonce=None), REG, replay=ReplayGuard())["reasons"])

    def test_missing_target_refuses_everything(self):
        v = evaluate(G["WHITEBOXX"], req(capability="whiteboxx.session"), REG)
        self.assertIn("TARGET_ARTIFACT_MISSING", v["reasons"])
        self.assertIn("CAPABILITY_NOT_EXPORTED", v["reasons"])

    def test_passport_before_trust(self):
        from empire.edgegate import build_gate
        sysrec = copy.deepcopy(REG["MIND"])
        self.assertTrue(G["MIND"]["exported"])
        for c in sysrec["candidates"]:
            c.pop("lastProbe", None)
        g = build_gate(sysrec, S["capabilities"])
        self.assertEqual((g["exported"], g["status"]), ({}, "AWAITING_PASSPORT_PROBE"))
        for c in sysrec["candidates"]:
            c["lastProbe"] = {"state": "CONTRACT_VIOLATION", "at": "t"}
        self.assertEqual(build_gate(sysrec, S["capabilities"])["exported"], {})

    def test_delivery_needs_acceptance_and_a_connected_gate(self):
        g = copy.deepcopy(MIND)
        g["connectionState"] = "CONNECTED"                       # hypothetical: no gate is connected today
        self.assertTrue(evaluate(g, req(), REG)["deliverable"])
        self.assertFalse(evaluate(g, req(capability="mind.general_reasoning"), REG)["deliverable"])
        self.assertFalse(evaluate(MIND, req(), REG)["deliverable"])

    def test_gate_lists_every_candidate_that_may_not_act(self):
        self.assertIn(key("MIND", "current"), MIND["notAdmitted"])
        self.assertNotIn(key("MIND"), MIND["notAdmitted"])

    def test_truth_ceilings_per_role(self):
        from empire.edgegate import build_gate
        self.assertEqual(G["MIND"]["truthCeiling"], "MODEL_OUTPUT")
        self.assertEqual(G["CAPTAIN_MIND"]["truthCeiling"], "MODEL_OUTPUT")
        self.assertEqual(G["WHITEBOXX"]["truthCeiling"], "VERIFIED_EVIDENCE")
        self.assertEqual(G["LION_BEAT"]["truthCeiling"], "OBSERVED")

    def test_gate_status_distinguishes_missing_unadmitted_and_awaiting(self):
        self.assertEqual(G["UMBRELLA_TRACK2"]["status"], "NOT_ADMITTED")
        self.assertEqual(G["LION_PAWS"]["status"], "EXPORTS_NOTHING (artifact missing)")
        self.assertEqual(G["LION_BEAT"]["status"], "NOT_ADMITTED")
        self.assertEqual(G["MIND"]["status"], "CONTRACT_ONLY")

    def test_unexported_capability_refused(self):
        self.assertIn("CAPABILITY_NOT_EXPORTED", evaluate(MIND, req(capability="mind.general_reasoning"), REG)["reasons"])


if __name__ == "__main__":
    unittest.main()

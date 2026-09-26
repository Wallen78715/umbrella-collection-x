import json
import os
import unittest

from empire.state import build_state
from empire.truth import CAPABILITY_STATES, READINESS_VALUES
from empire.identity import HEX40

S = build_state()


def cap(cid):
    return next(c for c in S["capabilities"] if c["capabilityId"] == cid)


class CensusTests(unittest.TestCase):
    def test_every_capability_state_is_in_the_vocabulary(self):
        for c in S["capabilities"]:
            self.assertIn(c["state"], CAPABILITY_STATES)

    def test_implemented_requires_track1_reproduced_evidence(self):
        for c in S["capabilities"]:
            if c["state"] in ("IMPLEMENTED", "VERIFIED"):
                self.assertTrue(any("reproduced by Track" in ev and "GREEN" in ev for ev in c["evidence"]), c)

    def test_mind_capabilities_come_from_its_passport(self):
        self.assertEqual(cap("mind.ingest")["writes"], "MIND_OWN_STATE")
        self.assertIsNone(cap("mind.report")["writes"])
        self.assertEqual(cap("mind.report")["truthState"], "MODEL_OUTPUT")
        self.assertEqual(cap("mind.hz_exchange")["state"], "BLOCKED_EXTERNAL")

    def test_mind_is_not_a_general_reasoner(self):
        self.assertEqual(cap("mind.general_reasoning")["state"], "NOT_IMPLEMENTED")
        self.assertIn("cinematic", S["systems"]["MIND"]["machineIdentity"])

    def test_missing_systems_export_nothing(self):
        for sid, s in S["systems"].items():
            if not s["candidates"]:
                self.assertEqual(S["gates"][sid]["exported"], {}, sid)
                self.assertEqual(s["recovery"], "ARTIFACT_MISSING")
                for c in S["capabilities"]:
                    if c["owner"] == sid:
                        self.assertIn(c["state"], ("ARTIFACT_MISSING", "REPORTED", "BLOCKED_EXTERNAL"))

    def test_lion_beat_candidate4_not_adopted(self):
        row = next(r for r in S["truthTable"] if r["system"] == "LION_BEAT")
        self.assertEqual(row["currentCandidate"], "lion-beat-candidate-18")        # FR-T1-012: C18 is the target
        self.assertNotIn("candidate-4", " ".join(row["historicalAlternatives"]).lower())
        self.assertTrue(any(i["kind"] == "STALE_METADATA" and "LION_BEAT" in i["systems"] for i in S["incidents"]))

    def test_shared_recovery_artifact_is_an_incident(self):
        inc = [i for i in S["incidents"] if i["kind"] == "SOVEREIGNTY_DEPENDENCY"]
        self.assertEqual(len(inc), 1)                                   # asymmetric: only the resident depends
        self.assertTrue(inc[0]["summary"].startswith("CAPTAIN_MIND is restored from a bundle"))

    def test_admission_needs_anchor_green_battery_and_passport(self):
        m = S["systems"]["MIND"]
        self.assertEqual((m["admittedCandidate"], m["pendingSuccessor"]),
                         ("mind-d54de94-review-candidate", "mind-v31-closure-candidate-2"))
        self.assertEqual(S["systems"]["CAPTAIN_MIND"]["admittedCandidate"], "captain-mind@3018537")
        self.assertIsNone(S["systems"]["UMBRELLA_TRACK2"]["admitted"])     # no probe, no battery: Track-2 lane
        from empire.census import admissible
        c = dict(next(x for x in m["candidates"] if x["label"] == "reviewed"))
        self.assertTrue(admissible(c))
        for k, v in (("hashAnchor", "CHECKSUM_PENDING_VERIFICATION"), ("reproduced", "NOT_GREEN"), ("lastProbe", {"state": "ERROR"})):
            self.assertFalse(admissible(dict(c, **{k: v})), k)

    def test_unanchored_bundle_raises_one_incident(self):
        inc = [i for i in S["incidents"] if i["kind"] == "UNANCHORED_ARTIFACT"]
        self.assertEqual(len(inc), 1)
        self.assertEqual(set(inc[0]["systems"]), {"MIND"})      # Captain is now sourced from the anchored review bundle
        self.assertEqual((inc[0]["needsFounder"], inc[0]["answeredBy"]), (False, "FR-T1-014"))   # a file is needed, not a decision
        self.assertEqual(inc[0]["status"], "OPEN")
        cur = next(c for c in S["systems"]["MIND"]["candidates"] if c["label"] == "current")
        self.assertIn(cur["artifactSha256"], inc[0]["summary"])

    def test_identities_are_full_machine_ids(self):
        for s in S["systems"].values():
            for c in s["candidates"]:
                self.assertTrue(HEX40.match(c["commit"]) and HEX40.match(c["tree"]))
                self.assertEqual(len(c["artifactSha256"]), 64)

    def test_unanchored_candidate_is_not_called_confirmed(self):
        m = next(c for c in S["systems"]["MIND"]["candidates"] if c["label"] == "current")
        self.assertEqual((m["identityState"], m["hashAnchor"]), ("OBSERVED", "CHECKSUM_PENDING_VERIFICATION"))
        r = next(c for c in S["systems"]["MIND"]["candidates"] if c["label"] == "reviewed")
        self.assertEqual((r["identityState"], r["hashAnchor"]), ("CONFIRMED", "SIDECAR_AND_EXTERNAL_VERIFIED"))

    def test_readiness_never_ready_from_tests_alone(self):
        for s in S["systems"].values():
            for d, v in s["readiness"].items():
                self.assertIn(v, READINESS_VALUES)
                self.assertNotEqual(v, "READY")

    def test_nothing_claims_a_connection_without_evidence_at_the_admitted_identity(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for sid, s in S["systems"].items():
            self.assertIn(s["connectionState"], ("CONNECTED", "NOT_CONFIGURED"), sid)          # never "VERIFIED"
            if s["connectionState"] == "CONNECTED":
                with open(os.path.join(root, s["connection"]["evidence"])) as f:
                    rec = json.load(f)
                adm = next(c for c in s["candidates"] if c["identityKey"] == s["admitted"])
                self.assertEqual((rec["identity"]["commit"], rec["identity"]["tree"]), (adm["commit"], adm["tree"]), sid)
                self.assertEqual((rec["gateVerdict"], rec["kernelState"], rec["probeState"]), ("ACCEPT_BY_CONTRACT", "RESULT", "VERIFIED"))

    def test_federation_readiness_needs_a_verified_probe(self):
        import copy
        from empire.census import load_inputs, build_registry
        inp = load_inputs()
        self.assertEqual(build_registry(inp)["MIND"]["readiness"]["FEDERATION"], "PARTIAL")
        for p in inp["probes"]:
            p["state"] = "ERROR"
        self.assertEqual(build_registry(inp)["MIND"]["readiness"]["FEDERATION"], "NONE")
        inp["probes"] = []
        self.assertEqual(build_registry(inp)["MIND"]["readiness"]["FEDERATION"], "NONE")

    def test_lineage_orders_candidates(self):
        from empire.census import by_lineage
        m = S["systems"]["MIND"]
        self.assertEqual(m["lineageOrder"], ["mind-v31-closure-candidate-2", "mind-d54de94-review-candidate"])
        self.assertFalse([i for i in S["incidents"] if i["kind"] == "DECLARED_ORDER_CONTRADICTS_LINEAGE"])
        # swap the labels: git ancestry still decides, and the contradiction would be an incident
        cands = [dict(c, label="reviewed" if c["label"] == "current" else "current") for c in m["candidates"]]
        pairs = [{"ancestor": "d54de9425b7334177eeb4e7c957d0c41d809db09", "descendant": "f988e749613d8e90cf939c53bf0fe830d775c777"}]
        self.assertEqual(by_lineage(cands, pairs)[0]["candidateId"], "mind-v31-closure-candidate-2")

    def test_historical_candidate_never_overrides_a_newer_admissible_one(self):
        import copy
        from empire.census import _admit
        systems = copy.deepcopy(S["systems"])
        v31 = next(c for c in systems["MIND"]["candidates"] if c["candidateId"].startswith("mind-v31"))
        v31["hashAnchor"] = "SIDECAR_AND_EXTERNAL_VERIFIED"            # as if its checksum file had arrived
        pairs = [{"ancestor": "d54de9425b7334177eeb4e7c957d0c41d809db09", "descendant": v31["commit"]}]
        _admit(systems, pairs)
        self.assertEqual((systems["MIND"]["admittedCandidate"], systems["MIND"]["pendingSuccessor"]),
                         ("mind-v31-closure-candidate-2", None))

    def test_prose_only_states_never_become_machine_truth(self):
        machine = ("reproduced by Track", "VERIFIED probe", "passport @", "Track-1 intake")
        for c in S["capabilities"]:
            if c["state"] in ("IMPLEMENTED", "VERIFIED", "PARTIAL", "PROTOTYPE"):
                self.assertTrue(any(m in ev for ev in c["evidence"] for m in machine), c["capabilityId"])
            if all(ev.startswith(("Founder directive", "Track-2 manifest (REPORTED)")) for ev in c["evidence"]):
                self.assertIn(c["state"], ("ARTIFACT_MISSING", "REPORTED", "UNKNOWN"), c["capabilityId"])

    def test_track2_reports_stay_reported(self):
        self.assertEqual(S["systems"]["WHITEBOXX"]["pinnedByTrack2"]["state"], "REPORTED")
        for c in S["capabilities"]:
            if c["owner"] == "WHITEBOXX":
                self.assertEqual(c["state"], "ARTIFACT_MISSING")


if __name__ == "__main__":
    unittest.main()

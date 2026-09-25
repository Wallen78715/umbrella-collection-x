"""Customs and cost details the headline tests never pinned (systematic sweep, FR-T1-033)."""
import copy
import unittest

from empire import census as C
from empire.state import build_state
from empire.customs import report, all_reports
from empire.cost import cost_states, _row

S = build_state()
R = all_reports(S)
INP = C.load_inputs()


class CustomsDetailTests(unittest.TestCase):
    def test_claims_belong_to_their_own_system(self):
        lb = [c for c in R["LION_BEAT"]["claimed"] if c["state"] == "STATED_NOT_OBSERVED"]
        self.assertEqual(len(lb), len([c for c in S["capabilities"] if c["owner"] == "LION_BEAT" and c["state"] == "ARTIFACT_MISSING"]))
        self.assertFalse([c for c in R["MIND"]["claimed"] if c["state"] == "STATED_NOT_OBSERVED"])
        self.assertTrue([c for c in R["MIND"]["claimed"] if c["state"] == "SELF_REPORTED"])
        self.assertFalse([c for c in R["LION_BEAT"]["claimed"] if c["state"] == "SELF_REPORTED"])
        rep = [c for c in R["LION_BEAT"]["claimed"] if c["state"] == "REPORTED"]
        self.assertEqual(rep[0]["claim"], "maturity REVIEW_CANDIDATE")

    def test_capability_states_count_only_own_capabilities(self):
        for sid in ("MIND", "LION_BEAT", "WHITEBOXX"):
            self.assertEqual(sum(R[sid]["capabilityStates"].values()), len([c for c in S["capabilities"] if c["owner"] == sid]))

    def test_passport_line_counts_laws_held(self):
        reviewed = next(o for o in R["MIND"]["observed"] if o["candidate"] == "mind-d54de94-review-candidate")
        self.assertIn("10/10 laws held", reviewed["passport"])

    def test_discrepancies_are_own_and_never_mere_duplicates(self):
        for sid, r in R.items():
            for d in r["discrepancies"]:
                inc = next(i for i in S["incidents"] if i["id"] == d["incident"])
                self.assertIn(sid, inc["systems"])
                self.assertNotEqual(inc["kind"], "DUPLICATE_UPLOAD")

    def test_held_successor_note_only_when_there_is_one(self):
        self.assertIn("held", R["MIND"]["why"])
        self.assertNotIn("held", R["CAPTAIN_MIND"]["why"])

    def test_capability_probe_line_and_discrepancies_in_customs(self):
        line = next(o["capabilityProbe"] for o in R["MIND"]["observed"] if "capabilityProbe" in o)
        self.assertIn("EXERCISED 7/7", line)
        self.assertIn("refusals held: 1/1", line)
        self.assertIn("declared limitations observed: 2/2", line)
        s = copy.deepcopy(S)
        s["capabilityProbes"]["MIND"]["discrepancies"] = ["declared limitation no longer observed: x"]
        keys = [d["key"] for d in report(s, "MIND")["discrepancies"]]
        self.assertIn("CAPABILITY_DISCREPANCY:MIND", keys)
        s.pop("capabilityProbes")                                                  # older states have no probes at all
        self.assertFalse([o for o in report(s, "MIND")["observed"] if "capabilityProbe" in o])
        self.assertFalse([o for o in R["LION_BEAT"]["observed"] if "capabilityProbe" in o])

    def test_a_missing_passport_probe_is_awaited_not_failed(self):
        s = copy.deepcopy(S)
        for c in s["systems"]["LION_BEAT"]["candidates"]:
            c["lastProbe"] = None                                               # before any probe ran
        self.assertEqual(report(s, "LION_BEAT")["recommendation"], "HOLD_AWAITING_PASSPORT_PROBE")
        for c in s["systems"]["LION_BEAT"]["candidates"]:
            c["lastProbe"] = {"state": "CONTRACT_VIOLATION", "at": "2026-09-25T00:00:00Z", "laws": {"selfLaw": False}}
        self.assertEqual(report(s, "LION_BEAT")["recommendation"], "HOLD_PASSPORT_FAILED")

    def test_candidates_without_a_current_label_still_get_a_verdict(self):
        s = copy.deepcopy(S)
        for c in s["systems"]["CAPTAIN_MIND"]["candidates"]:
            c["label"] = "reviewed"
            c["hashAnchor"] = "CHECKSUM_PENDING_VERIFICATION"
        s["systems"]["CAPTAIN_MIND"]["admitted"] = None
        self.assertEqual(report(s, "CAPTAIN_MIND")["recommendation"], "HOLD_PENDING_CHECKSUM")


class CostEvidenceTests(unittest.TestCase):
    def costs_with(self, change):
        inp = copy.deepcopy(INP)
        change(inp["facts"]["MIND@v31c2"]["passport"])
        return cost_states(inp, C.build_registry(inp))["MIND"]["dimensions"]

    def test_each_piece_of_evidence_is_required(self):
        base = cost_states(INP, C.build_registry(INP))["MIND"]["dimensions"]
        self.assertEqual(base, {"MODEL_INFERENCE": "NONE_OBSERVED", "CLOUD_CALLS": "NONE_OBSERVED", "STORAGE": "LOCAL",
                                "TELEMETRY": "NONE_OBSERVED", "REALTIME_AI": "NONE_OBSERVED"})
        self.assertEqual(self.costs_with(lambda p: p.update(cost_state="metered per token"))["MODEL_INFERENCE"], "UNKNOWN")
        self.assertEqual(self.costs_with(lambda p: p["network_boundary"].update(workstation_binds=["0.0.0.0"]))["CLOUD_CALLS"], "UNKNOWN")
        self.assertEqual(self.costs_with(lambda p: p.update(data_boundary="stored in the cloud"))["STORAGE"], "UNKNOWN")
        self.assertEqual(self.costs_with(lambda p: p.update(data_boundary="kept on this machine; usage is reported"))["TELEMETRY"], "UNKNOWN")
        self.assertEqual(self.costs_with(lambda p: p["external_state"].update(layer_iii=["ON"]))["REALTIME_AI"], "UNKNOWN")

    def test_metering_claim_needs_the_probe_law_too(self):
        inp = copy.deepcopy(INP)
        for p in inp["probes"]:
            if p["system"] == "MIND" and p.get("laws"):
                p["laws"]["modelProviderNotConfigured"] = False
        self.assertEqual(cost_states(inp, C.build_registry(inp))["MIND"]["dimensions"]["MODEL_INFERENCE"], "UNKNOWN")

    def test_rows_refuse_values_outside_the_vocabulary(self):
        with self.assertRaises(AssertionError):
            _row({"MODEL_INFERENCE": "FREE", "CLOUD_CALLS": "UNKNOWN", "STORAGE": "UNKNOWN", "TELEMETRY": "UNKNOWN",
                  "REALTIME_AI": "UNKNOWN"}, ["x"])


if __name__ == "__main__":
    unittest.main()

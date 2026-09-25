"""FR-T1-011 advisory synthesis contract, exercised with SIMULATED synthesizers (no real MIND surface exists)."""
import copy
import unittest

from empire.state import build_state
from empire.synthesis import build_request, validate_response, present, route

S = build_state()
REQ = build_request(S)


def unknown_source():
    return next(s for s in REQ["sources"] if s["state"] == "UNKNOWN")


def honest():
    a, b = REQ["sources"][0], REQ["sources"][1]
    u = unknown_source()
    return {"requestId": REQ["requestId"], "producer": "MIND", "label": "ADVISORY", "statements": [
        {"kind": "SYNTHESIS", "state": "MODEL_OUTPUT", "text": "Two systems are present; neither is connected.",
         "cites": [a["sourceId"], b["sourceId"]], "sourceEcho": {a["sourceId"]: a["text"]}},
        {"kind": "DECISION_FRAMING", "state": "UNKNOWN", "text": "Spending cannot be framed yet: cost is unknown.",
         "cites": [u["sourceId"]]}]}


class SynthesisContractTests(unittest.TestCase):
    def assertViolation(self, resp, code):
        v = validate_response(REQ, resp)
        self.assertTrue(any(x.startswith(code) for x in v), "%s not in %s" % (code, v))
        self.assertFalse(present(REQ, resp)["presented"])

    def test_request_carries_cited_machine_state(self):
        self.assertEqual(REQ["contract"], "FR-T1-011")
        self.assertTrue(all(s["provenance"] and s["state"] for s in REQ["sources"]))

    def test_honest_synthesis_is_presented_with_original_provenance(self):
        self.assertEqual(validate_response(REQ, honest()), [])
        p = present(REQ, honest())
        self.assertTrue(p["presented"])
        self.assertTrue(p["label"].startswith("ADVISORY"))
        first = p["statements"][0]["sources"][0]
        self.assertEqual((first["state"], first["provenance"]), (REQ["sources"][0]["state"], REQ["sources"][0]["provenance"]))

    def test_manufactured_evidence(self):
        r = honest()
        r["statements"][0]["cites"] = []
        self.assertViolation(r, "UNCITED")
        r = honest()
        r["statements"][0]["cites"] = ["S999"]
        self.assertViolation(r, "MANUFACTURED")

    def test_cannot_claim_evidence_strength(self):
        for st in ("OBSERVED", "VERIFIED_EVIDENCE", "FOUNDER_DECISION"):
            r = honest()
            r["statements"][0]["state"] = st
            self.assertViolation(r, "CEILING")

    def test_conflict_not_resolved_as_fact(self):
        r = honest()
        r["statements"][1]["state"] = "MODEL_OUTPUT"
        self.assertViolation(r, "CONFLICT_RESOLVED_AS_FACT")

    def test_no_founder_decisions(self):
        r = honest()
        r["decision"] = "ship Lion Beat"
        self.assertViolation(r, "DECISION")
        r = honest()
        r["statements"][0]["text"] = "The Founder has approved the launch."
        self.assertViolation(r, "DECISION")
        r = honest()
        r["statements"][0]["kind"] = "DECISION"
        self.assertViolation(r, "KIND")

    def test_source_truth_not_silently_altered(self):
        r = honest()
        sid = REQ["sources"][0]["sourceId"]
        r["statements"][0]["sourceEcho"] = {sid: REQ["sources"][0]["text"] + " (and it is fine)"}
        self.assertViolation(r, "ALTERED_SOURCE")

    def test_empty_or_missing_statements_are_refused(self):
        for bad in ([], None, "text"):
            r = honest()
            r["statements"] = bad
            self.assertViolation(r, "EMPTY")

    def test_must_be_advisory_from_mind_for_this_request(self):
        for k, v, code in (("label", "FINAL", "LABEL"), ("producer", "CAPTAIN_MIND", "PRODUCER"), ("requestId", "X", "REQUEST_ID")):
            r = honest()
            r[k] = v
            self.assertViolation(r, code)

    def test_route_is_truthful_today(self):
        self.assertEqual(route(S, {"MIND": True})["state"], "BLOCKED_CAPABILITY_ABSENT")
        cap = next(c for c in S["capabilities"] if c["capabilityId"] == "mind.portfolio_synthesis")
        self.assertEqual(cap["state"], "NOT_IMPLEMENTED")


if __name__ == "__main__":
    unittest.main()

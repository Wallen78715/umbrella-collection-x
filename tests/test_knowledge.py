"""COLLECTION-X §011/§012/§020/§025/§026: every claim has a sourced path or is UNVERIFIED; evidence ages CURRENT ->
AGING -> STALE and stale is never current and never false; the forbidden transformations never happen; two records that
disagree are shown side by side, never resolved by picking the stronger."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import knowledge as K  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)
AT = "2026-09-26T12:00:00Z"
T0 = K._t(AT)


def claim(kind, **facts):
    return {"id": "test:" + kind, "statement": "a test claim", "kind": kind, "facts": facts, "source": "test"}


class Knowledge(unittest.TestCase):
    def test_kn01_every_claim_has_a_sourced_path_and_no_path_means_unverified(self):
        for c in S["claims"]:
            r = K.assess(c, T0)
            self.assertIn(r["epistemic"], K.EPISTEMIC)
            self.assertTrue(r["path"] and r["path"][1].get("source"), c["id"])
        self.assertEqual(K.why(S, "capability:made.up", T0)["epistemic"], "UNVERIFIED")            # UNKNOWN never becomes YES
        self.assertEqual(K.why(S, "payload:anything", T0)["epistemic"], "NOT_AUTHORIZED_TO_KNOW")
        self.assertFalse(any(K.assess(c, T0)["epistemic"] == "KNOWN_WITH_EVIDENCE" for c in S["claims"]))  # nothing is independently known today

    def test_kn02_evidence_ages_and_stale_is_never_current_and_never_false(self):
        c = claim("connection", connectionState="CONNECTED", at=AT)
        seen = [(K.assess(c, T0 + h * 3600)["freshness"], K.assess(c, T0 + h * 3600)["epistemic"]) for h in (1, 13, 25)]
        self.assertEqual(seen, [("CURRENT", "BUILDER_VERIFIED"), ("AGING", "BUILDER_VERIFIED"), ("STALE", "WAS_TRUE_NOW_STALE")])
        self.assertEqual(K.assess(claim("connection", connectionState="CONNECTED", at=None), T0)["freshness"], "UNKNOWN")
        old = claim("admission", admitted="x", reproduced="GREEN", passportProbe="VERIFIED", at=AT, successorPending=True)
        self.assertEqual(K.assess(old, T0)["freshness"], "SUPERSEDED")

    def test_kn03_the_forbidden_transformations_never_happen(self):
        cases = [(claim("capability", state="IMPLEMENTED", maturity="UNKNOWN", truthState="UNKNOWN", evidence=["x"]), "DECLARED_NOT_PROVEN"),   # DECLARED -> PROVEN
                 (claim("capability", state="IMPLEMENTED", maturity="BUILDER_TESTED", truthState="MODEL_OUTPUT", evidence=["x"]), "BUILDER_VERIFIED"),  # BUILDER -> INDEPENDENT
                 (claim("capability", state="IMPLEMENTED", maturity="BUILDER_TESTED", truthState="REPORTED", evidence=["x"]), "CLAIMED_BY_ANOTHER"),  # REPORTED -> VERIFIED
                 (claim("capability", state="ARTIFACT_MISSING", maturity="UNKNOWN", truthState="UNKNOWN", evidence=[]), "UNVERIFIED"),
                 (claim("simulation", maturity="X2_SIMULATED"), "SIMULATED_ONLY"),                                                      # SIMULATED -> REAL
                 (claim("review", independentAssurance="PARTIAL", reviewStatus="review 01 happened"), "PARTIALLY_INDEPENDENTLY_ASSURED"),  # PARTIAL -> COMPLETE
                 (claim("review", independentAssurance="NONE", reviewStatus=""), "NOT_INDEPENDENTLY_VERIFIED")]
        for c, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(K.assess(c, T0)["epistemic"], expected)

    def test_kn04_disagreeing_records_are_shown_side_by_side(self):
        r = K.why(S, "review:MIND", T0)
        self.assertEqual(r["epistemic"], "RECORDS_DISAGREE")
        self.assertEqual(sorted(r["disagreement"]), ["readiness.INDEPENDENT_ASSURANCE", "reviewStatus"])
        self.assertIn("NONE", r["disagreement"]["reviewStatus"])


if __name__ == "__main__":
    unittest.main()

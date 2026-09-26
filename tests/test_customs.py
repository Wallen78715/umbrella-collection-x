import copy
import unittest

from empire.state import build_state
from empire.customs import all_reports, report, RECOMMENDATIONS

S = build_state()
R = all_reports(S)


class CustomsTests(unittest.TestCase):
    def test_every_system_gets_a_known_recommendation(self):
        self.assertEqual(set(R), set(S["systems"]))
        for r in R.values():
            self.assertIn(r["recommendation"], RECOMMENDATIONS)
            self.assertEqual(r["nature"], "ADVICE to the Founder, not an admission decision")

    def test_current_estate(self):
        rec = {k: v["recommendation"] for k, v in R.items()}
        self.assertEqual(rec["MIND"], "ADMITTED_CONTRACT_ONLY")
        self.assertIn("mind-v31-closure-candidate-2 held (CHECKSUM_PENDING_VERIFICATION)", R["MIND"]["why"])
        self.assertEqual(rec["CAPTAIN_MIND"], "ADMITTED_CONTRACT_ONLY")
        self.assertEqual(rec["UMBRELLA_TRACK2"], "TRACK2_LANE")
        self.assertEqual(rec["LION_PAWS"], "AWAITING_ARTIFACT")
        # registered from the Master Archive (identity confirmed, own hash anchored); WHITEBOXX's battery not yet reproduced
        self.assertEqual(rec["LION_BEAT"], "HOLD_PASSPORT_FAILED")           # gate GREEN 655/655; probe: one law failed
        self.assertIn("statesInVocabulary", R["LION_BEAT"]["why"])          # the hold names exactly what to fix
        self.assertEqual(rec["WHITEBOXX"], "HOLD_BATTERY_NOT_GREEN")          # ran: 65/67 (the /tmp/dispose finding)
        self.assertEqual(rec["HEALTHKIDZ"], "ADMITTED_CONTRACT_ONLY")          # FR-T1-039 carrier proof + passport 11/11
        self.assertEqual(rec["HOLLYWOOD_ZERO"], "ADMITTED_CONTRACT_ONLY")      # gate 28/28 at f6cf264 + passport 10/10
        self.assertIn("battery green", R["HOLLYWOOD_ZERO"]["why"])             # a same-commit battery, not a carrier
        self.assertIn("PORTABLE VERIFICATION CARRIER", R["HEALTHKIDZ"]["why"])   # never plain 'battery green'
        self.assertIn("not at the frozen commit", R["HEALTHKIDZ"]["why"])
        hk = next(c for c in S["systems"]["HEALTHKIDZ"]["candidates"])
        self.assertEqual((hk["commit"][:7], hk["reproduced"]), ("bfa1e74", "PORTABLE_VERIFICATION_CARRIER"))
        self.assertEqual(rec["LION_LAND"], "ADMITTED_CONTRACT_ONLY")          # gate GREEN 673 tests; passport 8/8 laws

    def test_claims_are_separated_from_observations(self):
        lp = R["LION_PAWS"]
        self.assertTrue(lp["claimed"])
        self.assertEqual(lp["observed"], [])                   # nothing received: nothing observed
        lb = R["LION_BEAT"]
        self.assertEqual([o["candidate"] for o in lb["observed"]][:1], ["lion-beat-candidate-18"])
        self.assertTrue(all(c["state"] in ("FOUNDER_STATED", "STATED_NOT_OBSERVED", "REPORTED", "SELF_REPORTED")
                            for c in lb["claimed"]))

    def test_discrepancies_are_surfaced(self):
        keys = [d["key"] for d in R["MIND"]["discrepancies"]]
        self.assertIn("PROSE_MACHINE_DISAGREEMENT:MIND", keys)

    def test_hold_reasons_follow_the_failing_check(self):
        for field, value, expected in (("hashAnchor", "CHECKSUM_PENDING_VERIFICATION", "HOLD_PENDING_CHECKSUM"),
                                       ("reproduced", "NOT_GREEN", "HOLD_BATTERY_NOT_GREEN"),
                                       ("lastProbe", {"state": "CONTRACT_VIOLATION", "at": "t", "laws": {}}, "HOLD_PASSPORT_FAILED")):
            s = copy.deepcopy(S)
            c = s["systems"]["CAPTAIN_MIND"]["candidates"][0]
            c[field] = value
            s["systems"]["CAPTAIN_MIND"]["admitted"] = None
            self.assertEqual(report(s, "CAPTAIN_MIND")["recommendation"], expected, field)


if __name__ == "__main__":
    unittest.main()

"""COLLECTION-X §016: the blast radius of a change comes from what the repository records; an unknown path is UNKNOWN,
never 'no effect'; a code change marks the campaign and clean-room evidence as no longer describing the code."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import blast_radius as BR  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)


class BlastRadius(unittest.TestCase):
    def test_br01_a_code_change_names_its_owning_tests_and_the_evidence_it_outdates(self):
        r = BR.blast(ROOT, S, ["empire/transport.py"])
        for t in ("tests.test_transport", "tests.test_hardening", "tests.test_hardening2", "tests.test_blackbox", "tests.test_safe_shadow", "tests.test_reveal_secret"):
            self.assertIn(t, r["tests"])
        self.assertIn("evidence/FINAL-CAMPAIGN-EVIDENCE.json", r["evidenceThatStopsDescribingTheCode"])
        script = BR.blast(ROOT, S, ["scripts/intake_uploads.py"])             # run as a subprocess, never imported:
        self.assertIn("tests.test_intake_script", script["tests"])              # only the planted-fault registry knows its owner
        self.assertEqual(r["unaffected"], [])                                  # code touches every product: nothing is promised untouched

    def test_br02_a_connection_record_touches_one_product_and_its_claim(self):
        r = BR.blast(ROOT, S, ["data/connections/CAPTAIN_MIND.json"])
        self.assertEqual((r["products"], r["claims"]), (["CAPTAIN_MIND"], ["connection:CAPTAIN_MIND"]))
        self.assertIn("MIND", r["unaffected"])
        self.assertNotIn("CAPTAIN_MIND", r["unaffected"])

    def test_br03_an_unknown_path_is_unknown_never_no_effect(self):
        r = BR.blast(ROOT, S, ["notes/somewhere/else.txt"])
        self.assertEqual(r["unknownPaths"], ["notes/somewhere/else.txt"])
        seed = BR.blast(ROOT, S, ["data/seed/systems.json"])
        self.assertEqual(seed["unaffected"], [])                               # open-ended data never promises anything is untouched
        self.assertTrue(any(p.startswith("UNKNOWN") for p in seed["products"]))


if __name__ == "__main__":
    unittest.main()

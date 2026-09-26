"""COLLECTION-X §029 (built invention): a human-facing sentence is presentable only with its claim tag; words that
outrun the claim's epistemic state are refused as OVERCLAIM; every real claim composes into a presentable sentence;
'what expires next' follows the knowledge layer's windows."""
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import command_center as CC, knowledge, present  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)
NOW = time.time()


class Present(unittest.TestCase):
    def test_pr01_every_real_claim_composes_into_a_presentable_sentence(self):
        text = " ".join(s["text"] for s in present.compose(S, [c["id"] for c in S["claims"]], NOW)["sentences"])
        v = present.validate(text)
        self.assertTrue(v["presentable"], v["problems"][:3])

    def test_pr02_untagged_sentences_and_overclaims_are_refused(self):
        self.assertIn("UNTAGGED", present.validate("Captain is connected and everything works.")["problems"][0])
        v = present.validate("Captain is connected and verified. [connection:CAPTAIN_MIND | WAS_TRUE_NOW_STALE | STALE]")
        self.assertTrue(any(p.startswith("OVERCLAIM") for p in v["problems"]), v)
        v2 = present.validate("This capability is proven. [capability:x | DECLARED_NOT_PROVEN | UNKNOWN]")
        self.assertTrue(any(p.startswith("OVERCLAIM") for p in v2["problems"]), v2)
        self.assertIn("UNKNOWN_EPISTEMIC_STATE", present.validate("Anything. [x | TOTALLY_SURE | NOW]")["problems"][0])
        ok = present.validate('claim "X is proven": unverified (unknown). [capability:x | UNVERIFIED | UNKNOWN]')
        self.assertTrue(ok["presentable"], ok)                                     # a quoted claim is assessed, not asserted

    def test_pr03_a_surface_cannot_strengthen_what_the_knowledge_layer_said(self):
        s = present.sentence(S, "connection:CAPTAIN_MIND", NOW)
        self.assertEqual(s["epistemic"], knowledge.why(S, "connection:CAPTAIN_MIND", NOW)["epistemic"])
        self.assertIn("[connection:CAPTAIN_MIND | %s |" % s["epistemic"], s["text"])

    def test_pr04_what_expires_next_follows_the_windows(self):
        rows = {r["claim"]: r for r in CC.expires_next(S, NOW)["next"]}
        at = knowledge._t(S["gates"]["CAPTAIN_MIND"]["connection"]["at"])
        self.assertAlmostEqual(rows["connection:CAPTAIN_MIND"]["hoursLeft"], (at + knowledge.WINDOW["connection"] - NOW) / 3600, places=0)
        self.assertEqual(CC.ask(ROOT, S, "what expires next", now=NOW)["next"][0]["claim"], "connection:CAPTAIN_MIND")


if __name__ == "__main__":
    unittest.main()

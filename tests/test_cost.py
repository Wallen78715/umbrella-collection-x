import os
import re
import unittest

from empire.state import build_state
from empire.cost import DIMENSIONS, VALUES

S = build_state()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CostTests(unittest.TestCase):
    C = S["cost"]

    def test_every_system_and_dimension_has_a_known_value(self):
        self.assertEqual(set(self.C) - {"TRACK1_EMPIRE"}, set(S["systems"]))
        for row in self.C.values():
            self.assertEqual(set(row["dimensions"]), set(DIMENSIONS))
            self.assertTrue(all(v in VALUES for v in row["dimensions"].values()))
            self.assertTrue(row["evidence"])

    def test_no_evidence_means_unknown_never_zero(self):
        for sid in ("LION_BEAT", "WHITEBOXX", "UMBRELLA_TRACK2"):
            self.assertEqual(set(self.C[sid]["dimensions"].values()), {"UNKNOWN"})

    def test_admitted_systems_are_local_and_unmetered_by_their_own_evidence(self):
        self.assertEqual(self.C["MIND"]["dimensions"]["MODEL_INFERENCE"], "NONE_OBSERVED")
        self.assertTrue(self.C["MIND"]["localDeterministic"])
        self.assertEqual(self.C["CAPTAIN_MIND"]["dimensions"]["MODEL_INFERENCE"], "NONE_OBSERVED")
        self.assertEqual(self.C["CAPTAIN_MIND"]["dimensions"]["CLOUD_CALLS"], "UNKNOWN")   # environment, not design

    def test_money_stays_unknown(self):
        from empire.journeys import founder_brief
        money = founder_brief(S)["answers"]["WHAT NEEDS MONEY?"]
        self.assertEqual(money[0]["state"], "UNKNOWN")

    def test_track1_makes_no_network_or_model_calls(self):
        bad = re.compile(r"^\s*(import|from)\s+(urllib|http|requests|httpx|aiohttp|openai|anthropic)\b|"
                         r"socket\.(socket|create_connection)|\bfetch\(", re.M)
        for base in ("empire", "scripts"):
            for dp, _, fs in os.walk(os.path.join(ROOT, base)):
                for fn in fs:
                    if fn.endswith(".py"):
                        with open(os.path.join(dp, fn), encoding="utf-8") as f:
                            self.assertIsNone(bad.search(f.read()), fn)


if __name__ == "__main__":
    unittest.main()

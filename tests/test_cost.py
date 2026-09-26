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

    # Probe adapters whose sandboxed child asks a product's OWN server about itself, on loopback only (HealthKidz is
    # described only through HTTP). Every other file: no network at all. Everywhere: no model or provider library.
    LOOPBACK_PROBES = {"healthkidz_live.py", "hollywoodzero_live.py"}

    def test_track1_makes_no_external_network_or_model_calls(self):
        net = re.compile(r"\b(import|from)\s+(urllib|http|requests|httpx|aiohttp)\b|socket\.(socket|create_connection)|\bfetch\(")
        model = re.compile(r"\b(import|from)\s+(openai|anthropic)\b")
        hosts = re.compile(r"https?://([^/:\"'\s]+)|\.bind\(\(\"([^\"]+)\"")
        for base in ("empire", "scripts"):
            for dp, _, fs in os.walk(os.path.join(ROOT, base)):
                for fn in fs:
                    if not fn.endswith(".py"):
                        continue
                    with open(os.path.join(dp, fn), encoding="utf-8") as f:
                        src = f.read()
                    self.assertIsNone(model.search(src), fn)                       # never a model call
                    if fn in self.LOOPBACK_PROBES:
                        named = {h for m in hosts.finditer(src) for h in m.groups() if h}
                        self.assertEqual(named, {"127.0.0.1"}, fn)                  # loopback, and nothing else
                    else:
                        self.assertIsNone(net.search(src), fn)                      # no network at all

    def test_the_loopback_rule_refuses_any_other_host(self):
        hosts = re.compile(r"https?://([^/:\"'\s]+)|\.bind\(\(\"([^\"]+)\"")
        src = 'B = "http://127.0.0.1:%d" % port\nX = "https://api.example.com/v1"\n'
        self.assertEqual({h for m in hosts.finditer(src) for h in m.groups() if h}, {"127.0.0.1", "api.example.com"})


if __name__ == "__main__":
    unittest.main()

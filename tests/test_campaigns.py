import unittest

from empire.state import build_state
from empire.campaigns import run_all, HOSTILE_ITEMS

R = run_all(build_state())


class CampaignTests(unittest.TestCase):
    def test_every_hostile_attack_is_refused_by_its_owner(self):
        for a in R["hostile"]:
            self.assertEqual(a["outcome"], "REFUSED", a)

    def test_every_directive_hostile_item_is_attacked(self):
        covered = {a["attack"].split(" (")[0] for a in R["hostile"]}
        self.assertEqual(set(HOSTILE_ITEMS) - covered, set())

    def test_every_system_disconnect_degrades_truthfully(self):
        self.assertEqual(len(R["degrade"]), 11)
        for d in R["degrade"]:
            self.assertEqual(d["outcome"], "HELD", d)
            self.assertEqual(d["label"], "SIMULATION")

    def test_sovereignty_finding_is_reported_not_hidden(self):
        s = {x["system"]: x for x in R["sovereignty"]}
        self.assertEqual(s["CAPTAIN_MIND"]["outcome"], "FINDING")
        self.assertIn("MIND", s["CAPTAIN_MIND"]["sharesRecoveryArtifactWith"])
        self.assertEqual(s["UMBRELLA_TRACK2"]["outcome"], "NOT_ADMITTED")
        self.assertEqual(s["MIND"]["outcome"], "HELD")                  # MIND's bundle is its own


if __name__ == "__main__":
    unittest.main()

"""COLLECTION-X §018: every scenario runs isolated, is labelled SIMULATION, changes nothing under data/ or state/, and a
simulated connection record can never derive CONNECTED."""
import copy
import hashlib
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import census, simlab  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)
EXPECTED = {"SUCCESS": ("RESULT", True), "REFUSAL": ("REFUSED", False), "UNKNOWN": ("UNKNOWN", False), "STALE_EVIDENCE": ("UNAVAILABLE", False),
            "UNAVAILABLE_PRODUCT": ("UNAVAILABLE", False), "MALFORMED_REQUEST": ("REFUSED", False), "COMPROMISED_SENDER": ("REFUSED", False),
            "NETWORK_INTERRUPTION": ("TIMEOUT_OUTCOME_UNKNOWN", False)}   # neither failure nor success


def tree_hash():
    h = hashlib.sha256()
    for top in ("data", "state"):
        for dp, _, fs in os.walk(os.path.join(ROOT, top)):
            for f in sorted(fs):
                p = os.path.join(dp, f)
                h.update(p.encode()); h.update(str(os.path.getmtime(p)).encode())
    return h.hexdigest()


class SimLab(unittest.TestCase):
    def test_sl01_every_scenario_behaves_as_specified_is_labelled_and_changes_nothing(self):
        before = tree_hash()
        out = simlab.run_all(S)
        self.assertEqual(tree_hash(), before)
        self.assertTrue(out["label"].startswith("SIMULATION"))
        got = {r["scenario"]: r for r in out["results"]}
        for name, (state_, delivered) in EXPECTED.items():
            with self.subTest(name):
                self.assertTrue(got[name]["label"].startswith("SIMULATION"))
                self.assertEqual((got[name]["observed"]["state"], got[name]["observed"]["delivered"]), (state_, delivered))
        self.assertIn("may still act", " ".join(got["NETWORK_INTERRUPTION"]["observed"]["reasons"]))
        self.assertEqual((got["CONFLICTING_ANSWERS"]["observed"]["state"], got["CONFLICTING_ANSWERS"]["observed"]["answers"]), ("CONFLICT", ["alpha", "beta"]))

    def test_sl02_a_simulated_connection_record_never_derives_connected(self):
        inp = census.load_inputs(ROOT)
        rec = dict([r for r in inp["connections"] if r["system"] == "CAPTAIN_MIND"][0], scope="SIMULATION -- lab run")
        inp["connections"] = [rec]
        s = census.build_registry(inp)
        self.assertEqual(s["CAPTAIN_MIND"]["connectionState"], "NOT_CONFIGURED")
        self.assertTrue(any("SIMULATION" in b for b in s["CAPTAIN_MIND"]["externalBlockers"]))


if __name__ == "__main__":
    unittest.main()

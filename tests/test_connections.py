"""§005/§006: CONNECTED is derived from committed evidence of an answered request at the ADMITTED identity -- never
from an adapter existing; rejected evidence is visible; a connected gate still needs a live peer at run time."""
import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import census, transport as T  # noqa: E402


class Connections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = census.load_inputs(ROOT)

    def systems(self, connections):
        inp = copy.deepcopy(self.inp)
        inp["connections"] = connections
        return census.build_registry(inp)

    def test_cn01_only_the_evidenced_system_is_connected(self):
        s = census.build_registry(copy.deepcopy(self.inp))
        connected = sorted(k for k, v in s.items() if v["connectionState"] == "CONNECTED")
        self.assertEqual(connected, ["CAPTAIN_MIND"])
        c = s["CAPTAIN_MIND"]["connection"]
        self.assertTrue(c["artifact"].startswith("SUBSTITUTE"), c)                  # labelled on the record itself
        self.assertIn("READ-ONLY", c["scope"])
        self.assertEqual(s["MIND"]["connectionState"], "NOT_CONFIGURED")             # its admitted artifact is not here

    def test_cn02_evidence_that_proves_less_is_rejected_visibly(self):
        rec = [r for r in self.inp["connections"] if r["system"] == "CAPTAIN_MIND"][0]
        for change in ({"identity": dict(rec["identity"], tree="0" * 40)}, {"kernelState": "UNAVAILABLE"},
                       {"probeState": "CONTRACT_VIOLATION"}, {"gateVerdict": "REFUSE"}):
            with self.subTest(change=sorted(change)):
                s = self.systems([dict(rec, **change)])
                self.assertEqual(s["CAPTAIN_MIND"]["connectionState"], "NOT_CONFIGURED")
                self.assertTrue(any(b.startswith("CONNECTION_EVIDENCE_REJECTED") for b in s["CAPTAIN_MIND"]["externalBlockers"]))

    def test_cn03_a_connected_gate_without_a_live_peer_is_unavailable_not_answered(self):
        with open(os.path.join(ROOT, "state", "gates.json")) as f:
            gates = json.load(f)
        gates = gates if isinstance(gates, list) else list(gates.values())
        g = next(x for x in gates if x["systemId"] == "CAPTAIN_MIND")
        self.assertEqual(g["connectionState"], "CONNECTED")
        k = T.build_kernel([g])                                                        # no peer registered in this run
        from tests.test_transport import fresh, keys
        d, ks = keys("FOUNDER")
        self.addCleanup(__import__("shutil").rmtree, d, True)
        now = T._parse_at(g["connection"]["at"]) + 3600                                   # a PINNED clock: no time bomb
        w = T.sign_request(fresh({"requester": {"systemId": "FOUNDER"}, "capability": "captain_mind.status", "nonce": "cn03",
                                  "apiVersion": "1.0.0"}, now), "FOUNDER", ks["FOUNDER"][1])
        r = T.deliver_signed(g, w, {}, k, {"FOUNDER": ks["FOUNDER"][0]}, replay_log=os.path.join(d, "r.log"), now=now)
        self.assertEqual((r["state"], r["delivered"]), ("UNAVAILABLE", False))
        self.assertIn("PEER_NOT_CONNECTED", " ".join(r["reasons"]))


if __name__ == "__main__":
    unittest.main()

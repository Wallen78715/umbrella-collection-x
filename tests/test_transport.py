"""§005/§010/§012: the kernel under the Edge Gates -- one source of permission, no contract reported as a delivery,
no gate/kernel disagreement on the same question."""
import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import edgegate, transport as T  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402


def state(name):
    with open(os.path.join(ROOT, "state", name)) as f:
        return json.load(f)


def registry():
    reg = state("registry.json")
    rows = reg if isinstance(reg, list) else reg.get("systems", reg)
    rows = rows if isinstance(rows, list) else list(rows.values())
    return {r["systemId"]: r for r in rows}


class Transport(unittest.TestCase):
    def setUp(self):
        self.gates, self.reg = state("gates.json"), registry()
        self.gates = self.gates if isinstance(self.gates, list) else list(self.gates.values())
        self.k = T.build_kernel(self.gates)
        self.open_gate = next(g for g in self.gates if g["connectionState"] != "CONNECTED"
                              and any(v["kind"] == "READ" for v in g["exported"].values()))
        self.cap = sorted(c for c, v in self.open_gate["exported"].items() if v["kind"] == "READ")[0]   # a READ capability: writes need a Founder decision
        self.n = 0

    def req(self, **over):
        self.n += 1
        r = {"requester": {"systemId": "FOUNDER"}, "capability": self.cap, "nonce": "N-%d" % self.n, "apiVersion": "1.0.0"}
        r.update(over)
        return r

    def test_tr01_a_gate_refusal_never_reaches_the_kernel(self):
        r = T.deliver(self.open_gate, self.req(capability="not.exported"), self.reg, self.k)
        self.assertEqual((r["state"], r["by"], r["delivered"]), ("REFUSED", "EDGE_GATE", False))
        self.assertIn("CAPABILITY_NOT_EXPORTED", r["reasons"])
        r = T.deliver(self.open_gate, self.req(requester={"systemId": "GHOST"}), self.reg, self.k)
        self.assertIn("UNKNOWN_REQUESTER", r["reasons"])
        self.assertEqual(self.k.trace, [])

    def test_tr02_a_contract_is_never_reported_as_a_delivery(self):
        self.assertNotEqual(self.open_gate["connectionState"], "CONNECTED")
        r = T.deliver(self.open_gate, self.req(), self.reg, self.k)
        self.assertEqual((r["state"], r["delivered"]), ("UNAVAILABLE", False))
        self.assertTrue(r["reasons"][0].startswith("NOT_CONNECTED"), r)
        self.assertEqual(self.k.trace, [])

    def test_tr03_the_kernel_holds_no_permission_a_gate_would_refuse(self):
        grants = T.compile_grants(self.gates)
        exported = {(g["systemId"], c) for g in self.gates if g.get("identity") for c, s in g["exported"].items() if s["kind"] == "READ"}
        self.assertEqual({(x["target"], x["capability"]) for x in grants}, exported)       # exactly the gates' READ exports
        for g in self.gates:
            for cap in list(g["exported"]) + ["never.exported"]:
                gate = edgegate.evaluate(g, {"requester": {"systemId": "FOUNDER"}, "capability": cap, "nonce": "x", "apiVersion": "1.0.0"}, self.reg)
                kern = self.k.authority.decide(T.ROUTER, "ask", g["systemId"], cap, T.PURPOSE)[0]
                if gate["verdict"] == "ACCEPT_BY_CONTRACT" and g["exported"].get(cap, {}).get("kind") == "READ":
                    self.assertEqual(kern, "ALLOW", (g["systemId"], cap))
                else:
                    self.assertEqual(kern, "DENY", (g["systemId"], cap))                  # the twin answers agree

    def test_tr04_a_connected_gate_delivers_through_the_kernel_with_provenance(self):
        g = copy.deepcopy(self.open_gate)
        g["connectionState"] = "CONNECTED"                                                  # a SIMULATION of a connection
        peer = P.Peer(g["systemId"], "PRODUCT", self.cap, answer="simulated answer")
        k = T.build_kernel([g])
        k.register(peer)
        first = self.req()
        r = T.deliver(g, dict(first), self.reg, k)
        self.assertEqual((r["state"], r["delivered"], r.get("result")), ("RESULT", True, "simulated answer"))   # a failure, never a KeyError
        self.assertIn("TEST PEER / SIMULATION", r["response"]["provenance"][0])
        self.assertEqual(k.trace[-1]["servedBy"], "%s@reference-peer-1.0" % g["systemId"])
        again = T.deliver(g, dict(first), self.reg, k)                                    # the same request again,
        self.assertFalse(again["delivered"])                                                # with no replay guard at the gate:
        self.assertIn("REPLAY_NONCE", " ".join(again["reasons"]))                           # the kernel refuses it (defence in depth)


if __name__ == "__main__":
    unittest.main()

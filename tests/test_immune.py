"""COLLECTION-X §008 zero trust and §013 immune system: a COMPROMISED Lion Beat holding a registered key probes the
transport; the immune system finds it in the black box and quarantines THAT sender only -- the Founder keeps working;
lifting needs a register decision; the immune system never changes a product."""
import copy
import json
import os
import shutil
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import immune as IM, transport as T  # noqa: E402
from empire.state import build_state  # noqa: E402
from tests.test_transport import connect, fresh, keys, registry, state  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402


class Immune(unittest.TestCase):
    def setUp(self):
        gates = state("gates.json")
        gates = gates if isinstance(gates, list) else list(gates.values())
        base = next(g for g in gates if g["connectionState"] != "CONNECTED" and any(v["kind"] == "READ" for v in g["exported"].values()))
        self.cap = sorted(c for c, v in base["exported"].items() if v["kind"] == "READ")[0]
        self.g = connect(copy.deepcopy(base), self.cap)
        d, self.k = keys("FOUNDER", "LION_BEAT")
        self.addCleanup(shutil.rmtree, d, True)
        self.trust = {s: self.k[s][0] for s in ("FOUNDER", "LION_BEAT")}
        self.reg, self.n, self.log = registry(), 0, os.path.join(d, "replay.log")

    def send(self, who="FOUNDER", **over):
        self.n += 1
        r = fresh({"requester": {"systemId": who}, "capability": self.cap, "nonce": "I-%d" % self.n, "apiVersion": "1.0.0"})
        r.update(over)
        k = T.build_kernel([self.g])
        k.register(P.Peer(self.g["systemId"], "PRODUCT", self.cap))
        return T.deliver_signed(self.g, T.sign_request(r, who, self.k[who][1]), self.reg, k, self.trust, replay_log=self.log)

    def compromise(self):
        for bad in ({"nonce": "bad nonce!"}, {"nonce": "x y"}, {"dataClasses": ["CHILD-DATA"]}, {"dataClasses": ["SECRETS"]},
                    {"capability": "not.exported"}, {"capability": "also.not"}, {"requester": {"systemId": "MIND"}}):
            self.send("LION_BEAT", **bad)

    def test_im01_a_probing_product_is_found_in_the_black_box(self):
        self.compromise()
        found = {(f["kind"], f["sender"]) for f in IM.scan(self.log + ".blackbox", build_state(ROOT))}
        self.assertIn(("PROBING", "LION_BEAT"), found)
        self.assertNotIn("FOUNDER", {s for _, s in found})

    def test_im02_containment_holds_that_sender_only(self):
        before = json.dumps(build_state(ROOT), sort_keys=True, default=str)
        self.compromise()
        IM.contain(self.log, IM.scan(self.log + ".blackbox", build_state(ROOT)))
        held = self.send("LION_BEAT")
        self.assertTrue(held["reasons"][0].startswith("SAFE_MODE: SENDER_QUARANTINED: LION_BEAT"), held)
        self.assertTrue(self.send("FOUNDER")["delivered"])                        # everyone else keeps working
        self.assertEqual(json.dumps(build_state(ROOT), sort_keys=True, default=str), before)   # no product was changed

    def test_im03_only_a_founder_decision_lifts_a_quarantine(self):
        self.compromise()
        IM.contain(self.log, IM.scan(self.log + ".blackbox", build_state(ROOT)))
        self.assertFalse(T.lift_quarantine(self.log, "LION_BEAT", "FR-NONE")["lifted"])
        orig = T._register_decisions
        T._register_decisions = lambda root=None: {"FR-LIFT": {"status": "CURRENT", "action": "LIFT_QUARANTINE", "senders": ["LION_BEAT"]}}
        try:
            self.assertTrue(T.lift_quarantine(self.log, "LION_BEAT", "FR-LIFT")["lifted"])
        finally:
            T._register_decisions = orig
        self.assertNotIn("SENDER_QUARANTINED", " ".join(self.send("LION_BEAT")["reasons"]))


if __name__ == "__main__":
    unittest.main()

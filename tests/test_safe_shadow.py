"""COLLECTION-X §014 SAFE MODE and §017 SHADOW MODE. Safe mode freezes every bridge, keeps read-only views and evidence,
and is left only by a CURRENT Founder decision from the register; a broken black box enters it before anything is
delivered. A shadow gate is evaluated and recorded but never delivers, and never counts as connected."""
import copy
import json
import os
import shutil
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import census, cockpit, transport as T  # noqa: E402
from empire.state import build_state  # noqa: E402
from tests.test_transport import connect, fresh, keys, registry, state  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402


class SafeShadow(unittest.TestCase):
    def setUp(self):
        gates = state("gates.json")
        gates = gates if isinstance(gates, list) else list(gates.values())
        base = next(g for g in gates if g["connectionState"] != "CONNECTED" and any(v["kind"] == "READ" for v in g["exported"].values()))
        self.cap = sorted(c for c, v in base["exported"].items() if v["kind"] == "READ")[0]
        self.base, self.g = base, connect(copy.deepcopy(base), self.cap)
        d, self.k = keys("FOUNDER")
        self.addCleanup(shutil.rmtree, d, True)
        self.trust, self.reg, self.n, self.log = {"FOUNDER": self.k["FOUNDER"][0]}, registry(), 0, os.path.join(d, "replay.log")

    def send(self, g=None):
        self.n += 1
        r = fresh({"requester": {"systemId": "FOUNDER"}, "capability": self.cap, "nonce": "S-%d" % self.n, "apiVersion": "1.0.0"})
        k = T.build_kernel([g or self.g])
        k.register(P.Peer((g or self.g)["systemId"], "PRODUCT", self.cap))
        return T.deliver_signed(g or self.g, T.sign_request(r, "FOUNDER", self.k["FOUNDER"][1]), self.reg, k, self.trust, replay_log=self.log), k

    def box(self):
        with open(self.log + ".blackbox") as f:
            return [json.loads(line) for line in f]

    def test_sm01_safe_mode_freezes_every_bridge_and_keeps_views_and_evidence(self):
        self.assertTrue(self.send()[0]["delivered"])
        size = os.path.getsize(self.log)
        T.enter_safe_mode(self.log, "TEST: evidence unreliable", "FOUNDER")
        out, k = self.send()
        self.assertEqual((out["delivered"], out["reasons"]), (False, ["SAFE_MODE: TEST: evidence unreliable"]))
        self.assertEqual(k.trace, [])                                           # the kernel was never touched
        self.assertEqual(os.path.getsize(self.log), size)                       # replay evidence untouched
        self.assertEqual([r.get("event") for r in self.box()][-2:], ["SAFE_MODE_ENTERED", "DELIVERY_ATTEMPT"])
        self.assertTrue(cockpit.render(build_state(ROOT)))                       # read-only views still work

    def test_sm02_only_a_current_founder_decision_from_the_register_ends_safe_mode(self):
        T.enter_safe_mode(self.log, "TEST", "TRANSPORT")
        refused = T.leave_safe_mode(self.log, "FR-NONE")
        self.assertFalse(refused["left"])
        self.assertFalse(self.send()[0]["delivered"])
        orig = T._register_decisions
        T._register_decisions = lambda root=None: {"FR-EXIT": {"status": "CURRENT", "action": "EXIT_SAFE_MODE"}}
        try:
            self.assertTrue(T.leave_safe_mode(self.log, "FR-EXIT")["left"])
        finally:
            T._register_decisions = orig
        self.assertTrue(self.send()[0]["delivered"])
        self.assertIn("SAFE_MODE_EXITED", [r.get("event") for r in self.box()])

    def test_sm03_a_broken_black_box_enters_safe_mode_before_anything_is_delivered(self):
        self.assertTrue(self.send()[0]["delivered"])
        with open(self.log + ".blackbox", "a") as f:
            f.write("{not json\n")
        out, k = self.send()
        self.assertFalse(out["delivered"])
        self.assertTrue(out["reasons"][0].startswith("SAFE_MODE: BLACK_BOX_UNREADABLE"), out)
        self.assertEqual(k.trace, [])

    def test_sh01_a_shadow_gate_is_observed_and_recorded_but_never_delivers(self):
        shadow = copy.deepcopy(self.g)
        shadow["connectionState"] = "SHADOW"
        out, k = self.send(g=shadow)
        self.assertEqual((out["state"], out["delivered"], out.get("wouldBe")), ("SHADOWED", False, "ACCEPT_BY_CONTRACT"))
        self.assertEqual(k.trace, [])
        self.assertEqual(self.box()[-1]["state"], "SHADOWED")

    def test_sh02_shadow_evidence_derives_shadow_never_connected(self):
        inp = census.load_inputs(ROOT)
        rec = dict([r for r in inp["connections"] if r["system"] == "CAPTAIN_MIND"][0], mode="SHADOW")
        inp["connections"] = [rec]
        s = census.build_registry(inp)
        self.assertEqual(s["CAPTAIN_MIND"]["connectionState"], "SHADOW")


if __name__ == "__main__":
    unittest.main()

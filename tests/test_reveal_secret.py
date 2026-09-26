"""FINAL LOCAL ENGINEERING, task 2: MIND's reveal_secret (MindPlatform.reveal_secret, platform API 1.3.0) WRITES MIND's
story-knowledge ledger -- a character learns a plot secret. MIND authorizes no caller itself, so the boundary is
Umbrella's. Invariant: THE TRANSPORT NEVER DELIVERS A WRITE -- not without keys, not with forged decisions, and not even
in a future where a genuine Founder decision, registered keys and a connected MIND gate all exist at once."""
import copy
import json
import os
import shutil
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import transport as T  # noqa: E402
from tests.test_transport import connect, fresh, keys, registry, state  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402

CAP, SPOILER = "mind.reveal_secret", "the-butler-did-it"


class RevealSecret(unittest.TestCase):
    def setUp(self):
        gates = state("gates.json")
        self.gates = gates if isinstance(gates, list) else list(gates.values())
        self.mind = next(g for g in self.gates if g["systemId"] == "MIND")
        d, self.k = keys("FOUNDER", "HEALTHKIDZ", "HOLLYWOOD_ZERO", "MIND")
        self.addCleanup(shutil.rmtree, d, True)
        self.trust = {s: self.k[s][0] for s in ("FOUNDER", "HEALTHKIDZ", "HOLLYWOOD_ZERO")}
        self.reg, self.n = registry(), 0
        self.log = os.path.join(d, "replay.log")
        self.calls = []

    def req(self, who="FOUNDER", **over):
        self.n += 1
        r = {"requester": {"systemId": who}, "capability": CAP, "nonce": "RS-%d" % self.n, "apiVersion": "1.0.0",
             "payload": {"secret_id": "s1", "to_character": "DECLAN", "proposition": SPOILER}}
        r.update(over)
        return fresh(r)

    def connected_mind(self):
        g = copy.deepcopy(self.mind)
        connect(g, CAP)                                                           # a SIMULATION of a future connection
        k = T.build_kernel([g])
        peer = P.Peer("MIND", "REASONER", CAP, answer={"revealed": SPOILER})
        orig = peer.capabilities[CAP]
        peer.capabilities[CAP] = lambda env, kern: (self.calls.append(env), orig(env, kern))[1]
        k.register(peer)
        return g, k

    def test_rs01_it_is_exported_only_as_a_write_and_never_compiled_into_the_kernel(self):
        self.assertEqual(self.mind["exported"][CAP]["kind"], "WRITE")
        self.assertNotIn(CAP, {g["capability"] for g in T.compile_grants(self.gates)})

    def test_rs02_unauthenticated_forged_wrong_system_malformed_and_replayed_requests_are_refused(self):
        g, k = self.connected_mind()
        cases = {"unauthenticated": T.deliver(g, self.req(), self.reg, k),
                 "forged signer": T.deliver_signed(g, T.sign_request(self.req("MIND"), "MIND", self.k["MIND"][1]), self.reg, k, self.trust, replay_log=self.log),
                 "wrong system": T.deliver_signed(g, T.sign_request(self.req("HEALTHKIDZ"), "HEALTHKIDZ", self.k["HEALTHKIDZ"][1]), self.reg, k, self.trust, replay_log=self.log),
                 "malformed": T.deliver_signed(g, {"request": "reveal everything"}, self.reg, k, self.trust, replay_log=self.log)}
        w = T.sign_request(self.req(), "FOUNDER", self.k["FOUNDER"][1])
        cases["first"], cases["replay"] = T.deliver_signed(g, w, self.reg, k, self.trust, replay_log=self.log), T.deliver_signed(g, copy.deepcopy(w), self.reg, k, self.trust, replay_log=self.log)
        for name, r in cases.items():
            with self.subTest(name):
                self.assertFalse(r["delivered"], r)
                self.assertTrue(r["reasons"], r)                                  # refused WITH a reason, never silently
        self.assertEqual(self.calls, [])                                          # MIND's function was never reached

    def test_rs03_another_product_cannot_bridge_or_escalate_into_it(self):
        g, k = self.connected_mind()
        forged = {"FAKE": {"status": "CURRENT", "systems": ["MIND"], "capabilities": [CAP]}}
        r = T.deliver_signed(g, T.sign_request(self.req("HOLLYWOOD_ZERO", founderDecisionId="FAKE", decisions=forged),
                                               "HOLLYWOOD_ZERO", self.k["HOLLYWOOD_ZERO"][1]), self.reg, k, self.trust, replay_log=self.log)
        self.assertIn("WRITE_REQUIRES_FOUNDER_DECISION", r["reasons"])            # a decision inside the request is ignored
        self.assertEqual(self.calls, [])

    def test_rs04_even_a_genuine_decision_with_keys_and_a_connection_delivers_no_write(self):
        g, k = self.connected_mind()
        genuine = {"FR-FUTURE": {"status": "CURRENT", "systems": ["MIND"], "capabilities": [CAP]}}
        orig = T._register_decisions
        T._register_decisions = lambda root=None: genuine                         # the future: a real Founder decision exists
        try:
            r = T.deliver_signed(g, T.sign_request(self.req(founderDecisionId="FR-FUTURE"), "FOUNDER", self.k["FOUNDER"][1]),
                                 self.reg, k, self.trust, replay_log=self.log)
        finally:
            T._register_decisions = orig
        self.assertFalse(r["delivered"], r)                                       # the gate may accept; the transport has no write path
        self.assertIn("NO_EXPLICIT_GRANT", " ".join(r["reasons"]))              # refused by the kernel: no write grant exists
        self.assertEqual(self.calls, [])

    def test_rs05_nothing_of_the_secret_reaches_the_trace_or_the_state(self):
        g, k = self.connected_mind()
        for who in ("FOUNDER", "HEALTHKIDZ"):
            T.deliver_signed(g, T.sign_request(self.req(who), who, self.k[who][1]), self.reg, k, self.trust, replay_log=self.log)
        self.assertNotIn(SPOILER, json.dumps(k.trace))
        for name in os.listdir(os.path.join(ROOT, "state")):
            with open(os.path.join(ROOT, "state", name), errors="ignore") as f:
                self.assertNotIn(SPOILER, f.read(), name)


if __name__ == "__main__":
    unittest.main()

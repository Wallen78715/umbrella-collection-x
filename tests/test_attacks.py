"""§014-§018: attacks on the integrated surfaces -- misfiled and unreadable evidence, requesters nobody can
authenticate, and simultaneous delivery. Each must end in a refusal, an UNKNOWN or a visible blocker, never success."""
import copy
import json
import os
import shutil
import sys
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import census, transport as T  # noqa: E402
from empire.state import build_state  # noqa: E402
from tests.test_transport import connect, fresh, keys, registry, state  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402

INP = census.load_inputs(ROOT)


class Attacks(unittest.TestCase):
    def reg_with(self, connections):
        inp = copy.deepcopy(INP)
        inp["connections"] = connections
        return census.build_registry(inp)

    def test_at01_evidence_filed_under_another_system_is_rejected_on_both(self):
        rec = dict([r for r in INP["connections"] if r["system"] == "CAPTAIN_MIND"][0], _file="MIND.json")
        s = self.reg_with([rec])
        self.assertEqual(s["CAPTAIN_MIND"]["connectionState"], "NOT_CONFIGURED")
        for sid in ("MIND", "CAPTAIN_MIND"):
            self.assertTrue(any(b.startswith("CONNECTION_EVIDENCE_MISFILED") for b in s[sid]["externalBlockers"]), sid)

    def test_at02_unreadable_evidence_is_a_visible_blocker_not_a_crash(self):
        good = [r for r in INP["connections"] if r["system"] == "CAPTAIN_MIND"]
        s = self.reg_with(good + [{"_file": "MIND.json", "_unreadable": "Expecting value: line 1 column 1"}])
        self.assertEqual(s["CAPTAIN_MIND"]["connectionState"], "CONNECTED")                 # the intact record still counts
        self.assertEqual(s["MIND"]["connectionState"], "NOT_CONFIGURED")
        self.assertTrue(any(b.startswith("CONNECTION_EVIDENCE_UNREADABLE") for b in s["MIND"]["externalBlockers"]))

    def test_at03_today_nobody_can_be_authenticated_and_the_model_says_so(self):
        self.assertEqual(T.trust_registry(ROOT), {})
        S = build_state(ROOT)
        conn = S["statusModel"]["questions"]["WHAT IS CONNECTED?"]
        self.assertTrue(conn and all("NONE yet" in c["whoCanUseIt"] for c in conn))
        self.assertEqual({x["id"]: x["status"] for x in S["slots"]}["SLOT-SYSTEM-SIGNING-KEYS"], "WAITING_ON_PRODUCT_WRITER")

    def test_at04_simultaneous_delivery_is_exactly_once_and_always_coded(self):
        gates = state("gates.json")
        gates = gates if isinstance(gates, list) else list(gates.values())
        g = copy.deepcopy(next(x for x in gates if any(v["kind"] == "READ" for v in x["exported"].values())))
        cap = sorted(c for c, v in g["exported"].items() if v["kind"] == "READ")[0]
        connect(g, cap)                                                                     # SIMULATION
        d, ks = keys("FOUNDER")
        self.addCleanup(shutil.rmtree, d, True)
        trust, reg = {"FOUNDER": ks["FOUNDER"][0]}, registry()
        k = T.build_kernel([g])
        k.register(P.Peer(g["systemId"], "PRODUCT", cap))
        log = os.path.join(d, "replay.log")
        same = T.sign_request(fresh({"requester": {"systemId": "FOUNDER"}, "capability": cap, "nonce": "SAME", "apiVersion": "1.0.0"}),
                              "FOUNDER", ks["FOUNDER"][1])
        out, barrier = [], threading.Barrier(16)

        def fire(w):
            barrier.wait()
            out.append(T.deliver_signed(g, copy.deepcopy(w), reg, k, trust, replay_log=log))
        th = [threading.Thread(target=fire, args=(same,)) for _ in range(16)]
        [t.start() for t in th]; [t.join() for t in th]
        self.assertEqual(sum(1 for r in out if r["delivered"]), 1)                          # one signed request, one delivery
        distinct = [T.sign_request(fresh({"requester": {"systemId": "FOUNDER"}, "capability": cap, "nonce": "D%d" % i, "apiVersion": "1.0.0"}),
                                   "FOUNDER", ks["FOUNDER"][1]) for i in range(16)]
        out.clear(); barrier = threading.Barrier(16)
        th = [threading.Thread(target=fire, args=(w,)) for w in distinct]
        [t.start() for t in th]; [t.join() for t in th]
        self.assertEqual(len(out), 16)
        for r in out:
            self.assertTrue(r["delivered"] or r["reasons"], r)                               # delivered, or refused WITH a reason


if __name__ == "__main__":
    unittest.main()

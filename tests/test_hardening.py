"""HARDENING (after candidate 2): three places where ABSENCE had been turned into CONFIDENCE.
H1 an undeclared data class was read as 'no child data'; H2 a signed request carried no signed time and its replay
protection lived only in memory, so it could be replayed after a restart; H3 a recorded connection was used for ever.
Each refusal here is a failure when missing -- never a crash counted as a kill."""
import copy
import os
import shutil
import sys
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import transport as T  # noqa: E402
from tests.test_transport import connect, fresh, keys, registry, state  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402


class Hardening(unittest.TestCase):
    def setUp(self):
        gates = state("gates.json")
        gates = gates if isinstance(gates, list) else list(gates.values())
        base = next(g for g in gates if g["connectionState"] != "CONNECTED" and any(v["kind"] == "READ" for v in g["exported"].values()))
        self.cap = sorted(c for c, v in base["exported"].items() if v["kind"] == "READ")[0]
        self.g = connect(copy.deepcopy(base), self.cap)                           # SIMULATION, with fresh evidence
        d, self.k = keys("FOUNDER")
        self.addCleanup(shutil.rmtree, d, True)
        self.trust, self.reg, self.dir, self.n = {"FOUNDER": self.k["FOUNDER"][0]}, registry(), d, 0
        self.log = os.path.join(d, "replay.log")

    def kernel(self, g=None):
        k = T.build_kernel([g or self.g])
        k.register(P.Peer((g or self.g)["systemId"], "PRODUCT", self.cap))
        return k

    def wrap(self, **over):
        self.n += 1
        r = {"requester": {"systemId": "FOUNDER"}, "capability": self.cap, "nonce": "H-%d" % self.n, "apiVersion": "1.0.0"}
        r.update(over)
        return T.sign_request(r, "FOUNDER", self.k["FOUNDER"][1])

    def send(self, w, g=None, k=None, log="default", now=None):
        try:
            return T.deliver_signed(g or self.g, w, self.reg, k or self.kernel(g), self.trust,
                                    replay_log=self.log if log == "default" else log, now=now)
        except Exception as e:                                                  # noqa: BLE001
            self.fail("crashed instead of refusing: %r" % e)

    def test_hd01_an_undeclared_data_class_is_refused_and_an_empty_list_is_a_declaration(self):
        now = time.time()
        for bad in (None, "CHILD_DATA", [1], {"CHILD_DATA": True}):
            with self.subTest(bad=bad):
                r = {"issuedAt": now, "expiresAt": now + 60}
                if bad is not None:
                    r["dataClasses"] = bad
                out = self.send(self.wrap(**r))
                self.assertIn("DATA_CLASSES_UNDECLARED", " ".join(out["reasons"]))
        self.assertTrue(self.send(self.wrap(**fresh({})))["delivered"])

    def test_hd02_a_signed_request_carries_its_own_signed_lifetime(self):
        now = time.time()
        cases = {"UNSIGNED_FRESHNESS": {}, "EXPIRED_REQUEST": {"issuedAt": now - 200, "expiresAt": now - 10},
                 "FUTURE_REQUEST": {"issuedAt": now + 600, "expiresAt": now + 700},
                 "BAD_WINDOW": {"issuedAt": now, "expiresAt": now + T.MAX_WINDOW + 60}}
        for code, times in cases.items():
            with self.subTest(code):
                out = self.send(self.wrap(dataClasses=[], **times))
                self.assertIn(code, " ".join(out["reasons"]))
        self.assertIn("UNSIGNED_FRESHNESS", " ".join(self.send(self.wrap(dataClasses=[], issuedAt=True, expiresAt=True))["reasons"]))

    def test_hd03_a_replay_is_refused_after_a_restart_and_nothing_passes_without_durable_memory(self):
        w = self.wrap(**fresh({}))
        self.assertTrue(self.send(copy.deepcopy(w), k=self.kernel())["delivered"])
        restarted = self.kernel()                                               # a NEW kernel: its in-memory guard is empty
        again = self.send(copy.deepcopy(w), k=restarted)
        self.assertIn("REPLAY_ACROSS_RESTARTS", " ".join(again["reasons"]))
        self.assertEqual(restarted.trace, [])                                   # refused before the kernel
        none = self.send(self.wrap(**fresh({})), log=None)
        self.assertIn("NO_DURABLE_REPLAY_LOG", " ".join(none["reasons"]))

    def test_hd04_a_stale_or_unevidenced_connection_delivers_nothing(self):
        stale = connect(copy.deepcopy(self.g), self.cap, at=time.time() - T.MAX_CONNECTION_AGE - 3600)
        k = self.kernel(stale)
        out = self.send(self.wrap(**fresh({})), g=stale, k=k)
        self.assertEqual((out["state"], out["delivered"]), ("UNAVAILABLE", False))
        self.assertIn("CONNECTION_STALE", " ".join(out["reasons"]))
        self.assertEqual(k.trace, [])
        bare = copy.deepcopy(self.g)
        bare.pop("connection")
        self.assertIn("CONNECTION_UNEVIDENCED", " ".join(self.send(self.wrap(**fresh({})), g=bare)["reasons"]))

    def test_hd05_one_log_path_shared_by_many_threads_still_delivers_once(self):
        w, k, out, barrier = self.wrap(**fresh({})), self.kernel(), [], threading.Barrier(16)

        def fire():
            barrier.wait()
            out.append(T.deliver_signed(self.g, copy.deepcopy(w), self.reg, k, self.trust, replay_log=self.log))
        th = [threading.Thread(target=fire) for _ in range(16)]
        [t.start() for t in th]; [t.join() for t in th]
        self.assertEqual(sum(1 for r in out if r["delivered"]), 1)
        self.assertTrue(all(r["delivered"] or r["reasons"] for r in out))


if __name__ == "__main__":
    unittest.main()

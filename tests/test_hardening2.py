"""HARDENING ROUND 2 (after candidate 3), each found by attacking the transport with a REGISTERED key first:
H4 five malformed fields crashed the transport instead of being refused; H5 a misspelled data class ('CHILD-DATA') was
DELIVERED while the correct one was refused -- the gate silently ignored unknown classes; H6 a 5 MB request travelled
the whole path; H7 the durable replay log grew without bound. A refusal missing here is a failure, never a crash."""
import copy
import json
import os
import shutil
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import edgegate, transport as T  # noqa: E402
from tests.test_transport import connect, fresh, keys, registry, state  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402


class Hardening2(unittest.TestCase):
    def setUp(self):
        gates = state("gates.json")
        self.gates = gates if isinstance(gates, list) else list(gates.values())
        base = next(g for g in self.gates if g["connectionState"] != "CONNECTED" and any(v["kind"] == "READ" for v in g["exported"].values()))
        self.cap = sorted(c for c, v in base["exported"].items() if v["kind"] == "READ")[0]
        self.g = connect(copy.deepcopy(base), self.cap)
        d, self.k = keys("FOUNDER")
        self.addCleanup(shutil.rmtree, d, True)
        self.trust, self.reg, self.log, self.n = {"FOUNDER": self.k["FOUNDER"][0]}, registry(), os.path.join(d, "replay.log"), 0

    def req(self, **over):
        self.n += 1
        r = fresh({"requester": {"systemId": "FOUNDER"}, "capability": self.cap, "nonce": "X-%d" % self.n, "apiVersion": "1.0.0"})
        r.update(over)
        return r

    def send(self, wrapper, log=None, now=None):
        k = T.build_kernel([self.g])
        k.register(P.Peer(self.g["systemId"], "PRODUCT", self.cap))
        try:
            return T.deliver_signed(self.g, wrapper, self.reg, k, self.trust, replay_log=log or self.log, now=now)
        except Exception as e:                                                  # noqa: BLE001
            self.fail("crashed instead of refusing: %r" % e)

    def signed(self, r):
        return T.sign_request(r, "FOUNDER", self.k["FOUNDER"][1])

    def test_hx01_every_malformed_field_is_refused_by_name_never_a_crash(self):
        for field, value in (("nonce", ["list"]), ("capability", ["x"]), ("requester", "FOUNDER"), ("payload", "text"),
                             ("apiVersion", 7), ("nonce", "has spaces!"), ("founderDecisionId", 12)):
            with self.subTest(field=field, value=value):
                out = self.send(self.signed(self.req(**{field: value})))
                self.assertFalse(out["delivered"])
                self.assertTrue(any(r.startswith("MALFORMED_REQUEST") and field.split(".")[0] in r for r in out["reasons"]), out)

    def test_hx02_an_unknown_or_misspelled_data_class_is_refused_by_the_gate_itself(self):
        declared = sorted({g["privacy"]["class"] for g in self.gates} - {"NONE"})
        self.assertEqual(sorted(edgegate.DATA_CLASSES), declared)               # the vocabulary IS the gates' own
        v = edgegate.evaluate(self.g, self.req(dataClasses=["CHILD-DATA"]), self.reg)
        self.assertIn("UNKNOWN_DATA_CLASS: CHILD-DATA", v["reasons"])           # contract evaluation, not only delivery
        out = self.send(self.signed(self.req(dataClasses=["CHILD-DATA"])))
        self.assertIn("UNKNOWN_DATA_CLASS: CHILD-DATA", out["reasons"])
        self.assertIn("CHILD_DATA_NOT_PERMITTED", self.send(self.signed(self.req(dataClasses=["CHILD_DATA"])))["reasons"])

    def test_hx03_an_oversized_request_is_refused_before_any_signature_work(self):
        huge = {"request": self.req(payload={"blob": "x" * (T.MAX_REQUEST_BYTES + 1)}), "signer": "FOUNDER", "signature": "00" * 64}
        out = self.send(huge)
        self.assertEqual(out["reasons"], ["REQUEST_TOO_LARGE: a signed request is at most %d bytes" % T.MAX_REQUEST_BYTES])
        self.assertTrue(self.send(self.signed(self.req(payload={"blob": "x" * 1000})))["delivered"])

    def test_hx05_the_documented_bounds_are_pinned_absolutely(self):
        """A tamper that WEAKENS a bound (not removes the check) must fail the battery: the bounds are contracts."""
        from empire import immune
        self.assertEqual(T.MAX_REQUEST_BYTES, 64 * 1024)
        self.assertEqual(T.MAX_WINDOW, 300.0)
        self.assertEqual(T.SKEW, 30.0)
        self.assertEqual(T.MAX_CONNECTION_AGE, 24 * 3600.0)
        self.assertEqual(immune.THRESHOLD, 5)
        huge = {"request": self.req(payload={"blob": "x" * (64 * 1024 + 1)}), "signer": "FOUNDER", "signature": "00" * 64}
        self.assertEqual(self.send(huge)["reasons"][0][:17], "REQUEST_TOO_LARGE")

    def test_hx04_the_replay_log_stays_bounded_and_keeps_every_live_key(self):
        now, orig = time.time(), T.COMPACT_AT
        T.COMPACT_AT = 4096
        self.addCleanup(setattr, T, "COMPACT_AT", orig)
        for i in range(150):                                                    # these expire one second later
            self.send(self.signed(self.req(nonce="old%d" % i, issuedAt=now, expiresAt=now + 1)), now=now)
        live = self.signed(self.req(nonce="live", issuedAt=now, expiresAt=now + 120))
        for i in range(150):
            self.send(self.signed(self.req(nonce="new%d" % i, issuedAt=now, expiresAt=now + 120)), now=now + 2)
        self.assertTrue(self.send(copy.deepcopy(live), now=now + 2)["delivered"])
        with open(self.log) as f:
            lines = [json.loads(line) for line in f]
        self.assertLessEqual(len(lines), 2 * 151)                               # only live keys remain
        self.assertFalse(any("old" in str(r["key"]) for r in lines))
        again = self.send(copy.deepcopy(live), now=now + 3)                     # after compaction and a fresh load
        self.assertIn("REPLAY_ACROSS_RESTARTS", " ".join(again["reasons"]))


if __name__ == "__main__":
    unittest.main()

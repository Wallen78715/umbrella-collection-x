"""COLLECTION-X §009: every signed delivery attempt leaves exactly one record; payloads are hashed, never stored; the
chain exposes altered, deleted, reordered and forged records, and truncation against an anchor. (An UNSIGNED request
is refused by deliver() before any runtime directory exists, so it has nowhere to be recorded; that is stated.)"""
import copy
import json
import os
import shutil
import sys
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import blackbox as BB, transport as T  # noqa: E402
from tests.test_transport import connect, fresh, keys, registry, state  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402

SPOILER = "the-butler-did-it"


class BlackBox(unittest.TestCase):
    def setUp(self):
        gates = state("gates.json")
        gates = gates if isinstance(gates, list) else list(gates.values())
        base = next(g for g in gates if g["connectionState"] != "CONNECTED" and any(v["kind"] == "READ" for v in g["exported"].values()))
        self.cap = sorted(c for c, v in base["exported"].items() if v["kind"] == "READ")[0]
        self.base, self.g = base, connect(copy.deepcopy(base), self.cap)
        d, self.k = keys("FOUNDER")
        self.addCleanup(shutil.rmtree, d, True)
        self.trust, self.reg, self.n = {"FOUNDER": self.k["FOUNDER"][0]}, registry(), 0
        self.log = os.path.join(d, "replay.log")
        self.box = self.log + ".blackbox"

    def send(self, g=None, **over):
        self.n += 1
        r = fresh({"requester": {"systemId": "FOUNDER"}, "capability": self.cap, "nonce": "B-%d" % self.n, "apiVersion": "1.0.0"})
        r.update(over)
        k = T.build_kernel([g or self.g])
        k.register(P.Peer((g or self.g)["systemId"], "PRODUCT", self.cap))
        return T.deliver_signed(g or self.g, T.sign_request(r, "FOUNDER", self.k["FOUNDER"][1]), self.reg, k, self.trust, replay_log=self.log)

    def records(self):
        with open(self.box) as f:
            return [json.loads(line) for line in f]

    def test_bb01_every_outcome_leaves_exactly_one_matching_record(self):
        outs = [self.send(), self.send(capability="not.exported"), self.send(nonce="bad nonce!"), self.send(g=self.base)]
        recs = self.records()
        self.assertEqual(len(recs), len(outs))
        for out, rec in zip(outs, recs):
            self.assertEqual((rec["state"], rec["by"], rec["reasons"], rec["delivered"]), (out["state"], out["by"], out["reasons"], out["delivered"]))
        self.assertEqual([r["delivered"] for r in recs], [True, False, False, False])

    def test_bb02_a_payload_is_hashed_never_stored(self):
        self.send(payload={"secret": SPOILER})
        with open(self.box) as f:
            text = f.read()
        self.assertNotIn(SPOILER, text)
        self.assertTrue(self.records()[0]["payloadSha256"])

    def test_bb03_altered_deleted_reordered_forged_and_truncated_records_are_exposed(self):
        for _ in range(4):
            self.send()
        good = BB.verify(self.box)
        self.assertTrue(good["ok"], good)
        with open(self.box) as f:
            lines = f.read().splitlines()

        def check(new_lines, code, anchor=None):
            with open(self.box, "w") as f:
                f.write("\n".join(new_lines) + ("\n" if new_lines else ""))
            v = BB.verify(self.box, anchor)
            self.assertFalse(v["ok"], code)
            self.assertTrue(any(p.startswith(code) for p in v["problems"]), (code, v["problems"]))
        altered = json.loads(lines[1]); altered["delivered"] = False
        check([lines[0], json.dumps(altered, sort_keys=True)] + lines[2:], "RECORD_ALTERED")
        check([lines[0]] + lines[2:], "SEQUENCE_BROKEN")
        check([lines[0], lines[2], lines[1], lines[3]], "SEQUENCE_BROKEN")
        forged = json.loads(lines[1]); forged["delivered"] = False; forged["hash"] = BB._h(forged)   # self-consistent forgery
        check([lines[0], json.dumps(forged, sort_keys=True)] + lines[2:], "CHAIN_BROKEN")
        check(lines[:3], "TRUNCATED_OR_REPLACED", anchor={"count": good["count"], "head": good["head"]})

    def test_bb04_sixteen_simultaneous_deliveries_keep_one_valid_chain(self):
        barrier = threading.Barrier(16)

        def fire(i):
            barrier.wait()
            self.send(nonce="C-%d" % i)
        th = [threading.Thread(target=fire, args=(i,)) for i in range(16)]
        [t.start() for t in th]; [t.join() for t in th]
        v = BB.verify(self.box)
        self.assertTrue(v["ok"], v)
        self.assertEqual(v["count"], 16)


if __name__ == "__main__":
    unittest.main()

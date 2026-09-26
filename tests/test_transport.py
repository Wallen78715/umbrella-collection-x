"""§005/§010/§012/§018: the kernel under the Edge Gates -- one source of permission; an unsigned request is only a claim;
no contract reported as a delivery; no gate/kernel disagreement; Founder decisions only from the committed register."""
import copy
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import edgegate, transport as T  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella import claims as CL, founder as F  # noqa: E402
from umbrella.core import peers as P  # noqa: E402


def state(name):
    with open(os.path.join(ROOT, "state", name)) as f:
        return json.load(f)


def registry():
    reg = state("registry.json")
    rows = reg if isinstance(reg, list) else reg.get("systems", reg)
    rows = rows if isinstance(rows, list) else list(rows.values())
    return {r["systemId"]: r for r in rows}


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def connect(g, cap, at=None):
    """A SIMULATED connection with its evidence (H3: CONNECTED without a verified time is not a connection)."""
    g["connectionState"] = "CONNECTED"
    g["connection"] = {"at": iso(time.time() if at is None else at), "scope": "SIMULATION", "artifact": "SIMULATION", "capability": cap}
    return g


def fresh(r, now=None):
    """H1/H2: every signed request states its data classes and carries its own signed issuedAt/expiresAt."""
    now = time.time() if now is None else now
    r.setdefault("dataClasses", [])
    r.setdefault("issuedAt", now)
    r.setdefault("expiresAt", now + 120)
    return r


def keys(*names):
    d = tempfile.mkdtemp(prefix="tkeys-")
    out = {}
    for n in names:
        p = os.path.join(d, n + ".key")
        out[n] = (F.generate_keypair(p), CL._key(p))
    return d, out


class Transport(unittest.TestCase):
    def setUp(self):
        self.gates, self.reg = state("gates.json"), registry()
        self.gates = self.gates if isinstance(self.gates, list) else list(self.gates.values())
        self.k = T.build_kernel(self.gates)
        self.open_gate = next(g for g in self.gates if g["connectionState"] != "CONNECTED"
                              and any(v["kind"] == "READ" for v in g["exported"].values()))
        self.cap = sorted(c for c, v in self.open_gate["exported"].items() if v["kind"] == "READ")[0]   # a READ capability
        d, self.keys = keys("FOUNDER", "GHOST")
        self.addCleanup(shutil.rmtree, d, True)
        self.trust = {"FOUNDER": self.keys["FOUNDER"][0]}                              # a test registry, not the real one
        self.n = 0
        self.log = os.path.join(d, "replay.log")                                     # H2: a durable replay log per test

    def req(self, **over):
        self.n += 1
        r = {"requester": {"systemId": "FOUNDER"}, "capability": self.cap, "nonce": "N-%d" % self.n, "apiVersion": "1.0.0"}
        r.update(over)
        return fresh(r)

    def signed(self, r, by="FOUNDER"):
        return T.sign_request(r, by, self.keys[by][1])

    def test_tr01_a_gate_refusal_never_reaches_the_kernel(self):
        r = T.deliver_signed(self.open_gate, self.signed(self.req(capability="not.exported")), self.reg, self.k, self.trust, replay_log=self.log)
        self.assertEqual((r["state"], r["by"], r["delivered"]), ("REFUSED", "EDGE_GATE", False))
        self.assertIn("CAPABILITY_NOT_EXPORTED", r["reasons"])
        r = T.deliver_signed(self.open_gate, self.signed(self.req(requester={"systemId": "GHOST"}), by="GHOST"), self.reg, self.k, self.trust, replay_log=self.log)
        self.assertTrue(r["reasons"][0].startswith("UNKNOWN_SIGNER"), r)
        self.assertEqual(self.k.trace, [])

    def test_tr02_a_contract_is_never_reported_as_a_delivery(self):
        self.assertNotEqual(self.open_gate["connectionState"], "CONNECTED")
        r = T.deliver_signed(self.open_gate, self.signed(self.req()), self.reg, self.k, self.trust, replay_log=self.log)
        self.assertEqual((r["state"], r["delivered"]), ("UNAVAILABLE", False))
        self.assertTrue(r["reasons"][0].startswith("NOT_CONNECTED"), r)
        self.assertEqual(self.k.trace, [])

    def test_tr03_the_kernel_holds_no_permission_a_gate_would_refuse(self):
        grants = T.compile_grants(self.gates)
        exported = {(g["systemId"], c) for g in self.gates if g.get("identity") for c, s in g["exported"].items() if s["kind"] == "READ"}
        self.assertEqual({(x["target"], x["capability"]) for x in grants}, exported)
        for g in self.gates:
            for cap in list(g["exported"]) + ["never.exported"]:
                gate = edgegate.evaluate(g, {"requester": {"systemId": "FOUNDER"}, "capability": cap, "nonce": "x", "apiVersion": "1.0.0"}, self.reg)
                kern = self.k.authority.decide(T.ROUTER, "ask", g["systemId"], cap, T.PURPOSE)[0]
                if gate["verdict"] == "ACCEPT_BY_CONTRACT" and g["exported"].get(cap, {}).get("kind") == "READ":
                    self.assertEqual(kern, "ALLOW", (g["systemId"], cap))
                else:
                    self.assertEqual(kern, "DENY", (g["systemId"], cap))

    def test_tr04_a_connected_gate_delivers_through_the_kernel_with_provenance(self):
        g = copy.deepcopy(self.open_gate)
        connect(g, self.cap)                                                                # a SIMULATION of a connection
        k = T.build_kernel([g])
        k.register(P.Peer(g["systemId"], "PRODUCT", self.cap, answer="simulated answer"))
        w = self.signed(self.req())
        r = T.deliver_signed(g, w, self.reg, k, self.trust, replay_log=self.log)
        self.assertEqual((r["state"], r["delivered"], r.get("result")), ("RESULT", True, "simulated answer"))
        self.assertIn("TEST PEER / SIMULATION", r["response"]["provenance"][0])
        self.assertEqual(k.trace[-1]["servedBy"], "%s@reference-peer-1.0" % g["systemId"])
        again = T.deliver_signed(g, copy.deepcopy(w), self.reg, k, self.trust, replay_log=self.log)          # the same signed request again
        self.assertFalse(again["delivered"])
        self.assertIn("REPLAY_NONCE", " ".join(again["reasons"]))

    def test_tr05_an_unsigned_or_impersonating_request_is_refused_before_the_gate(self):
        r = T.deliver(self.open_gate, self.req(), self.reg, self.k)
        self.assertTrue(r["reasons"][0].startswith("REQUESTER_UNAUTHENTICATED"), r)
        imp = T.deliver_signed(self.open_gate, self.signed(self.req(requester={"systemId": "MIND"})), self.reg, self.k, self.trust, replay_log=self.log)
        self.assertIn("SIGNER_IS_NOT_THE_REQUESTER", " ".join(imp["reasons"]))            # the Founder's key cannot speak for MIND
        w = self.signed(self.req())
        w["request"]["capability"] = "not.exported"                                         # tampered after signing
        self.assertIn("BAD_SIGNATURE", T.deliver_signed(self.open_gate, w, self.reg, self.k, self.trust, replay_log=self.log)["reasons"])
        self.assertEqual(self.k.trace, [])

    def test_tr06_founder_decisions_come_only_from_the_committed_register(self):
        g, cap = next((g, c) for g in self.gates for c, v in g["exported"].items() if v["kind"] == "WRITE")
        forged = {"FAKE": {"status": "CURRENT", "systems": [g["systemId"]], "capabilities": [cap]}}
        r = T.deliver_signed(g, self.signed(self.req(capability=cap, founderDecisionId="FAKE", decisions=forged)), self.reg, self.k, self.trust, replay_log=self.log)
        self.assertEqual(r["state"], "REFUSED")
        self.assertIn("WRITE_REQUIRES_FOUNDER_DECISION", r["reasons"])


if __name__ == "__main__":
    unittest.main()

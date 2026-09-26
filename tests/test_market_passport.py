"""COLLECTION-X §005/§006: no rung without its prerequisite, PROVEN unreachable without independent verification,
discovery grants nothing; every passport is complete and consistent, and an inflated passport is refused."""
import copy
import os
import shutil
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import market as MK, passport as PP, transport as T  # noqa: E402
from empire.state import build_state  # noqa: E402
from tests.test_transport import fresh, keys, registry  # noqa: E402

S = build_state(ROOT)
M = S["market"]["capabilities"]


class MarketPassport(unittest.TestCase):
    def test_mk01_no_rung_without_its_prerequisite_and_nothing_is_proven(self):
        for cid, v in M.items():
            rungs = [r["rung"] for r in v["rungs"]]
            with self.subTest(cid):
                self.assertNotIn("PROVEN", rungs)
                if v["top"] == "AVAILABLE":
                    self.assertTrue({"ADMITTED", "IMPLEMENTED"} <= set(rungs))
                if "TESTED" in rungs or "ADMITTED" in rungs:
                    self.assertIn("IMPLEMENTED", rungs)
        self.assertEqual([c for c, v in M.items() if v["top"] == "AVAILABLE"], ["captain_mind.status"])

    def test_mk02_discovery_grants_nothing(self):
        gates = list(S["gates"].values())
        before = T.compile_grants(gates)
        found = MK.discover(S, "captain")
        self.assertTrue(found["count"] and found["permission"].startswith("NONE GRANTED"))
        self.assertEqual(T.compile_grants(gates), before)
        d, ks = keys("FOUNDER"); self.addCleanup(shutil.rmtree, d, True)
        g = S["gates"]["CAPTAIN_MIND"]
        w = T.sign_request(fresh({"requester": {"systemId": "FOUNDER"}, "capability": "captain_mind.self.audit", "nonce": "disc1", "apiVersion": "1.0.0"}), "FOUNDER", ks["FOUNDER"][1])
        r = T.deliver_signed(g, w, registry(), T.build_kernel([g]), {"FOUNDER": ks["FOUNDER"][0]}, replay_log=os.path.join(d, "r.log"))
        self.assertIn("CAPABILITY_NOT_EXPORTED", r["reasons"])                  # discovered, ADMITTED, still not askable

    def test_mk03_available_needs_admission_export_and_a_recorded_connection(self):
        cap = {"capabilityId": "x.read", "state": "IMPLEMENTED", "maturity": "BUILDER_TESTED", "owner": "X"}
        gate = {"exported": {"x.read": {"kind": "READ"}}, "connectionState": "CONNECTED"}
        self.assertEqual(MK.rung(cap, {"admitted": None}, gate)["top"], "TESTED")           # connected but not admitted
        self.assertEqual(MK.rung(cap, {"admitted": "k"}, dict(gate, connectionState="NOT_CONFIGURED"))["top"], "ADMITTED")
        self.assertEqual(MK.rung(cap, {"admitted": "k"}, gate)["top"], "AVAILABLE")
        self.assertEqual(MK.rung(dict(cap, state="ARTIFACT_MISSING"), {"admitted": "k"}, gate)["top"], "BLOCKED")

    def test_pp01_every_passport_is_complete_and_consistent(self):
        for sid, p in S["passports"].items():
            with self.subTest(sid):
                for f in PP.STANDARD:
                    self.assertTrue(p[f].get("source") or p[f].get("why"), f)
                self.assertEqual(PP.validate(p, S), [])

    def test_pp02_an_inflated_passport_is_refused(self):
        p = copy.deepcopy(S["passports"]["CAPTAIN_MIND"])
        p["capabilities"]["value"]["captain_mind.self.audit"] = "PROVEN"
        p["capabilities"]["value"]["captain_mind.mind_control"] = "AVAILABLE"
        p["allowedAudiences"]["value"].append("WHITEBOXX")
        v = PP.validate(p, S)
        for code in ("CLAIMS_BEYOND_THE_MARKET", "CLAIMS_UNLISTED_CAPABILITY", "CLAIMS_UNALLOWED_AUDIENCE"):
            self.assertTrue(any(x.startswith(code) for x in v), (code, v))
        q = copy.deepcopy(S["passports"]["LION_BEAT"])
        q["identity"] = {"value": {"commit": "f" * 40}, "source": "forged"}
        self.assertIn("CLAIMS_IDENTITY_WITHOUT_ADMISSION", PP.validate(q, S))


if __name__ == "__main__":
    unittest.main()

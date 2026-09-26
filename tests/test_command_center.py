"""COLLECTION-X §003: every answer is evidence-derived and names its sources; a judgement is a STATED rule; a what-if
is a SIMULATION that changes nothing and never turns a write into an acceptance; an unknown question is UNKNOWN."""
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
from empire import command_center as CC, immune as IM, transport as T  # noqa: E402
from empire.state import build_state  # noqa: E402
from tests.test_transport import connect, fresh, keys, registry, state  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402

S = build_state(ROOT)
NOW = time.time()


class CommandCenter(unittest.TestCase):
    def test_cc01_every_standing_answer_names_its_sources_and_unknown_questions_stay_unknown(self):
        for q in ("what broke", "which evidence is getting stale", "which systems disagree", "biggest risk", "what can be connected"):
            with self.subTest(q):
                self.assertTrue(CC.ask(ROOT, S, q, now=NOW).get("sources"))
        self.assertEqual(CC.ask(ROOT, S, "will it rain tomorrow", now=NOW)["state"], "UNKNOWN")
        cbc = CC.can_be_connected(ROOT, S)["systems"]
        self.assertEqual(cbc["CAPTAIN_MIND"]["answer"], "CONNECTED")
        self.assertTrue(cbc["MIND"]["answer"].startswith("CANNOT"))              # a known reason is never UNKNOWN

    def test_cc02_the_biggest_risk_follows_its_stated_rule(self):
        r = CC.biggest_risk(S, NOW)
        self.assertTrue(r["rule"].startswith("RULE:"))
        self.assertEqual(r["biggest"]["id"], "SLOT-MIND-ADMITTED-ARTIFACT")      # holds back the most (2 blocks x 2 products)
        empty = copy.deepcopy(S); empty["slots"] = []; empty["claims"] = []
        self.assertEqual(CC.biggest_risk(empty, NOW)["state"], "UNKNOWN")

    def test_cc03_what_if_is_a_simulation_that_changes_nothing_and_never_accepts_a_write(self):
        before = json.dumps(S["gates"], sort_keys=True)
        r = CC.what_if_i_approve(S, "MIND", NOW)
        self.assertTrue(r["label"].startswith("SIMULATION"))
        self.assertEqual(json.dumps(S["gates"], sort_keys=True), before)
        self.assertTrue(all(w["kind"] == "READ" for w in r["wouldAcceptByContract"].values()))
        self.assertTrue(all("WRITE_REQUIRES_FOUNDER_DECISION" in v for c, v in r["wouldRefuse"].items() if S["gates"]["MIND"]["exported"][c]["kind"] == "WRITE"))
        self.assertIn("SLOT-MIND-ADMITTED-ARTIFACT", r["stillMissing"])
        self.assertEqual(CC.what_if_i_approve(S, "NO_SUCH_SYSTEM", NOW)["state"], "UNKNOWN")

    def test_cc04_broken_and_stale_follow_the_evidence_and_the_clock(self):
        d = tempfile.mkdtemp(prefix="cc-")
        self.addCleanup(shutil.rmtree, d, True)
        gates = state("gates.json"); gates = gates if isinstance(gates, list) else list(gates.values())
        base = next(g for g in gates if g["connectionState"] != "CONNECTED" and any(v["kind"] == "READ" for v in g["exported"].values()))
        cap = sorted(c for c, v in base["exported"].items() if v["kind"] == "READ")[0]
        g = connect(copy.deepcopy(base), cap); kd, ks = keys("LION_BEAT"); self.addCleanup(shutil.rmtree, kd, True)
        log = os.path.join(d, "replay.log")
        for i in range(6):
            k = T.build_kernel([g]); k.register(P.Peer(g["systemId"], "PRODUCT", cap))
            T.deliver_signed(g, T.sign_request(fresh({"requester": {"systemId": "LION_BEAT"}, "capability": "not.exported", "nonce": "P%d" % i, "apiVersion": "1.0.0"}),
                                               "LION_BEAT", ks["LION_BEAT"][1]), registry(), k, {"LION_BEAT": ks["LION_BEAT"][0]}, replay_log=log)
        IM.contain(log, IM.scan(log + ".blackbox", S))
        broke = CC.what_broke(S, runtime=log, now=NOW)
        self.assertEqual((broke["refusedDeliveries"], broke["quarantined"]), (6, ["LION_BEAT"]))
        later = CC.getting_stale(S, NOW + 3 * 24 * 3600)["evidence"]
        self.assertIn(("connection:CAPTAIN_MIND", "STALE"), {(e["claim"], e["freshness"]) for e in later})
        self.assertNotIn("connection:CAPTAIN_MIND", {e["claim"] for e in CC.getting_stale(S, NOW)["evidence"] if e["freshness"] == "STALE"})

    def test_cc05_disagreements_are_shown_with_both_sides(self):
        rows = CC.who_disagrees(S, NOW)["disagreements"]
        mind = next(r for r in rows if r.get("claim") == "review:MIND")
        self.assertEqual(mind["readiness.INDEPENDENT_ASSURANCE"], "PARTIAL")
        self.assertIn("NONE", mind["reviewStatus"])


if __name__ == "__main__":
    unittest.main()

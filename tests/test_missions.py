"""COLLECTION-X §019: a mission compiles before it runs (writes need a decision and can never be delivered), keeps
one identity across steps, records every step, ends PARTIALLY_COMPLETED when a step is unavailable (never COMPLETED,
never FAILED), and ends CONFLICT with every answer shown when systems disagree."""
import copy
import json
import os
import shutil
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import missions as M, transport as T  # noqa: E402
from empire.state import build_state  # noqa: E402
from tests.test_transport import connect, keys, state  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from umbrella.core import peers as P  # noqa: E402

S = build_state(ROOT)


class Missions(unittest.TestCase):
    def setUp(self):
        gates = state("gates.json")
        gates = gates if isinstance(gates, list) else list(gates.values())
        readers = [g for g in gates if any(v["kind"] == "READ" for v in g["exported"].values())]
        self.a, self.b = copy.deepcopy(readers[0]), copy.deepcopy(readers[1])
        self.ca = sorted(c for c, v in self.a["exported"].items() if v["kind"] == "READ")[0]
        self.cb = sorted(c for c, v in self.b["exported"].items() if v["kind"] == "READ")[0]
        connect(self.a, self.ca); connect(self.b, self.cb)
        self.gates = {self.a["systemId"]: self.a, self.b["systemId"]: self.b}
        d, self.k = keys("FOUNDER")
        self.addCleanup(shutil.rmtree, d, True)
        self.trust, self.log = {"FOUNDER": self.k["FOUNDER"][0]}, os.path.join(d, "replay.log")

    def kernel(self, answer_a="alpha", answer_b="alpha", connect_b=True):
        gs = [self.a, self.b if connect_b else dict(self.b, connectionState="NOT_CONFIGURED", connection=None)]
        k = T.build_kernel(gs)
        k.register(P.Peer(self.a["systemId"], "PRODUCT", self.ca, answer=answer_a))
        k.register(P.Peer(self.b["systemId"], "PRODUCT", self.cb, answer=answer_b))
        return k, {g["systemId"]: g for g in gs}

    def defn(self, **extra):
        steps = [{"id": "s1", "target": self.a["systemId"], "capability": self.ca, "question": "q"},
                 {"id": "s2", "target": self.b["systemId"], "capability": self.cb, "dependsOn": ["s1"], "question": "q"}]
        return dict({"id": "M-TEST", "steps": steps}, **extra)

    def run_(self, defn, k, gates):
        return M.run(S, defn, gates, k, "FOUNDER", self.k["FOUNDER"][1], self.trust, self.log)

    def test_mi01_a_mission_completes_with_one_identity_and_every_step_recorded(self):
        k, gates = self.kernel()
        r = self.run_(self.defn(), k, gates)
        self.assertEqual(r["state"], "COMPLETED")
        self.assertEqual({v["delivered"] for v in r["steps"].values()}, {True})
        with open(self.log + ".blackbox") as f:
            events = [json.loads(l).get("event") for l in f]
        self.assertEqual(events.count("MISSION_STEP"), 2)
        self.assertEqual(events[0], "MISSION_STARTED")
        self.assertEqual(events[-1], "MISSION_ENDED")

    def test_mi02_an_unavailable_step_ends_partially_completed_never_completed_never_failed(self):
        k, gates = self.kernel(connect_b=False)
        r = self.run_(self.defn(), k, gates)
        self.assertEqual(r["state"], "PARTIALLY_COMPLETED")
        self.assertEqual((r["steps"]["s1"]["state"], r["steps"]["s2"]["state"]), ("RESULT", "UNAVAILABLE"))

    def test_mi03_a_write_step_never_runs_and_a_dependent_of_a_failed_step_is_not_run(self):
        gs = state("gates.json")
        gs = gs if isinstance(gs, list) else list(gs.values())
        w = next((g, c) for g in gs for c, v in g["exported"].items() if v["kind"] == "WRITE")
        d = {"id": "M-W", "steps": [{"id": "w", "target": w[0]["systemId"], "capability": w[1], "founderDecisionId": "FAKE"}]}
        c = M.compile(S, d)
        self.assertFalse(c["valid"])
        self.assertTrue(any(p.startswith("NEEDS_FOUNDER_DECISION") for p in c["problems"]) and any(p.startswith("WRITE_NEVER_DELIVERED") for p in c["problems"]))
        k, gates = self.kernel()
        self.assertEqual(self.run_(d, k, {**gates, w[0]["systemId"]: w[0]})["state"], "NOT_STARTED")
        k, gates = self.kernel(connect_b=False)
        d3 = self.defn(); d3["steps"].append({"id": "s3", "target": self.a["systemId"], "capability": self.ca, "dependsOn": ["s2"]})
        self.assertEqual(self.run_(d3, k, gates)["steps"]["s3"]["state"], "NOT_RUN")

    def test_mi05_steps_that_wait_on_each_other_are_refused_before_anything_runs(self):
        d = self.defn()
        d["steps"][0]["dependsOn"] = ["s2"]                                   # s1 waits on s2, s2 waits on s1
        c = M.compile(S, d)
        self.assertFalse(c["valid"])
        self.assertTrue(any(p.startswith("DEADLOCK") for p in c["problems"]), c)
        k, gates = self.kernel()
        self.assertEqual(self.run_(d, k, gates)["state"], "NOT_STARTED")
        self.assertFalse(os.path.exists(self.log + ".blackbox"))                # nothing ran, nothing was recorded

    def test_mi04_disagreement_ends_in_conflict_with_every_answer_shown(self):
        k, gates = self.kernel(answer_a="alpha", answer_b="beta")
        r = self.run_(self.defn(), k, gates)
        self.assertEqual(r["state"], "CONFLICT")
        self.assertEqual(sorted(x["answer"] for x in r["conflicts"]["q"]["answers"]), ["alpha", "beta"])
        self.assertIn("never averaged", r["conflicts"]["q"]["rule"])


if __name__ == "__main__":
    unittest.main()

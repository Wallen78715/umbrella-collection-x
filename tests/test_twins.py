"""§011/§012/§025/§026: twin questions -- two ways of asking the same thing must not give materially contradictory
answers; decided is not technically complete; connected is not adapter-present; review-ready is not reviewed."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import cockpit, status_model as SM  # noqa: E402
from empire.journeys import founder_brief, founder_decisions  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)
Q = S["statusModel"]["questions"]


def brief_text(state):
    return " ".join(line["text"] if isinstance(line, dict) else str(line) for lines in founder_brief(state)["answers"].values() for line in lines)


class Twins(unittest.TestCase):
    def test_tw01_connected_is_not_adapter_present_in_any_view(self):
        gates = {sid for sid, g in S["gates"].items() if g["connectionState"] == "CONNECTED"}
        connected = {x["item"] for x in Q["WHAT IS CONNECTED?"]}
        adapters = {x["item"] for x in Q["WHICH ADAPTERS EXIST BUT ARE NOT CONNECTED?"]}
        self.assertEqual(connected, gates)
        self.assertEqual(connected & adapters, set())
        self.assertIn("MIND", adapters)                                              # an adapter exists; no connection
        text = brief_text(S)
        self.assertNotIn("No live connection exists between any two systems", text)  # the brief agrees with the gates
        none = copy.deepcopy(S)
        for g in none["gates"].values():
            g["connectionState"] = "NOT_CONFIGURED"
        self.assertIn("No live connection exists between any two systems", brief_text(none))

    def test_tw02_a_missing_artifact_is_never_a_decision(self):
        decisions = {x["id"] for x in Q["WHAT NEEDS MY DECISION?"]}
        slot_ids = {s["id"] for s in S["slots"]}
        self.assertEqual({d[2:] for d in decisions} & slot_ids, set())
        self.assertIn("SLOT-NEWER-EMPIRE-LINE", {x["id"] for x in Q["WHAT NEEDS MY ACTION?"]})     # decided (FR-T1-041) ...
        self.assertTrue(any(r["id"] == "FR-T1-041" and r["status"] == "CURRENT" for r in S["rulings"]))
        self.assertFalse(any("newer Empire line" in x["item"] for x in Q["WHAT NEEDS MY DECISION?"]))  # ... never re-asked

    def test_tw03_a_resolving_ruling_removes_the_question_and_nothing_else_does(self):
        self.assertIn("D-Q-CV-ROLE", {d["id"] for d in founder_decisions(S)})
        s2 = copy.deepcopy(S)
        s2["rulings"].append({"id": "FR-TEST", "status": "SUPERSEDED", "resolves": "Q-CV-ROLE"})
        self.assertIn("D-Q-CV-ROLE", {d["id"] for d in founder_decisions(s2)})       # a superseded ruling resolves nothing
        s2["rulings"].append({"id": "FR-TEST-2", "status": "CURRENT", "resolves": "Q-CV-ROLE"})
        self.assertNotIn("D-Q-CV-ROLE", {d["id"] for d in founder_decisions(s2)})

    def test_tw04_review_ready_proven_and_configured_never_overclaim(self):
        self.assertTrue(Q["IS IT INDEPENDENTLY REVIEWED?"][0]["item"].startswith("No."))
        self.assertTrue(all("builder" in x["how"].lower() for x in Q["WHAT HAS ACTUALLY BEEN PROVEN?"]))   # every proof names its builder
        self.assertIn("SLOT-PRODUCTION-FOUNDER-KEY", {x["id"] for x in Q["WHAT NEEDS MY ACTION?"]})
        for sid, v in S["statusModel"]["systems"].items():
            self.assertTrue(v["availability"].startswith("UNKNOWN"), sid)             # a snapshot never claims live
            self.assertTrue(v["tier"].startswith("UNKNOWN"), sid)                     # no Foundation claim without its definition

    def test_tw05_the_cockpit_shows_the_same_decisions_and_actions(self):
        html = cockpit.render(S)
        self.assertIn("Needs your action", html)
        for x in Q["WHAT NEEDS MY ACTION?"]:
            self.assertIn(cockpit.e(x["item"]) if hasattr(cockpit, "e") else x["item"][:40], html)
        self.assertIn("Commander Vault", html)


if __name__ == "__main__":
    unittest.main()

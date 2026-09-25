"""Incident and feed-queue branches the real estate never exercises (systematic sweep, FR-T1-033)."""
import copy
import unittest

from empire import census as C
from empire.fabric import detect_incidents, feed_queue

INP = C.load_inputs()


def reg(inp):
    return C.build_registry(inp)


def kinds(inp, systems=None):
    systems = systems or reg(inp)
    return [i["key"] for i in detect_incidents(inp, systems, C.build_capabilities(inp, systems))]


class IncidentBranchTests(unittest.TestCase):
    def test_stale_pin_only_when_the_pin_differs(self):
        inp = copy.deepcopy(INP)
        systems = reg(inp)
        cur = next(c for c in systems["MIND"]["candidates"] if c["label"] == "current")
        systems["MIND"]["pinnedByTrack2"]["commit"] = cur["commit"]
        self.assertFalse([k for k in kinds(inp, systems) if k.startswith("STALE_CANDIDATE")])
        systems["MIND"]["pinnedByTrack2"] = None
        self.assertFalse([k for k in kinds(inp, systems) if k.startswith("STALE_CANDIDATE")])
        self.assertTrue([k for k in kinds(inp) if k.startswith("STALE_CANDIDATE")])

    def test_lion_beat_incident_needs_the_candidate_4_note(self):
        inp = copy.deepcopy(INP)
        systems = reg(inp)
        systems["LION_BEAT"]["reportedByTrack2"]["notes"] = ["something else"]
        self.assertNotIn("STALE_METADATA:LION_BEAT", kinds(inp, systems))
        self.assertIn("STALE_METADATA:LION_BEAT", kinds(inp))

    def test_relay_incident_uses_captains_probe_even_when_a_newer_mind_probe_exists(self):
        inp = copy.deepcopy(INP)
        mind = copy.deepcopy(next(p for p in inp["probes"] if p["system"] == "MIND"))
        mind["at"] = "2099-01-01T00:00:00Z"
        inp["probes"].append(mind)
        self.assertIn("PROSE_MACHINE_DISAGREEMENT:CAPTAIN_MIND,MIND", kinds(inp))

    def test_no_captain_probe_means_no_relay_incident_and_no_crash(self):
        inp = copy.deepcopy(INP)
        inp["probes"] = [p for p in inp["probes"] if p["system"] != "CAPTAIN_MIND"]
        self.assertNotIn("PROSE_MACHINE_DISAGREEMENT:CAPTAIN_MIND,MIND", kinds(inp))


class FeedQueueBranchTests(unittest.TestCase):
    def q(self, systems, inp=INP):
        return {x["id"]: x for x in feed_queue(inp, systems)}

    def test_a_present_system_with_a_differently_named_repository_counts(self):
        systems = copy.deepcopy(reg(INP))
        c = copy.deepcopy(next(x for x in systems["MIND"]["candidates"] if x["label"] == "reviewed"))
        c.update(repositoryId="lion-empire", label="current")
        systems["LION_EMPIRE_HQ"].update(candidates=[c], admitted=c["identityKey"], admittedCandidate="hq-1", pendingSuccessor=None)
        self.assertEqual(self.q(systems)["2.6"]["status"], "PRESENT_ADMITTED")

    def test_own_bundle_message_only_when_a_candidate_exists(self):
        systems = copy.deepcopy(reg(INP))
        self.assertEqual(self.q(systems)["2.7"]["detail"], "only available inside another system's bundle")
        systems["CAPTAIN_MIND"]["candidates"] = []
        systems["CAPTAIN_MIND"]["admitted"] = None
        self.assertEqual((self.q(systems)["2.7"]["status"], self.q(systems)["2.7"]["detail"]), ("MISSING", "not supplied"))

    def test_duplicates_never_satisfy_a_slot(self):
        inp = copy.deepcopy(INP)
        for a in inp["artifacts"].values():
            if (a.get("classification") or {}).get("class") == "TRACK2_REFERENCE":
                a["classification"]["class"] = "DUPLICATE"
        self.assertEqual({x["id"]: x for x in feed_queue(inp, reg(INP))}["5.1"]["status"], "MISSING")


if __name__ == "__main__":
    unittest.main()

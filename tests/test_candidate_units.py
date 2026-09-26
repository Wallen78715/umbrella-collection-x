"""§101 document: every derived limitation must appear and disappear with its own cause (systematic sweep, FR-T1-033)."""
import copy
import unittest

from empire import candidate as cand
from empire.state import build_state

S = build_state()


def lims(s):
    return " || ".join(cand.known_limitations(s))


class LimitationCauseTests(unittest.TestCase):
    def test_no_connection_limit_follows_the_gates(self):
        none = copy.deepcopy(S)
        for g in none["gates"].values():
            g["connectionState"] = "NOT_CONFIGURED"
        self.assertIn("No standing connection", lims(none))
        conn = sorted(k for k, g in S["gates"].items() if g["connectionState"] == "CONNECTED")
        if conn:                                            # a connection names itself, its scope and its artifact
            self.assertNotIn("No standing connection", lims(S))
            self.assertIn("Standing connections exist only for %s" % ", ".join(conn), lims(S))
            self.assertIn("Every other Edge Gate is contract-only", lims(S))

    def test_relay_limit_follows_its_ruling(self):
        self.assertIn("relay is a SIMULATED", lims(S))
        s = copy.deepcopy(S)
        s["rulings"] = [r for r in s["rulings"] if r["id"] != "FR-T1-015"]
        self.assertNotIn("relay is a SIMULATED", lims(s))

    def test_synthesis_limit_follows_the_capability(self):
        self.assertIn("portfolio synthesis", lims(S))
        s = copy.deepcopy(S)
        next(c for c in s["capabilities"] if c["capabilityId"] == "mind.portfolio_synthesis")["state"] = "IMPLEMENTED"
        self.assertNotIn("portfolio synthesis", lims(s))
        s["capabilities"] = [c for c in s["capabilities"] if c["capabilityId"] != "mind.portfolio_synthesis"]
        self.assertNotIn("portfolio synthesis", lims(s))

    def test_missing_systems_limit_names_exactly_the_missing(self):
        line = next(x for x in cand.known_limitations(S) if "have no artifact" in x)
        missing = sorted(s for s, x in S["systems"].items() if not x["candidates"])
        self.assertTrue(line.startswith("%d systems have no artifact" % len(missing)), line)
        self.assertNotIn("LION_BEAT", line)                    # registered from the Master Archive
        self.assertNotIn("MIND,", line)

    def test_sovereignty_and_assurance_limits_follow_their_causes(self):
        s = copy.deepcopy(S)
        s["incidents"] = [i for i in s["incidents"] if i["kind"] != "SOVEREIGNTY_DEPENDENCY"]
        self.assertNotIn("Captain Mind can only be restored", lims(s))
        for x in s["systems"].values():
            x["readiness"]["INDEPENDENT_ASSURANCE"] = "INDEPENDENTLY_REVIEWED"
        self.assertNotIn("Builder-verified only", lims(s))
        self.assertIn("Builder-verified only", lims(S))


class DocumentTests(unittest.TestCase):
    def test_routes_are_exactly_the_contract_edges(self):
        doc = cand.build(dict(S, campaignSummary=None))
        edges = {(e["from"], e["to"]) for e in S["graph"]["edges"] if e["type"] == "MAY_REQUEST"}
        self.assertEqual({(r["from"], r["to"]) for r in doc["routeInventory"]}, edges)
        self.assertEqual(doc["missingSystems"], sorted(s for s, x in S["systems"].items() if not x["candidates"]))

    def test_checklist_status_per_mode(self):
        old = cand.ENDGAME
        try:
            cand.ENDGAME = (("a", "state/gates.json", "tests/test_gates.py", "CONTINUOUS"),
                            ("b", "state/gates.json", "tests/test_gates.py", "AT_FREEZE"),
                            ("c", "state/gates.json", "tests/test_gates.py", "PARTIAL"),
                            ("d", "state/gates.json", "tests/no_such_test.py", "CONTINUOUS"),
                            ("e", "state/nothing.json", "tests/test_gates.py", "CONTINUOUS"))
            got = {c["item"]: (c["status"], c["note"]) for c in cand.build(dict(S, campaignSummary=None))["endgameChecklist"]}
        finally:
            cand.ENDGAME = old
        self.assertEqual(got["a"], ("EVIDENCED", ""))
        self.assertEqual(got["b"], ("EVIDENCED_AT_FREEZE", "evidence/CANDIDATE-<n>-EVIDENCE.json"))
        self.assertEqual(got["c"][0], "PARTIAL")
        self.assertEqual(got["d"][0], "MISSING_EVIDENCE")                      # both the evidence AND its test must exist
        self.assertEqual(got["e"][0], "MISSING_EVIDENCE")

    def test_manifest_details(self):
        doc = cand.build(dict(S, campaignSummary=None))
        ev = {"_path": "e.json", "battery": {"command": "c", "result": "GREEN", "tests": 1},
              "mutation": {"method": "slices", "result": "1/1 KILLED"}, "cleanRoom": {"result": "ok"}}
        m = cand.package_manifest(doc, {"tag": "t", "branch": "b", "commit": "a" * 40, "tree": "b" * 40, "bundleSha256": "c" * 64}, ev)
        self.assertEqual(m["mutation"]["command"], "slices")                  # falls back to the recorded method
        self.assertFalse([a for a in m["exportedApis"] if a["surface"].endswith("__init__.py")])
        empty = dict(doc, onboardedSystems=[])
        self.assertIn("contract only):** none", cand.markdown(empty))


if __name__ == "__main__":
    unittest.main()

"""COLLECTION-X §004: the radar produces findings with evidence and changes nothing; cycles, orphans and missing
bridges are found; what it cannot detect it states."""
import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import radar as RD  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)


class Radar(unittest.TestCase):
    def test_rd01_findings_carry_evidence_and_the_radar_changes_nothing(self):
        before = json.dumps({k: S[k] for k in ("systems", "gates", "capabilities", "graph", "market")}, sort_keys=True, default=str)
        r = RD.scan(S)
        self.assertEqual(json.dumps({k: S[k] for k in ("systems", "gates", "capabilities", "graph", "market")}, sort_keys=True, default=str), before)
        for f in r["findings"]:
            self.assertTrue(f["kind"] and f["subject"] and f["evidence"])
        self.assertTrue(any("undocumented assumptions" in c for c in r["cannotDetect"]))
        self.assertTrue(any(f["kind"] == "DEAD_INTERFACE" and f["subject"] == "MIND" for f in r["findings"]))

    def test_rd02_cycles_orphans_and_missing_bridges_are_found(self):
        s = copy.deepcopy(S)
        s["graph"]["edges"] += [{"from": "A", "to": "B", "type": "REQUIRES"}, {"from": "B", "to": "A", "type": "REQUIRES"}]
        s["graph"]["edges"] = [e for e in s["graph"]["edges"] if not (e["type"] == "MAY_REQUEST" and e["to"] == "captain_mind.status")]
        s["graph"]["edges"].append({"from": "MIND", "to": "captain_mind.self.captain_vault", "type": "MAY_REQUEST", "deliverable": False})
        kinds = {(f["kind"], f["subject"]) for f in RD.scan(s)["findings"]}
        self.assertIn(("DEPENDENCY_CYCLE", "A -> B -> A"), kinds)
        self.assertIn(("ORPHANED_CAPABILITY", "captain_mind.status"), kinds)
        self.assertIn(("MISSING_BRIDGE", "MIND -> captain_mind.self.captain_vault"), kinds)


if __name__ == "__main__":
    unittest.main()

"""COLLECTION-X §001: every product has a card; every field is a VALUE with its source or UNKNOWN with its reason;
absence stays UNKNOWN (never defaulted, never read as permission); names never make anything frozen."""
import copy
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import collection_map as CM  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)
M = S["collectionMap"]


class CollectionMap(unittest.TestCase):
    def test_cm01_every_system_has_a_card_and_undeclared_products_are_named(self):
        self.assertEqual(sorted(M["products"]), sorted(S["systems"]))
        self.assertEqual(M["undeclared"]["COMMANDER_VAULT"]["state"], "NOT A DECLARED SYSTEM")

    def test_cm02_every_field_is_sourced_or_explained(self):
        for sid, card in M["products"].items():
            for k, v in card.items():
                if k == "unknowns":
                    continue
                with self.subTest(system=sid, field=k):
                    if v.get("state") == CM.UNKNOWN:
                        self.assertTrue(v.get("why"))
                    else:
                        self.assertTrue(v.get("source"))
            self.assertEqual(card["unknowns"], sorted(k for k, v in card.items() if isinstance(v, dict) and v.get("state") == CM.UNKNOWN))

    def test_cm03_absence_stays_unknown_and_names_prove_nothing(self):
        s = copy.deepcopy(S)
        sid = "LION_LAND"
        s["systems"][sid]["admitted"] = None                                        # no admitted candidate any more
        for c in s["systems"][sid]["candidates"]:
            c["candidateId"] = "lionland-FREEZE-final-frozen"                       # a name that SAYS frozen
        card = CM.build(s)["products"][sid]
        self.assertEqual(card["identity"]["state"], CM.UNKNOWN)                    # never defaulted to some candidate
        self.assertEqual(card["frozen"]["state"], CM.UNKNOWN)                      # a name is a label, not evidence
        s["graph"]["edges"] = [e for e in s["graph"]["edges"] if not (e["type"] == "MAY_NOT_WRITE" and e["from"] == "CAPTAIN_MIND")]
        self.assertEqual(CM.build(s)["products"]["CAPTAIN_MIND"]["forbidden"]["state"], CM.UNKNOWN)   # absence is not permission

    def test_cm04_the_map_agrees_with_the_gates_and_the_slots(self):
        for sid, card in M["products"].items():
            gate = S["gates"].get(sid) or {}
            if card["interfaces"].get("value"):
                self.assertEqual(card["interfaces"]["value"]["connectionState"], gate.get("connectionState"))
        self.assertTrue(any("SLOT-WHITEBOXX-REPRODUCIBLE-GATE" in b for b in M["products"]["WHITEBOXX"]["blockers"]["value"]))


if __name__ == "__main__":
    unittest.main()

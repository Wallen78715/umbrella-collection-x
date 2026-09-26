"""COLLECTION-X §021-§024: the three-brain prose never drifts from the machine; the WHITEBOXX bridge is specification
only; the Captain interface claims nothing beyond the market; Commander Vault's roles are modelled and NONE is chosen."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)
B = S["brains"]["brains"]
DOCS = os.path.join(ROOT, "docs", "collection-x")


def doc(name):
    with open(os.path.join(DOCS, name)) as f:
        return f.read()


class BrainsSpecs(unittest.TestCase):
    def test_bs01_the_three_brain_prose_matches_the_machine(self):
        text = doc("THREE-BRAINS.md")
        for sid in ("MIND", "WHITEBOXX", "CAPTAIN_MIND"):
            self.assertIn(B[sid]["truthCeiling"], text)
            for ceiling in B[sid]["authorityCeilings"]:
                self.assertIn(ceiling, text, (sid, ceiling))
        self.assertIn("%d exported" % B["MIND"]["exported"], text)
        self.assertEqual(B["WHITEBOXX"]["admitted"], False)                     # the prose says NOT admitted; the machine agrees
        self.assertIn("VACANT", " ".join(S["brains"]["overlaps"]).upper())

    def test_bs02_the_whiteboxx_bridge_is_specification_only(self):
        text = doc("WHITEBOXX-TRUST-BRIDGE-SPEC.md")
        self.assertIn("SPECIFICATION ONLY", text)
        self.assertIn("NOT a wallet", text)
        self.assertEqual(S["gates"]["WHITEBOXX"]["exported"], {})                 # nothing is exported, implemented or connected
        self.assertNotIn("whiteboxx.confirm", S["gates"]["WHITEBOXX"]["exported"])

    def test_bs03_the_captain_interface_claims_only_what_the_market_has(self):
        text = doc("CAPTAIN-INTERFACE.md")
        caps = re.findall(r"`(captain_mind\.[a-z_.]+)`", text)
        for c in caps:
            self.assertIn(c, S["market"]["capabilities"], c)
        self.assertIn("never delivers a WRITE", text)

    def test_bs04_commander_vault_roles_are_modelled_and_none_is_chosen(self):
        text = doc("COMMANDER-VAULT-ROLES.md")
        self.assertTrue(all("| %s." % r in text for r in "ABCD"))
        self.assertIn("NONE chosen", text)
        self.assertIn("Q-CV-ROLE", text)
        self.assertNotIn("COMMANDER_VAULT", S["systems"])                          # still not a declared system
        self.assertTrue(any(q["id"] == "Q-CV-ROLE" for q in S["openQuestions"]))    # the decision is still open


if __name__ == "__main__":
    unittest.main()

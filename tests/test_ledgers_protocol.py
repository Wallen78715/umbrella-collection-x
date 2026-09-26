"""COLLECTION-X §007/§034: the ledgers are derived and agree with the state; every refusal code the protocol document
names exists in the code that refuses."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)
L = S["ledgers"]


class LedgersProtocol(unittest.TestCase):
    def test_lp01_the_ledgers_agree_with_the_state(self):
        self.assertEqual(sorted(L["product"]), sorted(S["systems"]))
        self.assertEqual(L["bridge"]["connections"]["CAPTAIN_MIND"]["state"], "CONNECTED")
        self.assertEqual(len(L["bridge"]["requestPaths"]), sum(1 for e in S["graph"]["edges"] if e["type"] == "MAY_REQUEST"))
        self.assertIn("FR-T1-042", [r["id"] for r in L["decision"]["rulings"]])
        self.assertTrue(any(e["file"] == "INTEGRITY_EVENT-6.json" for e in L["incident"]["integrityEvents"]))
        self.assertIn("MIND.forbidden", L["unknown"]["cardFields"])
        self.assertIn("review:MIND", L["unknown"]["recordsThatDisagree"])

    def test_lp02_every_documented_refusal_code_exists_in_the_code(self):
        with open(os.path.join(ROOT, "docs", "collection-x", "BRIDGE-PROTOCOL.md")) as f:
            doc = f.read()
        codes = re.findall(r"[A-Z][A-Z_]{4,}", doc[doc.index("## Refusal codes"):doc.index("## What a bridge")])
        src = ""
        for name in ("transport.py", "edgegate.py", "safemode.py", "immune.py"):
            with open(os.path.join(ROOT, "empire", name)) as f:
                src += f.read()
        with open(os.path.join(ROOT, "vendor", "umbrella_track2", "umbrella", "core", "kernel.py")) as f:
            src += f.read()
        missing = [c for c in set(codes) if c not in src]
        self.assertEqual(missing, [], missing)


if __name__ == "__main__":
    unittest.main()

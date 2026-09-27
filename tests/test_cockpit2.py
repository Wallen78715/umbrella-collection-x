"""COLLECTION-X §030: the cockpit shows every product card with its unknowns listed, derives its connection sentence
from the state (no stale prose), and every simplified headline carries a tag that passes the presentation contract."""
import copy
import html
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import cockpit, present  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)
H = cockpit.render(S)


class Cockpit2(unittest.TestCase):
    def test_ck01_every_product_card_lists_its_unknowns(self):
        for sid, card in S["collectionMap"]["products"].items():
            with self.subTest(sid):
                self.assertIn("<h3>%s</h3>" % sid, H)
                self.assertIn("UNKNOWN (%d): %s" % (len(card["unknowns"]), html.escape(", ".join(card["unknowns"]))), H)
        self.assertIn("COMMANDER_VAULT: NOT A DECLARED SYSTEM", H)

    def test_ck02_the_connection_sentence_is_derived_not_stale_prose(self):
        self.assertIn("Connected (recorded, read-only): CAPTAIN_MIND", H)
        s = copy.deepcopy(S)
        s["gates"]["CAPTAIN_MIND"]["connectionState"] = "NOT_CONFIGURED"
        self.assertIn("No two systems are connected yet", cockpit.render(s))

    def test_ck04_the_cockpit_is_clock_free(self):
        import time
        from unittest import mock
        with mock.patch("time.time", lambda: time.time.__wrapped__() if hasattr(time.time, "__wrapped__") else 4102444800.0):   # year 2100
            later = cockpit.render(S)
        self.assertEqual(later, H)                                                  # the same snapshot renders the same page whatever the clock says

    def test_ck03_every_headline_passes_the_presentation_contract(self):
        block = H[H.index("Headlines, with their tags"):]
        lines = [html.unescape(re.sub("<[^>]+>", "", x)) for x in re.findall(r"<li>(.*?)</li>", block[:block.index("</section>")])]
        self.assertTrue(lines)
        for line in lines:
            v = present.validate(line)
            self.assertTrue(v["presentable"], (line, v["problems"]))
        self.assertIn("PROVEN needs independent verification: 0 capabilities have it", H)


if __name__ == "__main__":
    unittest.main()

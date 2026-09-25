"""§073-§076 contracts on SYNTHETIC records (no asset estate has been supplied)."""
import unittest

from empire.assets import (classify_asset, captain_registry, captain_canon, rights_state, check_translation,
                           CAPTAIN_ASSET_KINDS)
from empire.state import build_state
from empire.universe import captain_presentation, ContractRefused

DEC = {"D-ART-1": {"status": "CURRENT"}, "D-OLD": {"status": "SUPERSEDED"}}
IMG = {"name": "art/CAPTAIN_CANON_FINAL.png", "sha256": "a" * 64, "kind": "MEDIA"}


class AssetTests(unittest.TestCase):
    def test_a_file_name_never_makes_an_asset_canon(self):
        self.assertEqual(classify_asset(IMG, {}, DEC, [])["class"], "UNKNOWN_PROVENANCE")

    def test_canon_needs_a_current_decision_naming_these_bytes(self):
        ok = {IMG["sha256"]: {"class": "CANONICAL", "decisionId": "D-ART-1", "source": "asset-register.pdf"}}
        self.assertEqual(classify_asset(IMG, ok, DEC, [])["class"], "CANONICAL")
        for bad in ({"class": "CANONICAL", "decisionId": "D-OLD", "source": "x"},
                    {"class": "CANONICAL", "decisionId": "D-INVENTED", "source": "x"},
                    {"class": "CANONICAL", "decisionId": "D-ART-1"},
                    {"class": "BEST_EVER", "decisionId": "D-ART-1", "source": "x"}):
            self.assertEqual(classify_asset(IMG, {IMG["sha256"]: bad}, DEC, [])["class"], "UNKNOWN_PROVENANCE", bad)
        other = dict(IMG, sha256="b" * 64)               # same name, different bytes: not approved
        self.assertEqual(classify_asset(other, ok, DEC, [])["class"], "UNKNOWN_PROVENANCE")

    def test_captain_registry_and_canon(self):
        empty = captain_registry([], DEC, [])
        self.assertEqual({v["state"] for v in empty.values()}, {"CANON_REQUIRED"})
        self.assertEqual(set(empty), set(CAPTAIN_ASSET_KINDS))
        self.assertIsNone(captain_canon(empty, 1))
        recs = [{"kind": k, "sha256": c * 64, "source": "captain-bible.pdf", "decisionId": "D-ART-1"}
                for k, c in (("persona", "c"), ("model", "d"))]
        reg = captain_registry(recs + [{"kind": "voice", "sha256": "e" * 64, "source": "s", "decisionId": "D-OLD"}], DEC, [])
        self.assertEqual((reg["persona"]["state"], reg["model"]["state"], reg["voice"]["state"]),
                         ("APPROVED", "APPROVED", "CANON_REQUIRED"))
        canon = captain_canon(reg, 3)
        self.assertEqual(captain_presentation("LION_BEAT", {"captainId": "captain-commander", "version": 3}, canon)["version"], 3)
        with self.assertRaises(ContractRefused):
            captain_presentation("LION_BEAT", {"captainId": "captain-commander", "version": 3}, captain_canon(empty, 3))

    def test_rights_are_surfaced_never_created(self):
        rec = {"owner": "Lion Brand Studios", "license": "exclusive", "territories": ["NO", "SE"], "platforms": ["iOS"],
               "start": "2026-01-01", "end": "2027-12-31", "restrictions": ["advertising"], "source": "contract-17.pdf"}
        use = {"territory": "NO", "platform": "iOS", "date": "2026-09-25", "purpose": "game"}
        self.assertEqual(rights_state(rec, use)["state"], "CLEARED")
        self.assertEqual(rights_state(None, use)["state"], "UNKNOWN")
        self.assertEqual(rights_state(dict(rec, source=""), use)["state"], "UNKNOWN")
        self.assertEqual(rights_state(dict(rec, createdBy="MIND"), use)["state"], "UNKNOWN")
        for k, v in (("territory", "US"), ("platform", "Android"), ("date", "2028-01-01"), ("purpose", "advertising")):
            self.assertEqual(rights_state(rec, dict(use, **{k: v}))["state"], "NOT_CLEARED", k)

    def test_translation_cannot_alter_canon_names(self):
        src = "Captain Commander and My Lion dance through The Last Beach in Lion Beat."
        self.assertEqual(check_translation(src, "Captain Commander og My Lion danser gjennom The Last Beach i Lion Beat.", "nb"), [])
        v = check_translation(src, "Kaptein Kommandør og Min Løve danser gjennom Den Siste Stranden i Lion Beat.", "nb")
        self.assertEqual(len(v), 3)
        approved = {("The Last Beach", "nb"): "Den Siste Stranden"}
        v2 = check_translation(src, "Captain Commander og My Lion danser gjennom Den Siste Stranden i Lion Beat.", "nb", approved)
        self.assertEqual(v2, [])

    def test_approval_may_cite_a_current_ruling_but_not_a_superseded_one(self):
        rulings = [{"id": "FR-ART", "status": "CURRENT"}, {"id": "FR-OLD", "status": "SUPERSEDED"}]
        ok = {IMG["sha256"]: {"class": "REFERENCE", "decisionId": "FR-ART", "source": "s"}}
        self.assertEqual(classify_asset(IMG, ok, {}, rulings)["class"], "REFERENCE")
        old = {IMG["sha256"]: {"class": "REFERENCE", "decisionId": "FR-OLD", "source": "s"}}
        self.assertEqual(classify_asset(IMG, old, {}, rulings)["class"], "UNKNOWN_PROVENANCE")

    def test_a_later_invalid_record_does_not_unseat_an_approval(self):
        recs = [{"kind": "voice", "sha256": "e" * 64, "source": "s", "decisionId": "D-ART-1"},
                {"kind": "voice", "sha256": "f" * 64, "source": "", "decisionId": "D-ART-1"}]
        self.assertEqual(captain_registry(recs, DEC, [])["voice"]["state"], "APPROVED")

    def test_canon_captain_needs_persona_and_model(self):
        one = captain_registry([{"kind": "persona", "sha256": "c" * 64, "source": "s", "decisionId": "D-ART-1"}], DEC, [])
        self.assertIsNone(captain_canon(one, 1))

    def test_undocumented_rights_say_what_is_missing(self):
        rec = {"owner": "o", "license": "l", "territories": ["NO"], "platforms": ["iOS"], "start": "2026-01-01",
               "end": "2027-01-01", "restrictions": [], "source": ""}
        self.assertIn("source", rights_state(rec, {"territory": "NO"})["why"])

    def test_summary_counts_media_including_nested_archives(self):
        from empire.assets import summary
        inp = {"decisions": {"decisions": {}}, "rulings": {"rulings": []},
               "artifacts": {"a": {"inspection": {"entries": [{"name": "doc.md", "kind": "DOCUMENT", "sha256": "1" * 64},
                                                              {"name": "x.png", "kind": "MEDIA", "sha256": "2" * 64}],
                                                  "nested": {"in.zip": {"entries": [{"name": "y.png", "kind": "MEDIA",
                                                                                     "sha256": "3" * 64}]}}}}}}
        s = summary(inp)
        self.assertEqual(s["mediaFound"], 2)
        self.assertEqual(s["byClass"]["UNKNOWN_PROVENANCE"], 2)
        self.assertEqual(sum(s["byClass"].values()), 2)

    def test_estate_summary_today(self):
        a = build_state()["assets"]
        self.assertEqual(a["byClass"]["CANONICAL"], 0)
        self.assertEqual({v["state"] for v in a["captain"].values()}, {"CANON_REQUIRED"})
        self.assertEqual((a["rightsRecords"], a["approvedLocalizedForms"]), (0, 0))


if __name__ == "__main__":
    unittest.main()

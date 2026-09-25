"""EMPIRE-PACKAGE/1: the validator Track 2 will face, and Track 1's own package held to it."""
import copy
import os
import unittest

from empire.package_spec import validate, spec_markdown, FIELDS
from empire import candidate as cand
from empire.state import build_state

S = build_state()
DOC = cand.build(dict(S, campaignSummary={"hostileRefused": "16/16"}))
IDENT = {"tag": "track1-empire-01-candidate-X", "branch": "track1-empire-01", "commit": "a" * 40, "tree": "b" * 40,
         "bundleSha256": "c" * 64}
EV = {"_path": "evidence/CANDIDATE-X-EVIDENCE.json", "battery": {"command": "python3 scripts/battery.py --strict",
      "result": "GREEN", "tests": 200}, "mutation": {"command": "python3 scripts/mutation.py", "result": "81/81 KILLED"},
      "cleanRoom": {"result": "TRACK-1 BATTERY: GREEN"}}
GOOD = cand.package_manifest(DOC, IDENT, EV)


class PackageSpecTests(unittest.TestCase):
    def test_track1_package_passes_its_own_spec(self):
        self.assertEqual(validate(GOOD), [])
        self.assertEqual(GOOD["reviewState"], "BUILDER_VERIFIED_ONLY")

    def refused(self, change, text):
        m = copy.deepcopy(GOOD)
        change(m)
        v = validate(m)
        self.assertTrue(any(text in x for x in v), v)

    def test_refusals(self):
        self.refused(lambda m: m.pop("limitations"), "missing limitations")
        self.refused(lambda m: m.update(limitations=[]), "claiming no limits is refused")
        self.refused(lambda m: m["candidate"].update(commit="abc"), "candidate.commit")
        self.refused(lambda m: m["tests"].update(count=0), "ran nothing proves nothing")
        self.refused(lambda m: m["mutation"].update(result="80/81 KILLED"), "does not list them")
        self.refused(lambda m: m["mutation"].update(result="0/0 KILLED"), "n > 0")
        self.refused(lambda m: m.update(reviewState="INDEPENDENTLY_REVIEWED", reviewer=m["builder"]), "not the builder")
        self.refused(lambda m: m.update(spec="EMPIRE-PACKAGE/0"), "spec must be")
        self.refused(lambda m: m.update(exportedApis=[]), "exportedApis")

    def test_one_sided_omissions_are_each_refused(self):
        self.refused(lambda m: m["tests"].pop("evidence"), "command and an evidence pointer")
        self.refused(lambda m: m["tests"].pop("command"), "command and an evidence pointer")
        self.refused(lambda m: m.update(exportedApis=[{"surface": "empire/x.py"}]), "exportedApis")
        self.refused(lambda m: m.update(exportedApis=[{"kind": "library"}]), "exportedApis")
        self.refused(lambda m: m["recovery"].pop("verifiedBy"), "recovery needs")
        self.refused(lambda m: m["recovery"].pop("method"), "recovery needs")

    def test_listed_survivors_and_a_distinct_reviewer_are_admissible(self):
        m = copy.deepcopy(GOOD)
        m["mutation"].update(result="80/81 KILLED", survivors=["M07"])
        m.update(reviewState="INDEPENDENTLY_REVIEWED", reviewer="someone else")
        self.assertEqual(validate(m), [])

    def test_spec_document_lists_every_field(self):
        md = spec_markdown()
        for k in FIELDS:
            self.assertIn("`%s`" % k, md)


class CandidateDocTests(unittest.TestCase):
    def test_every_endgame_item_has_evidence(self):
        self.assertEqual(len(DOC["endgameChecklist"]), 16)
        self.assertFalse([c for c in DOC["endgameChecklist"] if c["status"] == "MISSING_EVIDENCE"])

    def test_missing_evidence_is_reported(self):
        old = cand.ENDGAME
        try:
            cand.ENDGAME = old + (("imaginary campaign", "state/nothing-here.json", "tests/test_nothing.py", "CONTINUOUS"),)
            doc = cand.build(dict(S, campaignSummary=None))
            self.assertEqual(doc["endgameChecklist"][-1]["status"], "MISSING_EVIDENCE")
        finally:
            cand.ENDGAME = old

    def test_limitations_are_derived_and_disappear_with_their_cause(self):
        self.assertTrue(any("Checksum pending" in x for x in DOC["knownLimitations"]))
        s = copy.deepcopy(S)
        for sysrec in s["systems"].values():
            for c in sysrec["candidates"]:
                if c["hashAnchor"] == "CHECKSUM_PENDING_VERIFICATION":
                    c["hashAnchor"] = "EXTERNAL_VERIFIED"
        self.assertFalse(any("Checksum pending" in x for x in cand.known_limitations(s)))


if __name__ == "__main__":
    unittest.main()

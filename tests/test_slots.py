"""§013: every missing artefact has a first-class slot whose status is DERIVED from evidence -- a development key never
fills the production-key slot, a builder's own review never fills the independent-review slot, and no definition
carries a status of its own."""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import slots as SL  # noqa: E402
from empire.state import build_state  # noqa: E402

S = build_state(ROOT)


def by_id(st, root):
    return {s["id"]: s for s in SL.derive(st, root)}


class Slots(unittest.TestCase):
    def scratch(self, files):
        d = tempfile.mkdtemp(prefix="slots-")
        self.addCleanup(shutil.rmtree, d, True)
        for rel in ("data/slots/SLOTS.json",):
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, rel), os.path.join(d, rel))
        os.symlink(os.path.join(ROOT, "vendor"), os.path.join(d, "vendor"))
        for rel, obj in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            with open(os.path.join(d, rel), "w") as f:
                json.dump(obj, f)
        return d

    def test_sl01_definitions_are_complete_and_carry_no_status(self):
        with open(os.path.join(ROOT, "data", "slots", "SLOTS.json")) as f:
            defs = json.load(f)["slots"]
        self.assertEqual(len({d["id"] for d in defs}), len(defs))
        for d in defs:
            self.assertEqual([k for k in SL.REQUIRED if not d.get(k)], [], d["id"])
            self.assertNotIn("status", d)                                          # a status is derived, never written

    def test_sl02_a_development_key_never_fills_the_production_slot(self):
        key = {"publicKey": "707a9b8838d0c57ff369ad2ae59619ba292773200b03ad52c82d7b6dc1bde1d2", "keyId": "edd6302ce7817237",
               "source": "test fixture standing in for the Founder's ceremony"}
        sourceless = self.scratch({"data/founder/production-key.json": {"keys": [{"publicKey": key["publicKey"], "state": "ACTIVE"}]}})
        self.assertEqual(by_id(S, sourceless)["SLOT-PRODUCTION-FOUNDER-KEY"]["status"], "FOUNDER_ACTION_PENDING")   # malformed never fills
        dev = self.scratch({"data/founder/production-key.json": {"keys": [dict(key, state="DEV_INTEGRATION")]}})
        self.assertEqual(by_id(S, dev)["SLOT-PRODUCTION-FOUNDER-KEY"]["status"], "FOUNDER_ACTION_PENDING")
        prod = self.scratch({"data/founder/production-key.json": {"keys": [dict(key, state="ACTIVE")]}})
        self.assertEqual(by_id(S, prod)["SLOT-PRODUCTION-FOUNDER-KEY"]["status"], "SATISFIED")
        self.assertEqual(by_id(S, self.scratch({}))["SLOT-PRODUCTION-FOUNDER-KEY"]["status"], "FOUNDER_ACTION_PENDING")

    def test_sl03_the_builder_can_never_be_its_own_independent_reviewer(self):
        mine = self.scratch({"data/review/independent-review.json": {"reviewer": "umbrella-empire-builder (Claude Opus 5.5)",
                                                                        "independentOfBuilder": True, "reportSha256": "ab" * 32}})
        self.assertEqual(by_id(S, mine)["SLOT-INDEPENDENT-REVIEW"]["status"], "EXTERNAL_PENDING")
        other = self.scratch({"data/review/independent-review.json": {"reviewer": "A. Reviewer, external firm",
                                                                         "independentOfBuilder": True, "reportSha256": "ab" * 32}})
        self.assertEqual(by_id(S, other)["SLOT-INDEPENDENT-REVIEW"]["status"], "SATISFIED")

    def test_sl05_a_bridge_port_never_claims_ready_without_its_artifact(self):
        bare = self.scratch({"data/ports/LION_BEAT.json": {"status": "READY", "note": "adapter written"}})           # a claim, no artifact
        self.assertEqual(by_id(S, bare)["SLOT-LION-BEAT-PLAYER-PORT"]["status"], "WAITING_ON_PRODUCT_WRITER")
        half = self.scratch({"data/ports/LION_BEAT.json": {"artifactSha256": "ab" * 32}})                             # bytes without identity
        self.assertEqual(by_id(S, half)["SLOT-LION-BEAT-PLAYER-PORT"]["status"], "WAITING_ON_PRODUCT_WRITER")
        full = self.scratch({"data/ports/LION_BEAT.json": {"artifactSha256": "ab" * 32, "identity": {"commit": "c" * 40, "tree": "d" * 40}}})
        self.assertEqual(by_id(S, full)["SLOT-LION-BEAT-PLAYER-PORT"]["status"], "SATISFIED")
        empty = self.scratch({})
        os.makedirs(os.path.join(empty, "data", "external"))                                                           # an adapter folder, no record
        self.assertEqual(by_id(S, empty)["SLOT-EXTERNAL-CREDENTIALS"]["status"], "EXTERNAL_PENDING")

    def test_sl04_the_real_slots_say_only_what_the_evidence_shows(self):
        s = {x["id"]: x for x in S["slots"]}
        self.assertEqual(s["SLOT-WHITEBOXX-REPRODUCIBLE-GATE"]["status"], "WAITING_ON_PRODUCT_WRITER")
        self.assertEqual(s["SLOT-MIND-ADMITTED-ARTIFACT"]["status"], "MISSING")
        self.assertEqual(s["SLOT-PRODUCTION-FOUNDER-KEY"]["status"], "FOUNDER_ACTION_PENDING")
        self.assertEqual(s["SLOT-INDEPENDENT-REVIEW"]["status"], "EXTERNAL_PENDING")
        self.assertEqual(s["SLOT-NEWER-EMPIRE-LINE"]["status"], "MISSING")
        self.assertEqual(s["SLOT-NON-LINUX-PROOF"]["status"], "VERIFICATION_LIMITATION")
        self.assertTrue(all(x["status"] != "SATISFIED" for x in S["slots"]))          # nothing is filled today
        self.assertTrue(all(x["wording"].startswith(x["artifact"]) for x in S["slots"]))


if __name__ == "__main__":
    unittest.main()

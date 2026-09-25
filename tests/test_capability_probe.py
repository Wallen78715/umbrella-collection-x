"""Capability probe against STUB MINDs, and its separation from admission (FR-T1-034)."""
import copy
import os
import shutil
import tempfile
import unittest

from empire.capability_probe import probe
from empire import census as C
from tests.helpers import make_repo, make_bundle

STUB = r'''
class SourceFormatNotRegistered(Exception):
    pass
class MindPlatform:
    def __init__(self, root, universe):
        pass
    def ingest(self, text, fmt="fountain", name=None):
        if fmt != "fountain" and %(refuse)s:
            raise SourceFormatNotRegistered(fmt)
        return {"truth": "OBSERVATION", "scenes": %(scenes)d, "characters_created": %(chars)r}
    def report(self, kind):
        if kind == "%(broken)s":
            raise RuntimeError("report broke")
        return {"truth": %(truth)r}
'''


class CapabilityProbeTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def stub(self, name, refuse=True, scenes=3, chars=("ARNE", "THE WOMAN", "MAYA"), broken="", truth="DERIVED_VIEW"):
        src = STUB % {"refuse": refuse, "scenes": scenes, "chars": list(chars), "broken": broken, "truth": truth}
        ids = make_repo(os.path.join(self.d, name), {"mind_universe/__init__.py": "", "mind_universe/platform.py": src}, tag="pin")
        b = make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle"))
        return probe(b, {"ref": "pin", "commit": ids["commit"], "tree": ids["tree"]}, self.d)

    def test_honest_mind_is_exercised(self):
        r = self.stub("ok")
        self.assertEqual((r["state"], r["exercised"], r["discrepancies"]), ("EXERCISED", "7/7", []))
        self.assertEqual(r["kind"], "CAPABILITY_PROBE")

    def test_a_broken_or_unlabelled_operation_is_a_failure(self):
        self.assertEqual(self.stub("broken", broken="continuity")["state"], "CAPABILITY_FAILURE")
        self.assertEqual(self.stub("nolabel", truth=None)["state"], "CAPABILITY_FAILURE")
        self.assertEqual(self.stub("scenes", scenes=2)["state"], "CAPABILITY_FAILURE")

    def test_accepting_an_unknown_format_is_a_failure(self):
        r = self.stub("lax", refuse=False)
        self.assertEqual(r["state"], "CAPABILITY_FAILURE")
        self.assertIn("refusesUnknownFormat", r["why"])

    def test_a_vanished_declared_limitation_is_a_discrepancy_not_a_failure(self):
        r = self.stub("linked", chars=("ARNE", "MAYA"))
        self.assertEqual(r["state"], "EXERCISED")
        self.assertEqual(r["discrepancies"], ["declared limitation no longer observed: genericRoleNotLinkedToLaterName"])
        self.assertIn("soundEffectIsNotACharacter", r["limitations"])
        self.assertFalse(self.stub("bang", chars=("ARNE", "THE WOMAN", "MAYA", "BANG"))["limitations"]["soundEffectIsNotACharacter"])


class CapabilityWiringTests(unittest.TestCase):
    def test_exercised_evidence_reaches_the_census_for_matching_operations_only(self):
        inp = C.load_inputs()
        caps = {c["capabilityId"]: c for c in C.build_capabilities(inp, C.build_registry(inp))}
        self.assertEqual(caps["mind.ingest"]["exercised"]["state"], "EXERCISED")
        self.assertEqual(len(caps["mind.report"]["exercised"]["ops"]), 6)
        self.assertNotIn("exercised", caps["mind.anchor"])                    # not exercised, not claimed
        self.assertEqual(caps["mind.ingest"]["state"], "IMPLEMENTED")         # exercising never promotes the state

    def test_an_inconsistent_record_cannot_claim_an_unlabelled_operation(self):
        inp = copy.deepcopy(C.load_inputs())
        inp["capabilityProbes"][0]["ops"]["report.clock"]["truth"] = None          # EXERCISED on paper, unlabelled in fact
        caps = {c["capabilityId"]: c for c in C.build_capabilities(inp, C.build_registry(inp))}
        self.assertNotIn("exercised", caps["mind.report"])
        self.assertIn("exercised", caps["mind.ingest"])
        inp["capabilityProbes"][0]["ops"]["ingest"]["ok"] = False                 # labelled but failed
        caps = {c["capabilityId"]: c for c in C.build_capabilities(inp, C.build_registry(inp))}
        self.assertNotIn("exercised", caps["mind.ingest"])

    def test_a_failed_probe_adds_nothing(self):
        inp = copy.deepcopy(C.load_inputs())
        for p in inp["capabilityProbes"]:
            p["state"] = "CAPABILITY_FAILURE"
        caps = {c["capabilityId"]: c for c in C.build_capabilities(inp, C.build_registry(inp))}
        self.assertNotIn("exercised", caps["mind.ingest"])

    def test_capability_probes_never_change_admission(self):
        inp = copy.deepcopy(C.load_inputs())
        base = C.build_registry(inp)["MIND"]["admitted"]
        inp["capabilityProbes"] = []
        self.assertEqual(C.build_registry(inp)["MIND"]["admitted"], base)
        self.assertFalse([p for p in inp["probes"] if p.get("kind") == "CAPABILITY_PROBE"])   # kept apart on disk


if __name__ == "__main__":
    unittest.main()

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
            raise %(exc)s(fmt)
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

    def stub(self, name, refuse=True, scenes=3, chars=("ARNE", "THE WOMAN", "MAYA"), broken="", truth="DERIVED_VIEW",
             exc="SourceFormatNotRegistered"):
        src = STUB % {"refuse": refuse, "scenes": scenes, "chars": list(chars), "broken": broken, "truth": truth, "exc": exc}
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

    def test_a_crash_is_not_a_refusal(self):
        r = self.stub("crash", exc="TypeError")                                    # an unrelated error, not MIND's refusal
        self.assertEqual(r["state"], "CAPABILITY_FAILURE")
        self.assertIn("refusesUnknownFormat (TypeError)", r["why"])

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
        mind = next(p for p in inp["capabilityProbes"] if p["system"] == "MIND")
        mind["ops"]["report.clock"]["truth"] = None                                # EXERCISED on paper, unlabelled in fact
        caps = {c["capabilityId"]: c for c in C.build_capabilities(inp, C.build_registry(inp))}
        self.assertNotIn("exercised", caps["mind.report"])
        self.assertIn("exercised", caps["mind.ingest"])
        mind["ops"]["ingest"]["ok"] = False                                        # labelled but failed
        caps = {c["capabilityId"]: c for c in C.build_capabilities(inp, C.build_registry(inp))}
        self.assertNotIn("exercised", caps["mind.ingest"])

    def test_a_failed_probe_adds_nothing(self):
        inp = copy.deepcopy(C.load_inputs())
        for p in inp["capabilityProbes"]:
            p["state"] = "CAPABILITY_FAILURE"
        caps = {c["capabilityId"]: c for c in C.build_capabilities(inp, C.build_registry(inp))}
        self.assertNotIn("exercised", caps["mind.ingest"])

    def test_captain_behaviours_are_marked_exercised(self):
        inp = C.load_inputs()
        caps = {c["capabilityId"]: c for c in C.build_capabilities(inp, C.build_registry(inp))}
        for name in ("identity_persistence", "audit", "planning", "memory_core"):
            self.assertEqual(caps["captain_mind.self." + name]["exercised"]["state"], "EXERCISED", name)
        self.assertNotIn("exercised", caps["captain_mind.self.captain_voice"])        # NOT CONNECTED: never exercised
        cap = next(p for p in inp["capabilityProbes"] if p["system"] == "CAPTAIN_MIND")
        self.assertEqual(cap["refusals"], {"founderSpeechNotStoredAsFact": True, "onlyFounderPromotesToFact": True,
                                           "tamperedAuditDetected": True})

    def test_capability_probes_never_change_admission(self):
        inp = copy.deepcopy(C.load_inputs())
        base = C.build_registry(inp)["MIND"]["admitted"]
        inp["capabilityProbes"] = []
        self.assertEqual(C.build_registry(inp)["MIND"]["admitted"], base)
        self.assertFalse([p for p in inp["probes"] if p.get("kind") == "CAPABILITY_PROBE"])   # kept apart on disk


if __name__ == "__main__":
    unittest.main()


CAPTAIN_STUB = {
    "captain_mind/__init__.py": "",
    "captain_mind/audit.py": r'''
import json, os
class AuditIntegrityError(Exception):
    pass
class AuditLedger:
    def __init__(self, path):
        self.path = path
    def append(self, rec):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "a") as f:
            f.write(json.dumps(rec) + "\n")
    def entries(self):
        return [json.loads(l) for l in open(self.path)] if os.path.exists(self.path) else []
    def verify_chain(self):
        e = self.entries()
        if %(detect)s and any(x.get("event") != "CAPTAIN_BOOT" for x in e):
            raise AuditIntegrityError("tampered")
        return len(e)
''',
    "captain_mind/memory.py": r'''
class MemoryAuthorityError(Exception):
    pass
class MemoryValidationError(Exception):
    pass
class Memory:
    def __init__(self):
        self.n = 0
    def create(self, subject, content, memory_type, domain):
        if memory_type == "FACT" and %(refuse_fact)s:
            raise MemoryValidationError("founder speech is not a fact")
        self.n += 1
        return {"memory_id": "m%%d" %% self.n, "memory_type": memory_type}
    def promote_to_fact(self, mid, actor="EBRAHIM", verification_reference=""):
        if actor != "EBRAHIM" and %(founder_only)s:
            raise MemoryAuthorityError("only the Founder")
        return {"memory_type": "FACT"}
''',
    "captain_mind/kernel.py": r'''
import json, os
from .audit import AuditLedger
from .memory import Memory
class _Id:
    def __init__(self, root):
        p = os.path.join(root, "id.json")
        d = json.load(open(p)) if os.path.exists(p) else {"id": "cap-1", "boots": 0}
        d["boots"] += 1
        if not %(persist)s:
            d["id"] = "cap-%%d" %% d["boots"]
        json.dump(d, open(p, "w"))
        self.captain_id, self.boot_count = d["id"], d["boots"]
class _Planner:
    def plan(self, text):
        return [{"step": "concept", "capability": "planning"}] + (
            [{"step": "produce", "capability": "hollywood_zero.production"}] if %(hz_plan)s else [])
    def interpret(self, text):
        return {"needed_capabilities": ["planning"] + (["hollywood_zero.production"] if %(hz_need)s else [])}
class _Brain:
    def provider_for(self, kind):
        return _Planner()
class CaptainMind:
    def __init__(self, root):
        self.identity = _Id(root)
        self.audit = AuditLedger(os.path.join(root, "var", "audit.jsonl"))
        self.audit.append({"event": "CAPTAIN_BOOT"})
        self.brain = _Brain()
        self.memory = Memory()
''',
}


class CaptainCapabilityProbeTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_stub(self, name, **kw):
        from empire.capability_probe import probe_captain
        v = dict(detect=True, refuse_fact=True, founder_only=True, persist=True, hz_plan=True, hz_need=True)
        v.update(kw)
        files = {k: s % v for k, s in CAPTAIN_STUB.items()}
        ids = make_repo(os.path.join(self.d, name), files, tag="pin")
        b = make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle"))
        return probe_captain(b, {"ref": "pin", "commit": ids["commit"], "tree": ids["tree"]}, self.d)

    def test_honest_captain_is_exercised(self):
        r = self.run_stub("ok")
        self.assertEqual((r["state"], r["exercised"]), ("EXERCISED", "5/5"), r.get("why"))
        self.assertTrue(all(r["refusals"].values()))

    def test_a_plan_that_hides_its_unconnected_dependency_fails(self):
        ok = self.run_stub("hz-ok")
        self.assertTrue(ok["ops"]["planning"]["namesUnconnectedDependency"])
        self.assertEqual(ok["ops"]["planning"]["steps"], 2)
        for name, kw in (("hz-plan", {"hz_plan": False}), ("hz-need", {"hz_need": False})):
            r = self.run_stub(name, **kw)
            self.assertEqual(r["state"], "CAPABILITY_FAILURE", name)
            self.assertIn("planning", r["why"], name)
        self.assertFalse(self.run_stub("hz-need2", hz_need=False)["ops"]["planning"]["namesUnconnectedDependency"])

    def test_an_unrelated_crash_never_counts_as_a_captain_refusal(self):
        r = self.run_stub("crashy", refuse_fact="(1/0)")                           # ZeroDivisionError instead of refusing
        self.assertEqual(r["state"], "CAPABILITY_FAILURE")
        self.assertIn("founderSpeechNotStoredAsFact (ZeroDivisionError)", r["why"])

    def test_each_broken_behaviour_or_refusal_fails_the_probe(self):
        for name, kw, part in (("tamper", {"detect": False}, "tamperedAuditDetected"),
                               ("fact", {"refuse_fact": False}, "founderSpeechNotStoredAsFact"),
                               ("promote", {"founder_only": False}, "onlyFounderPromotesToFact"),
                               ("amnesia", {"persist": False}, "identity_persistence")):
            r = self.run_stub(name, **kw)
            self.assertEqual(r["state"], "CAPABILITY_FAILURE", name)
            self.assertIn(part, r["why"], name)

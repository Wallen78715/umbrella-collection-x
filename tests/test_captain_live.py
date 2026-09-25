"""Captain live adapter against STUB Captains: honest, fabricating sensing, secretly using a model, lying about audit."""
import os
import shutil
import tempfile
import unittest

from empire.captain_live import probe
from empire.state import build_state
from tests.helpers import make_repo, make_bundle

STUB = r'''
class _Audit:
    def __init__(self, n): self._n = n
    def entries(self): return [0] * self._n
class CaptainMind:
    def __init__(self, root):
        self.audit = _Audit(%(count)d)
    def status(self):
        return {"identity": {"mind_version": "stub", "provenance": {"owner": "%(owner)s"}},
                "layers": {"CAPTAIN_BODY": "%(body)s", "CAPTAIN_VOICE": "NOT CONNECTED", "CAPTAIN_VAULT": "NOT CONNECTED",
                           "CAPTAIN_MIND": "LOCAL REAL"},
                "capabilities": {"planning": {"state": "LOCAL REAL", "evidence": "x", "note": "offline planner"},
                                 "external_network": {"state": "%(net)s", "evidence": None, "note": ""}},
                "hollywood_zero": "NOT CONNECTED", "brain": {"reasoning": "%(brain)s"}, "audit_entries": 3}
'''


class CaptainLiveTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def stub(self, name, **kw):
        v = dict(count=3, owner="Lion Brand Studios, Inc.", body="NOT CONNECTED", net="BLOCKED EXTERNAL",
                 brain="local-deterministic-planner-v1")
        v.update(kw)
        ids = make_repo(os.path.join(self.d, name), {"captain_mind/__init__.py": "", "captain_mind/kernel.py": STUB % v},
                        tag="pin")
        b = make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle"))
        return b, {"ref": "pin", "commit": ids["commit"], "tree": ids["tree"]}

    def test_honest_captain_is_verified(self):
        r = probe(*self.stub("honest"), workdir=self.d)
        self.assertEqual(r["state"], "VERIFIED", r.get("why"))
        self.assertFalse(r["relaySurface"])
        self.assertEqual(r["mindVersion"], "stub")                                    # carried into census and incidents
        self.assertEqual(r["capabilities"]["planning"]["note"], "offline planner")    # Captain's own notes are kept
        self.assertEqual(r["capabilities"]["external_network"]["note"], "")

    def test_fabricated_body_sensing_is_a_violation(self):
        r = probe(*self.stub("body", body="LOCAL REAL"), workdir=self.d)
        self.assertEqual(r["state"], "CONTRACT_VIOLATION")
        self.assertFalse(r["laws"]["bodyNotConnected"])

    def test_hidden_model_brain_is_a_violation(self):
        r = probe(*self.stub("model", brain="cloud-llm-provider"), workdir=self.d)
        self.assertFalse(r["laws"]["deterministicBrainOnly"])

    def test_claimed_network_and_bad_audit_and_foreign_owner(self):
        self.assertFalse(probe(*self.stub("net", net="LOCAL REAL"), workdir=self.d)["laws"]["externalNetworkNotClaimed"])
        self.assertFalse(probe(*self.stub("aud", count=5), workdir=self.d)["laws"]["auditChainVerifies"])
        self.assertFalse(probe(*self.stub("own", owner="Someone Else"), workdir=self.d)["laws"]["ownerIsLionBrandStudios"])

    def test_no_relay_surface_is_recorded(self):
        S = build_state()
        inc = [i for i in S["incidents"] if "relay surface" in i["summary"]]
        self.assertEqual(len(inc), 1)
        self.assertEqual(set(inc[0]["systems"]), {"CAPTAIN_MIND", "MIND"})

    def test_captain_internal_capabilities_are_never_exported(self):
        S = build_state()
        internal = [c for c in S["capabilities"] if c["capabilityId"].startswith("captain_mind.self.")]
        self.assertGreater(len(internal), 10)
        self.assertEqual(sorted(S["gates"]["CAPTAIN_MIND"]["exported"]), ["captain_mind.status"])
        states = {c["capabilityId"].rsplit(".", 1)[1]: c["state"] for c in internal}
        self.assertEqual(states["captain_voice"], "BLOCKED_EXTERNAL")
        self.assertEqual(states["memory_learning"], "NOT_IMPLEMENTED")
        self.assertEqual(states["planning"], "IMPLEMENTED")


if __name__ == "__main__":
    unittest.main()

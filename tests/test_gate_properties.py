"""H17: Edge Gate invariants over random combinations, checked against an independent restatement of the contract
(differential testing, FR-T1-036). The sweep proves each condition is tested; this proves the conditions COMBINE."""
import copy
import random
import unittest

from empire.edgegate import evaluate
from empire.state import build_state
from empire import truth

S = build_state()
GATES, REG = S["gates"], S["systems"]
TRUTHS = list(truth.EPISTEMIC) + ["BOGUS_STATE"]


def admitted(sid):
    return REG[sid]["admitted"]


def oracle(gate, req, decisions, grants):
    """The contract, restated independently: every reason a request must be refused for."""
    why = set()
    r = req["requester"]
    sid, key = r.get("systemId"), r.get("identityKey")
    if sid != "FOUNDER":
        s = REG.get(sid)
        if s is None:
            why.add("UNKNOWN_REQUESTER")
        elif not s.get("empireParticipant", True):
            why.add("NOT_AN_EMPIRE_PARTICIPANT")
        elif not s["candidates"]:
            why.add("REQUESTER_ARTIFACT_MISSING")
        elif s.get("admitted") is None:
            why.add("REQUESTER_NOT_ADMITTED")
        elif key != s["admitted"]:
            why.add("CANDIDATE_NOT_ADMITTED" if key in {c["identityKey"] for c in s["candidates"]} else "SPOOFED_IDENTITY")
    if gate["identity"] is None:
        why.add("TARGET_ARTIFACT_MISSING")
    cap = gate["exported"].get(req["capability"])
    if cap is None:
        why.add("CAPABILITY_NOT_EXPORTED")
    elif cap["kind"] == "WRITE" and sid != gate["systemId"]:
        d = decisions.get(req.get("founderDecisionId") or "")
        ok = bool(d) and d["status"] == "CURRENT" and gate["systemId"] in d["systems"] and req["capability"] in d["capabilities"]
        if not ok:
            why.add("WRITE_REQUIRES_FOUNDER_DECISION")
    api = gate["schemaVersions"].get("platformApi")
    if api:
        a, b = (req.get("apiVersion") or "").split("."), api.split(".")
        good = len(a) == 3 and all(x.isdigit() for x in a) and a[0] == b[0] and int(a[1]) <= int(b[1])
        if not good:
            why.add("VERSION_INCOMPATIBLE")
    wanted = req.get("wantsTruthState", gate["truthCeiling"])
    if wanted not in truth.EPISTEMIC:
        why.add("UNKNOWN_TRUTH_STATE")
    elif truth.EPISTEMIC.index(wanted) > truth.EPISTEMIC.index(gate["truthCeiling"]):
        why.add("ABOVE_TRUTH_CEILING")
    if "CHILD_DATA" in (req.get("dataClasses") or []):
        if not (gate["privacy"]["acceptsChildData"] and REG.get(sid, {}).get("childFacing")
                and grants.get((sid, gate["systemId"], "CHILD_DATA"))):
            why.add("CHILD_DATA_NOT_PERMITTED")
    if req.get("sharedDatabase"):
        why.add("SHARED_DATABASE_FORBIDDEN")
    return why


def random_case(rng):
    target = rng.choice(["MIND", "CAPTAIN_MIND", "LION_BEAT", "WHITEBOXX"])
    gate = copy.deepcopy(GATES[target])
    if rng.random() < 0.2:
        gate["connectionState"] = "CONNECTED"                     # hypothetical: exercises the delivery rule
    mind_keys = [c["identityKey"] for c in REG["MIND"]["candidates"]]
    requester = rng.choice([
        {"systemId": "FOUNDER"}, {"systemId": "MIND", "identityKey": admitted("MIND")},
        {"systemId": "MIND", "identityKey": rng.choice(mind_keys)}, {"systemId": "MIND", "identityKey": "forged"},
        {"systemId": "CAPTAIN_MIND", "identityKey": admitted("CAPTAIN_MIND")}, {"systemId": "UMBRELLA_TRACK2"},
        {"systemId": "LION_BEAT"}, {"systemId": "NOBODY"}])
    caps = list(gate["exported"]) + ["mind.general_reasoning", "captain_mind.relay"]
    req = {"requester": requester, "capability": rng.choice(caps),
           "apiVersion": rng.choice(["1.4.0", "1.3.9", "1.5.0", "2.0.0", "x", None]),
           "dataClasses": rng.choice([[], ["CHILD_DATA"], ["PROJECT_CONTENT"]]), "sharedDatabase": rng.random() < 0.1}
    if rng.random() < 0.8:
        req["wantsTruthState"] = rng.choice(TRUTHS)
    decisions = {}
    if rng.random() < 0.5:
        req["founderDecisionId"] = "D-1"
        decisions["D-1"] = {"status": rng.choice(["CURRENT", "SUPERSEDED"]),
                            "systems": [rng.choice([target, "MIND", "OTHER"])],
                            "capabilities": [rng.choice([req["capability"], "something.else"])]}
    grants = {(requester["systemId"], target, "CHILD_DATA"): True} if rng.random() < 0.3 else {}
    return gate, req, decisions, grants


class GatePropertyTests(unittest.TestCase):
    def test_gate_agrees_with_the_contract_on_random_requests(self):
        rng = random.Random(20260925)
        accepted = refused = 0
        for i in range(3000):
            gate, req, decisions, grants = random_case(rng)
            got = evaluate(gate, req, REG, decisions=decisions, grants=grants)
            want = oracle(gate, req, decisions, grants)
            self.assertEqual(set(got["reasons"]), want, (i, req))
            self.assertEqual(got["verdict"] == "ACCEPT_BY_CONTRACT", not want, i)
            # invariants
            self.assertEqual(got["deliverable"], got["verdict"] == "ACCEPT_BY_CONTRACT" and gate["connectionState"] == "CONNECTED")
            self.assertEqual(evaluate(gate, req, REG, decisions=decisions, grants=grants), got)        # deterministic
            if got["verdict"] == "ACCEPT_BY_CONTRACT":
                accepted += 1
                worse = dict(req, sharedDatabase=True)
                self.assertEqual(evaluate(gate, worse, REG, decisions=decisions, grants=grants)["verdict"], "REFUSE")
            else:
                refused += 1
        self.assertGreater(accepted, 30)                          # the generator reaches both outcomes
        self.assertGreater(refused, 1000)


if __name__ == "__main__":
    unittest.main()

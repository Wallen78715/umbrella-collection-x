"""SIMULATION LAB (COLLECTION-X §018): isolated simulations of a proposed integration before it is real. Every result is
labelled SIMULATION, runs in a scratch runtime directory against the kernel's reference peers, and writes nothing under
data/ or state/. A simulated run can never become production evidence: the census rejects any connection record whose
scope is a simulation."""
import copy
import os
import shutil
import tempfile
import time

from . import missions, transport
from tests.test_transport import connect, fresh, keys

SCENARIOS = ("SUCCESS", "REFUSAL", "UNKNOWN", "STALE_EVIDENCE", "UNAVAILABLE_PRODUCT", "CONFLICTING_ANSWERS", "MALFORMED_REQUEST",
             "COMPROMISED_SENDER", "NETWORK_INTERRUPTION")
LABEL = "SIMULATION -- reference peers in a scratch directory; not production evidence"


def _peers():
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor", "umbrella_track2"))
    from umbrella.core import peers
    return peers


def run(state, scenario, now=None):
    now = time.time() if now is None else now
    P = _peers()
    readers = [g for g in state["gates"].values() if any(v["kind"] == "READ" for v in g["exported"].values())]
    a, b = copy.deepcopy(readers[0]), copy.deepcopy(readers[1])
    ca = sorted(c for c, v in a["exported"].items() if v["kind"] == "READ")[0]
    cb = sorted(c for c, v in b["exported"].items() if v["kind"] == "READ")[0]
    connect(a, ca); connect(b, cb)
    a["connection"]["scope"] = b["connection"]["scope"] = "SIMULATION"
    d, ks = keys("FOUNDER", "LION_BEAT")
    try:
        log = os.path.join(d, "replay.log")
        trust = {s: ks[s][0] for s in ks}
        req = fresh({"requester": {"systemId": "FOUNDER"}, "capability": ca, "nonce": "SIM-%s" % scenario, "apiVersion": "1.0.0"})
        signer, key, gate, behaviour, hang = "FOUNDER", ks["FOUNDER"][1], a, "ok", 0.0
        if scenario == "REFUSAL":
            req["capability"] = "not.exported"
        elif scenario == "UNKNOWN":
            behaviour = "unknown"
        elif scenario == "STALE_EVIDENCE":
            gate = dict(a, connection=dict(a["connection"], at="2026-01-01T00:00:00Z"))
        elif scenario == "UNAVAILABLE_PRODUCT":
            gate = dict(a, connectionState="NOT_CONFIGURED", connection=None)
        elif scenario == "MALFORMED_REQUEST":
            req["nonce"] = ["not", "a", "string"]
        elif scenario == "COMPROMISED_SENDER":
            signer, key = "LION_BEAT", ks["LION_BEAT"][1]                     # holds a key, claims to be the Founder
        elif scenario == "NETWORK_INTERRUPTION":
            behaviour, hang, req["timeoutMs"] = "hang", 3.0, 1000            # the peer answers after the deadline: outcome UNKNOWN
        if scenario == "CONFLICTING_ANSWERS":
            k = transport.build_kernel([a, b])
            k.register(P.Peer(a["systemId"], "PRODUCT", ca, answer="alpha")); k.register(P.Peer(b["systemId"], "PRODUCT", cb, answer="beta"))
            defn = {"id": "SIM-CONFLICT", "steps": [{"id": "s1", "target": a["systemId"], "capability": ca, "question": "q"},
                                                    {"id": "s2", "target": b["systemId"], "capability": cb, "question": "q"}]}
            r = missions.run(state, defn, {a["systemId"]: a, b["systemId"]: b}, k, "FOUNDER", ks["FOUNDER"][1], trust, log, now=now)
            return {"label": LABEL, "scenario": scenario, "observed": {"state": r["state"], "answers": sorted(x["answer"] for x in r["conflicts"].get("q", {}).get("answers", []))}}
        k = transport.build_kernel([gate])
        k.register(P.Peer(a["systemId"], "PRODUCT", ca, behaviour=behaviour, hang_s=hang))
        r = transport.deliver_signed(gate, transport.sign_request(req, signer, key), state["systems"], k, trust, replay_log=log, now=now)
        return {"label": LABEL, "scenario": scenario, "observed": {"state": r["state"], "delivered": r["delivered"], "reasons": list(r.get("reasons") or [])}}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def run_all(state, now=None):
    return {"label": LABEL, "results": [run(state, s, now) for s in SCENARIOS]}

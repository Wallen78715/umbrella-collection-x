#!/usr/bin/env python3
"""PERFORMANCE AND SCALE (COLLECTION-X §031): synthetic ecosystems of N products, timed through the Empire's derivations.
Measure first; optimize only what is measured. Writes evidence/SCALE-MODEL-<date>.json."""
import copy
import json
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "vendor", "umbrella_track2"))
from empire import blackbox, collection_map, knowledge, market, passport, radar, transport  # noqa: E402
from empire.state import build_state  # noqa: E402


def synth(base, n_products, n_caps, n_evidence):
    s = copy.deepcopy(base)
    tmpl_sys = next(iter(s["systems"].values())); tmpl_gate = next(iter(s["gates"].values())); tmpl_cap = s["capabilities"][0]
    s["systems"], s["gates"], s["capabilities"], edges = {}, {}, [], []
    per = max(1, n_caps // n_products)
    for i in range(n_products):
        sid = "SYS_%03d" % i
        cand = dict(tmpl_sys["candidates"][0], systemId=sid, candidateId="%s-c1" % sid, identityKey="k%03d" % i, artifactSha256="a" * 64,
                    lastProbe={"state": "VERIFIED", "at": "2026-09-26T12:00:00Z", "laws": {}, "note": ""})
        s["systems"][sid] = dict(tmpl_sys, systemId=sid, name=sid, candidates=[cand], admitted="k%03d" % i, externalBlockers=[], role="synthetic", roleSource="scale model",
                                 readiness=dict(tmpl_sys.get("readiness") or {}, INDEPENDENT_ASSURANCE="NONE"), reviewStatus="UNKNOWN", pendingSuccessor=None)
        exported = {}
        for j in range(per):
            cid = "%s.cap%03d" % (sid.lower(), j)
            ev = ["evidence item %d" % k for k in range(max(1, n_evidence // n_caps))]
            s["capabilities"].append(dict(tmpl_cap, capabilityId=cid, owner=sid, state="IMPLEMENTED", maturity="BUILDER_TESTED", truthState="MODEL_OUTPUT",
                                          evidence=ev, description="capability %d of %s" % (j, sid), authorityCeiling="ADVISORY", writes=False))
            exported[cid] = {"kind": "READ"}
            edges += [{"from": sid, "to": cid, "type": "OWNS"}, {"from": "SYS_%03d" % ((i + 1) % n_products), "to": cid, "type": "MAY_REQUEST", "deliverable": False}]
        s["gates"][sid] = dict(tmpl_gate, systemId=sid, exported=exported, connectionState="NOT_CONFIGURED", connection=None, truthCeiling="MODEL_OUTPUT",
                               privacy=dict(tmpl_gate["privacy"]), schemaVersions={"1.0.0": "synthetic"})
        edges.append({"from": "FOUNDER", "to": sid, "type": "AUTHORIZES"})
    s["graph"] = {"nodes": [{"id": k} for k in list(s["systems"]) + [c["capabilityId"] for c in s["capabilities"]]], "edges": edges}
    s["incidents"], s["slots"], s["rulings"], s["openQuestions"] = [], [], [], []
    s["statusModel"] = {"systems": {sid: {"admission": "ADMITTED"} for sid in s["systems"]}}
    s["collectionMap"] = collection_map.build(s)
    return s


def timed(fn):
    t = time.perf_counter(); r = fn(); return round(time.perf_counter() - t, 3), r


def main():
    base = build_state(ROOT)
    out = {"record": "SCALE MODEL (COLLECTION-X §031)", "machine": os.uname().machine, "runs": []}
    for n in (10, 50, 100):
        s = synth(base, n, 1000, 10000)
        row = {"products": n, "capabilities": len(s["capabilities"]), "evidenceRecords": sum(len(c["evidence"]) for c in s["capabilities"]), "edges": len(s["graph"]["edges"]), "seconds": {}}
        row["seconds"]["collectionMap"], _ = timed(lambda: collection_map.build(s))
        row["seconds"]["knowledgeCatalogueAndAssess"], claims = timed(lambda: [knowledge.assess(c, time.time()) for c in knowledge.catalogue(s)])
        row["claims"] = len(claims)
        row["seconds"]["market"], s["market"] = timed(lambda: market.build(s))
        row["seconds"]["allPassports"], _ = timed(lambda: [passport.build(s, sid) for sid in s["systems"]])
        row["seconds"]["radar"], _ = timed(lambda: radar.scan(s))
        out["runs"].append(row)
    d = tempfile.mkdtemp()
    try:
        box = os.path.join(d, "big.blackbox")
        for i in range(10000):
            blackbox.append(box, {"event": "DELIVERY_ATTEMPT", "at": i, "signer": "FOUNDER", "delivered": True})
        out["blackbox10kVerifySeconds"], v = timed(lambda: blackbox.verify(box))
        out["blackbox10kAppendSecondsPerRecord"] = None
        from tests.test_transport import connect, fresh, keys, registry, state as st
        gates = st("gates.json"); gates = gates if isinstance(gates, list) else list(gates.values())
        g = next(x for x in gates if x["connectionState"] != "CONNECTED" and any(v["kind"] == "READ" for v in x["exported"].values()))
        cap = sorted(c for c, v in g["exported"].items() if v["kind"] == "READ")[0]; g = connect(copy.deepcopy(g), cap)
        kd, ks = keys("FOUNDER"); from umbrella.core import peers as P
        k = transport.build_kernel([g]); k.register(P.Peer(g["systemId"], "PRODUCT", cap)); log = os.path.join(d, "replay.log"); reg = registry()
        def deliver500():
            for i in range(500):
                transport.deliver_signed(g, transport.sign_request(fresh({"requester": {"systemId": "FOUNDER"}, "capability": cap, "nonce": "S%d" % i, "apiVersion": "1.0.0"}), "FOUNDER", ks["FOUNDER"][1]), reg, k, {"FOUNDER": ks["FOUNDER"][0]}, replay_log=log)
        out["transport500SignedDeliveriesSeconds"], _ = timed(deliver500)
        shutil.rmtree(kd, ignore_errors=True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    path = os.path.join(ROOT, "evidence", "SCALE-MODEL-2026-09-26.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""CONNECT A REAL SYSTEM LOCALLY (§006): route one CONNECTION CHECK through its Edge Gate and the kernel to its own
read-only adapter, at the ADMITTED pin, and write the evidence to data/connections/<SYSTEM>.json (atomically).
    python3 scripts/connect_live.py CAPTAIN_MIND --bundle PATH"""
import argparse, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import atomic, live_peers as LP, lock, transport as T  # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("system", choices=["CAPTAIN_MIND"]); ap.add_argument("--bundle", required=True)
    a = ap.parse_args()
    with open(os.path.join(ROOT, "state", "gates.json")) as f:
        gates = json.load(f)
    gates = gates if isinstance(gates, list) else list(gates.values())
    with open(os.path.join(ROOT, "state", "registry.json")) as f:
        reg = json.load(f)
    rows = reg if isinstance(reg, list) else reg.get("systems", reg)
    rows = rows if isinstance(rows, list) else list(rows.values())
    sysrec = next(r for r in rows if r["systemId"] == a.system)
    adm = next(c for c in sysrec["candidates"] if c["identityKey"] == sysrec["admitted"])
    gate = next(g for g in gates if g["systemId"] == a.system)
    pin = {"ref": adm.get("ref") or adm["commit"], "commit": adm["commit"], "tree": adm["tree"]}   # the probe checks out ref, then verifies commit AND tree
    lk = lock.hold_writer(ROOT, "connect_live")
    try:
        peer = LP.CaptainStatusPeer(a.bundle, pin, adm.get("artifactSha256"))
        ev = T.verify_connection(gate, peer, "captain_mind.status", "CONNECT-%d" % int(time.time()))
        ev.update(identity=pin, artifact=peer.artifact, probeState=(peer.last or {}).get("state"), laws=(peer.last or {}).get("laws"),
                  scope="LOCAL, READ-ONLY, restored per call from the bundle; no external network", at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        os.makedirs(os.path.join(ROOT, "data", "connections"), exist_ok=True)
        atomic.write_json(os.path.join(ROOT, "data", "connections", a.system + ".json"), ev) if hasattr(atomic, "write_json") else \
            atomic.write_text(os.path.join(ROOT, "data", "connections", a.system + ".json"), json.dumps(ev, indent=1, sort_keys=True))
    finally:
        lk.release()
    print(json.dumps({k: ev[k] for k in ("system", "gateVerdict", "kernelState", "probeState", "servedBy", "artifact")}, indent=1))
    return 0 if ev["kernelState"] == "RESULT" and ev["probeState"] == "VERIFIED" else 1


if __name__ == "__main__":
    sys.exit(main())

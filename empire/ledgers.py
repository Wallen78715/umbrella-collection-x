"""THE LEDGERS (COLLECTION-X §034): product, bridge, decision, incident and UNKNOWN -- derived from the state and the
committed integrity events, deterministic, so they can never disagree with the machine."""
import glob
import json
import os


def build(state, root):
    m = state["collectionMap"]["products"]
    product = {sid: {"admission": c["admission"].get("value"), "identity": (c["identity"].get("value") or {}).get("commit") or "UNKNOWN",
                     "connection": (c["interfaces"].get("value") or {}).get("connectionState") or "UNKNOWN", "unknowns": c["unknowns"]} for sid, c in m.items()}
    bridge = [{"from": e["from"], "to": e["to"], "deliverable": e.get("deliverable")} for e in state["graph"]["edges"] if e["type"] == "MAY_REQUEST"]
    connections = {sid: {"state": g.get("connectionState"), "verifiedAt": (g.get("connection") or {}).get("at"), "scope": (g.get("connection") or {}).get("scope")}
                   for sid, g in sorted(state["gates"].items()) if g.get("connectionState") in ("CONNECTED", "SHADOW")}
    decision = {"rulings": [{"id": r["id"], "status": r.get("status"), "section": r.get("section")} for r in state["rulings"]],
                "openQuestions": [{"id": q["id"], "blocking": q.get("blocking")} for q in state.get("openQuestions") or []]}
    events = []
    for p in sorted(glob.glob(os.path.join(root, "data", "integrity", "INTEGRITY_EVENT-*.json"))):
        with open(p) as f:
            events.append({"file": os.path.basename(p), "event": json.load(f).get("event", "")[:160]})
    incident = {"incidents": [{"id": i["id"], "severity": i.get("severity"), "kind": i.get("kind"), "status": i.get("status")} for i in state.get("incidents") or []],
                "integrityEvents": events}
    unknown = {"cardFields": sorted("%s.%s" % (sid, u) for sid, c in m.items() for u in c["unknowns"]),
               "unverifiedClaims": sorted(c["id"] for c in state["claims"] if c["kind"] == "capability" and c["facts"]["state"] != "IMPLEMENTED"),
               "openSlots": sorted(s["id"] for s in state.get("slots") or [] if s["status"] != "SATISFIED"),
               "recordsThatDisagree": ["review:MIND"] if any(s.get("readiness", {}).get("INDEPENDENT_ASSURANCE") == "PARTIAL" for s in state["systems"].values()) else []}
    return {"product": product, "bridge": {"requestPaths": bridge, "connections": connections}, "decision": decision, "incident": incident, "unknown": unknown}

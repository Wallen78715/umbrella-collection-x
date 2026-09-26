"""FOUNDER COMMAND CENTER 2.0 (COLLECTION-X §003). No-Tech questions answered at question time from evidence -- the
derived state, the knowledge layer, the black box and the blast radius. Every answer names its sources. A judgement
question ('biggest risk') is answered by a STATED rule, never by opinion; a 'what if' is a dry run labelled SIMULATION
that changes nothing; a missing basis is UNKNOWN, never a guess."""
import json
import os
import time

from . import blast_radius, edgegate, immune, knowledge

RISK_RULE = ("RULE: blockers are ranked by the number of capabilities they hold back (a slot's 'blocks' list, times the products it "
             "concerns), then records that disagree; this is a stated rule, not a judgement")


def _claims_at(state, now):
    return [(c, knowledge.assess(c, now)) for c in state["claims"]]


def what_broke(state, runtime=None, now=None):
    now = time.time() if now is None else now
    incidents = [i for i in (state.get("incidents") or []) if i.get("status") == "OPEN" and i.get("severity") in ("HIGH", "MEDIUM")]
    out = {"openIncidents": [{"id": i["id"], "severity": i["severity"], "kind": i["kind"], "systems": i.get("systems")} for i in incidents],
           "recordsThatDisagree": [a["claim"] for _, a in _claims_at(state, now) if a["epistemic"] == "RECORDS_DISAGREE"],
           "staleEvidence": [a["claim"] for _, a in _claims_at(state, now) if a["freshness"] == "STALE"],
           "sources": ["state/incidents.json", "state/claims.json (assessed now)"]}
    if runtime:
        box = runtime + ".blackbox"
        recs = immune._records(box)
        out["refusedDeliveries"] = sum(1 for r in recs if r.get("event") == "DELIVERY_ATTEMPT" and not r.get("delivered"))
        out["quarantined"] = sorted(immune.quarantined(runtime))
        out["immuneFindings"] = immune.scan(box, state)
        out["sources"].append(box)
    return out


def getting_stale(state, now=None):
    now = time.time() if now is None else now
    rows = [{"claim": a["claim"], "freshness": a["freshness"], "why": a["why"]} for _, a in _claims_at(state, now) if a["freshness"] in ("AGING", "STALE", "SUPERSEDED")]
    return {"evidence": rows, "windows": knowledge.WINDOW, "sources": ["state/claims.json (assessed now)"]}


def expires_next(state, now=None):
    """Which evidence goes stale next, in order, with the hours left -- from the knowledge layer's explicit windows."""
    now = time.time() if now is None else now
    rows = []
    for c in state["claims"]:
        f, w = c["facts"], knowledge.WINDOW.get({"connection": "connection", "admission": "passportProbe"}.get(c["kind"]))
        t = knowledge._t(f.get("at")) if w else None
        if t is not None and (c["kind"] != "connection" or f.get("connectionState") == "CONNECTED") and (c["kind"] != "admission" or f.get("admitted")):
            rows.append({"claim": c["id"], "expiresAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t + w)), "hoursLeft": round((t + w - now) / 3600, 1)})
    rows.sort(key=lambda r: r["hoursLeft"])
    return {"next": rows, "windows": knowledge.WINDOW, "sources": ["state/claims.json"]}


def who_disagrees(state, now=None):
    now = time.time() if now is None else now
    rows = [dict(claim=a["claim"], **a["disagreement"]) for _, a in _claims_at(state, now) if a["epistemic"] == "RECORDS_DISAGREE"]
    rows += [{"incident": i["id"], "kind": i["kind"], "summary": i.get("summary")} for i in (state.get("incidents") or []) if i.get("kind") == "PROSE_MACHINE_DISAGREEMENT"]
    return {"disagreements": rows, "rule": "shown side by side; never averaged, never resolved by picking the stronger", "sources": ["state/claims.json", "state/incidents.json"]}


def biggest_risk(state, now=None):
    now = time.time() if now is None else now
    ranked = []
    for s in state.get("slots") or []:
        if s["status"] != "SATISFIED":
            ranked.append((len(s["blocks"]) * max(1, len(s.get("systems") or [])), "slot", s["id"], s["blocks"]))
    for _, a in _claims_at(state, now):
        if a["epistemic"] == "RECORDS_DISAGREE":
            ranked.append((1, "disagreement", a["claim"], [a["why"]]))
    ranked.sort(key=lambda r: (-r[0], r[2]))
    if not ranked:
        return {"state": "UNKNOWN", "why": "no open blocker or disagreement is recorded", "rule": RISK_RULE}
    top = ranked[0]
    return {"biggest": {"kind": top[1], "id": top[2], "score": top[0], "holdsBack": top[3]}, "next": [r[2] for r in ranked[1:4]], "rule": RISK_RULE,
            "sources": ["state/slots.json", "state/claims.json"]}


def what_if_i_approve(state, system, now=None):
    """DRY RUN of connecting `system`: which of its READ capabilities the gate would accept by contract, what would still be
    missing, who could use it. Labelled SIMULATION; nothing is written, no kernel is called."""
    from . import transport
    now = time.time() if now is None else now
    g = state["gates"].get(system)
    if not g:
        return {"label": "SIMULATION", "state": "UNKNOWN", "why": "%s has no Edge Gate" % system}
    sim = dict(g, connectionState="CONNECTED", connection={"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "scope": "SIMULATION"})
    would = {}
    for cap, spec in sorted(g["exported"].items()):
        v = edgegate.evaluate(sim, {"requester": {"systemId": "FOUNDER"}, "capability": cap, "nonce": "whatif", "apiVersion": "1.0.0", "dataClasses": []}, state["systems"])
        would[cap] = {"kind": spec["kind"], "verdict": v["verdict"], "reasons": v["reasons"]}
    slots = [s["id"] for s in state.get("slots") or [] if s["status"] != "SATISFIED" and system in (s.get("systems") or [])]
    return {"label": "SIMULATION -- nothing was connected, written or called", "system": system,
            "wouldAcceptByContract": {c: w for c, w in would.items() if w["verdict"] == "ACCEPT_BY_CONTRACT"},
            "wouldRefuse": {c: w["reasons"] for c, w in would.items() if w["verdict"] != "ACCEPT_BY_CONTRACT"},
            "stillMissing": slots + (["SLOT-SYSTEM-SIGNING-KEYS: no requester can be authenticated yet"] if not transport.trust_registry() else []),
            "whoCouldUseIt": sorted(transport.trust_registry()) or ["NONE yet -- only the builder's local connection check"],
            "blastRadius": blast_radius.blast(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), state, ["data/connections/%s.json" % system]),
            "sources": ["state/gates.json", "state/slots.json", "data/keys/"]}


def can_be_connected(root, state):
    p = os.path.join(root, "data", "intake", "CONNECTION-ATTEMPTS-2026-09-26.json")
    attempts = {}
    if os.path.exists(p):
        with open(p) as f:
            rec = json.load(f)
        attempts = dict(rec["systems"])
        for sid, text in (rec.get("unchanged") or {}).items():             # MIND and WHITEBOXX: recorded under 'unchanged'
            if sid not in attempts and not text.startswith("CONNECTED"):
                attempts[sid] = {"status": text}
    rows = {}
    for sid, g in sorted(state["gates"].items()):
        if g["connectionState"] == "CONNECTED":
            rows[sid] = {"answer": "CONNECTED", "why": (g.get("connection") or {}).get("scope")}
        elif sid in attempts:
            rows[sid] = {"answer": "CANNOT (today)", "why": attempts[sid]["status"]}
        else:
            rows[sid] = {"answer": "UNKNOWN", "why": "no connection attempt is recorded for %s" % sid}
    return {"systems": rows, "sources": ["state/gates.json", "data/intake/CONNECTION-ATTEMPTS-2026-09-26.json"]}


def ask(root, state, question, runtime=None, now=None, system=None):
    q = question.strip().lower().rstrip("?")
    if q in ("what broke",):
        return what_broke(state, runtime, now)
    if q in ("which evidence is getting stale", "what is getting stale"):
        return getting_stale(state, now)
    if q in ("what expires next", "which evidence expires next"):
        return expires_next(state, now)
    if q in ("which systems disagree", "who disagrees"):
        return who_disagrees(state, now)
    if q in ("what is the biggest unresolved technical risk", "biggest risk"):
        return biggest_risk(state, now)
    if q in ("what would happen if i approve this connection", "what if i approve"):
        return what_if_i_approve(state, system, now) if system else {"state": "UNKNOWN", "why": "say which system"}
    if q in ("what can be connected", "what cannot be connected", "why"):
        return can_be_connected(root, state)
    return {"state": "UNKNOWN", "why": "no evidence-derived answer exists for this question; the standing questions are in state/status-model.json"}

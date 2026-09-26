"""THE COLLECTION'S KNOWLEDGE OF ITSELF (COLLECTION-X §011 evidence graph, §012 trust decay, §025 self-knowledge, §026
anti-hallucination). A deterministic CATALOGUE of claims is derived from the state; each claim is ASSESSED at question
time into one epistemic state, a freshness, and a path to its evidence with the files it comes from. A claim with no
path is UNVERIFIED. Stale evidence is 'was true, now stale' -- never false and never current. Builder testing is never
independent verification; a declaration is never proof; a simulation is never real; partial is never complete."""
import calendar
import time

EPISTEMIC = ("KNOWN_WITH_EVIDENCE", "BUILDER_VERIFIED", "CLAIMED_BY_ANOTHER", "DECLARED_NOT_PROVEN", "WAS_TRUE_NOW_STALE",
             "NOT_INDEPENDENTLY_VERIFIED", "PARTIALLY_INDEPENDENTLY_ASSURED", "SIMULATED_ONLY", "UNVERIFIED", "UNKNOWN",
             "NOT_AUTHORIZED_TO_KNOW", "RECORDS_DISAGREE")
WINDOW = {"connection": 24 * 3600.0, "passportProbe": 30 * 24 * 3600.0}      # explicit and conservative (H3 for connections)


def _t(text):
    try:
        return float(calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ")))
    except (TypeError, ValueError):
        return None


def catalogue(state):
    """Every claim the Collection makes about itself, with the facts behind it. Deterministic: no clock."""
    out = []
    for c in state["capabilities"]:
        out.append({"id": "capability:" + c["capabilityId"], "statement": "%s can %s" % (c.get("owner"), c["capabilityId"]),
                    "kind": "capability", "facts": {"state": c.get("state"), "maturity": c.get("maturity"), "truthState": c.get("truthState"),
                                                    "evidence": list(c.get("evidence") or [])}, "source": "state/capabilities.json"})
    for sid, s in sorted(state["systems"].items()):
        adm = next((c for c in s["candidates"] if c["identityKey"] == s.get("admitted")), None)
        out.append({"id": "admission:" + sid, "statement": "%s is admitted at a verified identity" % sid, "kind": "admission",
                    "facts": {"admitted": adm.get("candidateId") if adm else None, "reproduced": adm.get("reproduced") if adm else None,
                              "passportProbe": (adm.get("lastProbe") or {}).get("state") if adm else None,
                              "at": (adm.get("lastProbe") or {}).get("at") if adm else None, "successorPending": bool(s.get("pendingSuccessor"))},
                    "source": "state/registry.json"})
        g = state["gates"].get(sid) or {}
        out.append({"id": "connection:" + sid, "statement": "%s answers through a verified connection" % sid, "kind": "connection",
                    "facts": {"connectionState": g.get("connectionState"), "at": (g.get("connection") or {}).get("at")},
                    "source": "state/gates.json, data/connections/%s.json" % sid})
        out.append({"id": "review:" + sid, "statement": "%s is independently reviewed" % sid, "kind": "review",
                    "facts": {"independentAssurance": (s.get("readiness") or {}).get("INDEPENDENT_ASSURANCE"), "reviewStatus": s.get("reviewStatus")},
                    "source": "state/registry.json readiness.INDEPENDENT_ASSURANCE"})
    out.append({"id": "bridge:LION_BEAT->LION_LAND", "statement": "Lion Beat and Lion Land exchange collectibles", "kind": "simulation",
                "facts": {"maturity": "X2_SIMULATED"}, "source": "empire/universe.py (X1_CONTRACT exercised at X2_SIMULATED)"})
    return out


def _fresh(at, window, now):
    t = _t(at)
    if t is None:
        return "UNKNOWN"
    age = now - t
    return "CURRENT" if age < window / 2 else ("AGING" if age < window else "STALE")


def assess(claim, now):
    f, k = claim["facts"], claim["kind"]
    path = [{"step": "CLAIM", "what": claim["statement"]}, {"step": "EVIDENCE", "what": f, "source": claim["source"]}]
    if k == "capability":
        if f["state"] != "IMPLEMENTED":
            e, why = "UNVERIFIED", "the census says %s" % f["state"]
        elif f["truthState"] == "REPORTED":
            e, why = "CLAIMED_BY_ANOTHER", "reported by its owner's records, not verified here"
        elif f["maturity"] == "BUILDER_TESTED":
            e, why = "BUILDER_VERIFIED", "tested by the builder; no independent verification"
        else:
            e, why = "DECLARED_NOT_PROVEN", "implemented according to the census; maturity UNKNOWN -- a declaration is not proof"
        return {"claim": claim["id"], "epistemic": e, "freshness": "UNKNOWN", "why": why, "path": path}
    if k == "admission":
        if not f["admitted"]:
            return {"claim": claim["id"], "epistemic": "UNVERIFIED", "freshness": "UNKNOWN", "why": "no admitted candidate", "path": path}
        fr = "SUPERSEDED" if f["successorPending"] else _fresh(f["at"], WINDOW["passportProbe"], now)
        e = "WAS_TRUE_NOW_STALE" if fr == "STALE" else ("BUILDER_VERIFIED" if f["passportProbe"] == "VERIFIED" else "UNVERIFIED")
        return {"claim": claim["id"], "epistemic": e, "freshness": fr,
                "why": "passport %s at %s%s" % (f["passportProbe"], f["at"], "; a successor is pending" if f["successorPending"] else ""), "path": path}
    if k == "connection":
        if f["connectionState"] != "CONNECTED":
            return {"claim": claim["id"], "epistemic": "UNVERIFIED", "freshness": "UNKNOWN", "why": "no verified connection (%s)" % f["connectionState"], "path": path}
        fr = _fresh(f["at"], WINDOW["connection"], now)
        e = "WAS_TRUE_NOW_STALE" if fr == "STALE" else ("UNKNOWN" if fr == "UNKNOWN" else "BUILDER_VERIFIED")
        return {"claim": claim["id"], "epistemic": e, "freshness": fr, "why": "verified by the builder's connection check at %s" % f["at"], "path": path}
    if k == "review":
        ia, text = f["independentAssurance"], str(f.get("reviewStatus") or "")
        says_none = "independent assurance: none" in text.lower()
        if ia not in (None, "NONE") and says_none:                          # §020: two records disagree -- show both, pick neither
            return {"claim": claim["id"], "epistemic": "RECORDS_DISAGREE", "freshness": "UNKNOWN",
                    "why": "readiness says INDEPENDENT_ASSURANCE %s; the review status says %r" % (ia, text[:160]),
                    "disagreement": {"readiness.INDEPENDENT_ASSURANCE": ia, "reviewStatus": text}, "path": path}
        e = "PARTIALLY_INDEPENDENTLY_ASSURED" if ia == "PARTIAL" else "NOT_INDEPENDENTLY_VERIFIED"
        return {"claim": claim["id"], "epistemic": e, "freshness": "UNKNOWN", "why": "INDEPENDENT_ASSURANCE: %s" % ia, "path": path}
    if k == "simulation":
        return {"claim": claim["id"], "epistemic": "SIMULATED_ONLY", "freshness": "UNKNOWN", "why": "exercised only at %s" % f["maturity"], "path": path}
    return {"claim": claim["id"], "epistemic": "UNKNOWN", "freshness": "UNKNOWN", "why": "no rule for this kind of claim", "path": path}


def why(state, claim_id, now=None):
    """'Why do we believe this?' -- the path to evidence, or UNVERIFIED when there is none."""
    now = time.time() if now is None else now
    if claim_id.startswith("payload:"):
        return {"claim": claim_id, "epistemic": "NOT_AUTHORIZED_TO_KNOW", "freshness": "UNKNOWN",
                "why": "payloads are never stored -- the black box keeps only their sha256", "path": []}
    c = next((x for x in catalogue(state) if x["id"] == claim_id), None)
    if c is None:
        return {"claim": claim_id, "epistemic": "UNVERIFIED", "freshness": "UNKNOWN", "why": "no path from this claim to any evidence", "path": []}
    return assess(c, now)

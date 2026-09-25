"""EMPIRE SYNTHESIS — the advisory contract of ruling FR-T1-011 (F1).

    MIND may: synthesize portfolio state; explain; compare; identify dependencies; frame decisions.
    MIND may NOT: manufacture evidence; silently alter source truth; resolve conflicts as fact; make Founder decisions.
    UMBRELLA preserves every contributing system's provenance and truth state. MIND SYNTHESIS = ADVISORY.

This module is the contract, not a synthesizer. `build_request` packages machine state as cited sources;
`validate_response` enforces every clause of F1 on whatever comes back; `present` attaches the original provenance
and truth state of each cited source, so nothing is laundered through the synthesis. `route` says truthfully whether a
real MIND can serve the contract today (it cannot: see the capability census).
"""
from .truth import rank

ALLOWED_KINDS = ("SYNTHESIS", "EXPLANATION", "COMPARISON", "DEPENDENCY", "DECISION_FRAMING")
UNRESOLVED = ("UNKNOWN", "CONFLICTED", "HYPOTHESIS")
DECISION_WORDS = ("decision", "approve", "approved", "authorize", "authorise", "ruling", "reject")
CEILING = "MODEL_OUTPUT"


def build_request(state, request_id="SYN-1"):
    from .journeys import founder_brief
    sources, n = [], 0
    for q, lines in founder_brief(state)["answers"].items():
        for ln in lines:
            n += 1
            sources.append({"sourceId": "S%03d" % n, "question": q, "text": ln["text"], "state": ln["state"],
                            "provenance": ln.get("source") or "unknown"})
    return {"requestId": request_id, "purpose": "PORTFOLIO_SYNTHESIS", "contract": "FR-T1-011",
            "allowedKinds": list(ALLOWED_KINDS), "ceiling": CEILING, "sources": sources}


def validate_response(request, response):
    v = []
    src = {s["sourceId"]: s for s in request["sources"]}
    if response.get("label") != "ADVISORY":
        v.append("LABEL: synthesis must be labelled ADVISORY")
    if response.get("producer") != "MIND":
        v.append("PRODUCER: the contract names MIND as the synthesizer")
    if response.get("requestId") != request["requestId"]:
        v.append("REQUEST_ID: response does not answer this request")
    for k in response:
        if k.lower() in DECISION_WORDS:
            v.append("DECISION: a synthesis carries no decision field (%s)" % k)
    stmts = response.get("statements")
    if not isinstance(stmts, list) or not stmts:
        v.append("EMPTY: no statements")
        stmts = []
    for i, st in enumerate(stmts):
        tag = "statement %d" % i
        if st.get("kind") not in ALLOWED_KINDS:
            v.append("KIND: %s kind %r is not one MIND may produce" % (tag, st.get("kind")))
        try:
            if rank(st.get("state")) > rank(CEILING):
                v.append("CEILING: %s claims %s; synthesis is at most %s" % (tag, st.get("state"), CEILING))
        except Exception:
            v.append("STATE: %s has unknown state %r" % (tag, st.get("state")))
        cites = st.get("cites") or []
        if not cites:
            v.append("UNCITED: %s cites no source (manufactured evidence)" % tag)
        missing = [c for c in cites if c not in src]
        if missing:
            v.append("MANUFACTURED: %s cites sources that were never supplied: %s" % (tag, missing))
        if any(src[c]["state"] in UNRESOLVED for c in cites if c in src) and st.get("state") not in UNRESOLVED:
            v.append("CONFLICT_RESOLVED_AS_FACT: %s builds on unresolved sources but is stated as %s" % (tag, st.get("state")))
        if any(w in str(st.get("text", "")).lower().split() for w in ("approved", "decided", "authorized", "authorised")):
            v.append("DECISION: %s reads as a decision" % tag)
        for sid, echoed in (st.get("sourceEcho") or {}).items():
            if sid in src and echoed != src[sid]["text"]:
                v.append("ALTERED_SOURCE: %s restates %s differently from the source" % (tag, sid))
    return v


def present(request, response):
    """UMBRELLA's side: refuse an invalid synthesis; otherwise attach every cited source's own provenance and state."""
    v = validate_response(request, response)
    if v:
        return {"presented": False, "violations": v}
    src = {s["sourceId"]: s for s in request["sources"]}
    return {"presented": True, "label": "ADVISORY — MIND synthesis, not evidence, not a decision",
            "statements": [dict(st, sources=[{k: src[c][k] for k in ("sourceId", "state", "provenance", "text")}
                                             for c in st["cites"]]) for st in response["statements"]]}


def route(state, available=None):
    cap = next((c for c in state["capabilities"] if c["capabilityId"] == "mind.portfolio_synthesis"), None)
    gate = state["gates"].get("MIND", {})
    if cap is None or cap["state"] != "IMPLEMENTED":
        return {"state": "BLOCKED_CAPABILITY_ABSENT", "contract": "FR-T1-011 contract enforced by empire/synthesis.py",
                "why": "MIND ships no portfolio-synthesis surface (capability %s). The contract is ready; MIND's "
                       "programme must add the surface, and it must pass a passport probe before it is used."
                       % (cap["state"] if cap else "absent")}
    if "mind.portfolio_synthesis" not in gate.get("exported", {}):
        return {"state": "AWAITING_PASSPORT_PROBE", "why": "capability exists but has not passed a passport probe"}
    if not (available or {}).get("MIND"):
        return {"state": "UNAVAILABLE", "why": "MIND is not reachable now; the brief is raw machine state"}
    return {"state": "AVAILABLE_BY_CONTRACT", "why": "request through the MIND Edge Gate; present() before showing"}

"""CAPABILITY MARKET (COLLECTION-X §005). Every capability on one ladder -- DECLARED, IMPLEMENTED, TESTED, PROVEN,
ADMITTED, AVAILABLE -- with BLOCKED and UNKNOWN beside it. No rung is skipped: AVAILABLE needs ADMITTED needs
IMPLEMENTED needs DECLARED; PROVEN needs INDEPENDENT verification, which nothing has today. Advertising is not proof, and
DISCOVERY IS NOT PERMISSION: discover() returns what is advertised and changes no grant anywhere."""
LADDER = ("DECLARED", "IMPLEMENTED", "TESTED", "PROVEN", "ADMITTED", "AVAILABLE")


def rung(cap, system, gate):
    """The highest rung reached, plus every rung with its basis. Clock-free: AVAILABLE is 'per the record'."""
    rungs = [{"rung": "DECLARED", "basis": "state/capabilities.json row"}]
    if cap.get("state") in ("BLOCKED_EXTERNAL", "ARTIFACT_MISSING", "NOT_IMPLEMENTED"):
        return {"top": "BLOCKED", "rungs": rungs, "why": cap.get("state")}
    if cap.get("state") != "IMPLEMENTED":
        return {"top": "UNKNOWN", "rungs": rungs, "why": "census state %s" % cap.get("state")}
    rungs.append({"rung": "IMPLEMENTED", "basis": "census state IMPLEMENTED"})
    if cap.get("maturity") == "BUILDER_TESTED":
        rungs.append({"rung": "TESTED", "basis": "maturity BUILDER_TESTED (builder, not independent)"})
    admitted = bool(system and system.get("admitted"))
    if admitted:
        rungs.append({"rung": "ADMITTED", "basis": "owner admitted at a verified identity"})
        exported = gate and cap["capabilityId"] in (gate.get("exported") or {})
        if exported and gate.get("connectionState") == "CONNECTED":
            rungs.append({"rung": "AVAILABLE", "basis": "exported by the owner's gate, whose connection is recorded (freshness judged at question time)"})
    return {"top": rungs[-1]["rung"], "rungs": rungs, "provenBy": "NOBODY -- independent verification is pending"}


def build(state):
    out = {}
    for c in state["capabilities"]:
        s = state["systems"].get(c.get("owner")) or {}
        out[c["capabilityId"]] = dict(rung(c, s, state["gates"].get(c.get("owner"))), owner=c.get("owner"), kind="WRITE" if c.get("writes") else "READ")
    return {"ladder": LADDER, "capabilities": out, "note": "advertising is not proof; discovery is not permission"}


def discover(state, text):
    """What is advertised that matches `text`. Grants nothing: the gates and the kernel decide permission separately."""
    t = text.lower()
    hits = {k: v for k, v in build(state)["capabilities"].items() if t in k.lower() or t in (v.get("owner") or "").lower()}
    return {"matches": hits, "permission": "NONE GRANTED -- ask the owner's Edge Gate", "count": len(hits)}

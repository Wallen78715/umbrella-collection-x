"""UNIVERSAL PRODUCT PASSPORT (COLLECTION-X §006). One standard document per product, assembled from the map, the
gates, the market and the claims -- every field a VALUE with its source or UNKNOWN with its reason. validate() refuses a
passport that claims more than the evidence: a capability the census does not list, an audience the graph does not
allow, an AVAILABLE rung the market does not reach, or a proof nobody has."""
from . import market

STANDARD = ("identity", "version", "capabilities", "nonCapabilities", "inputContracts", "outputContracts", "allowedAudiences",
            "authorityCeiling", "securityRequirements", "evidence", "tests", "freshness", "compatibility", "knownLimitations",
            "unknownBehaviour", "recoverySemantics")
SECURITY = {"requests": "signed by a registered key whose holder is the stated sender, with a signed lifetime (<= 300 s), declared data classes and a durable replay log",
            "writes": "never delivered by the transport; every write needs a Founder decision at the gate", "payloads": "hashed in the black box, never stored"}


def build(state, sid):
    card = state["collectionMap"]["products"].get(sid)
    if card is None:
        return {"system": sid, "state": "UNKNOWN", "why": "not a declared system"}
    g = state["gates"].get(sid) or {}
    mk = (state.get("market") or market.build(state))["capabilities"]        # §031: built once per state, not once per passport
    mine = {k: v for k, v in mk.items() if v["owner"] == sid}
    audiences = sorted({e["from"] for e in state["graph"]["edges"] if e["type"] == "MAY_REQUEST" and e["to"] in mine})
    limits = [s["artifact"] for s in state.get("slots") or [] if s["status"] != "SATISFIED" and sid in (s.get("systems") or [])]
    p = {"system": sid,
         "identity": card["identity"], "version": card["version"],
         "capabilities": {"value": {k: v["top"] for k, v in mine.items()}, "source": "state/market.json"} if mine else {"state": "UNKNOWN", "why": "no capability recorded"},
         "nonCapabilities": card["forbidden"],
         "inputContracts": {"value": {k: {"kind": v["kind"], "schema": g.get("schemaVersions")} for k, v in (g.get("exported") or {}).items()}, "source": "state/gates.json"} if g else {"state": "UNKNOWN", "why": "no Edge Gate"},
         "outputContracts": {"value": {"truthCeiling": g.get("truthCeiling"), "states": ["RESULT", "REFUSED", "UNAVAILABLE", "UNKNOWN"]}, "source": "state/gates.json, the kernel's response states"} if g else {"state": "UNKNOWN", "why": "no Edge Gate"},
         "allowedAudiences": {"value": audiences, "source": "state/graph.json MAY_REQUEST"} if audiences else {"state": "UNKNOWN", "why": "no requester may ask it anything today -- absence is not permission"},
         "authorityCeiling": card["authority"], "securityRequirements": {"value": SECURITY, "source": "empire/transport.py (H1-H7)"},
         "evidence": card["evidence"], "tests": {"value": {"ownBattery": (card["evidence"].get("value") or {}).get("reproduced")}, "source": "state/registry.json"} if card["evidence"].get("value") else card["evidence"],
         "freshness": card["freshness"], "compatibility": {"value": g.get("schemaVersions"), "source": "state/gates.json"} if g.get("schemaVersions") else {"state": "UNKNOWN", "why": "no schema versions recorded"},
         "knownLimitations": {"value": limits, "source": "state/slots.json"} if limits else {"state": "UNKNOWN", "why": "no open slot names this product; absence is not completeness"},
         "unknownBehaviour": {"value": card["unknowns"], "source": "state/collection-map.json"},
         "recoverySemantics": {"value": "code, configuration and evidence recover from the archive; identity and authority do not (a new writer needs a Founder ruling; a recorded connection is historical until re-verified)", "source": "docs/handoff/RECOVERY.md"}}
    return p


def validate(passport, state):
    """Refuse any passport that claims beyond the evidence. Returns the list of violations ([] = consistent)."""
    v, sid = [], passport.get("system")
    mk = (state.get("market") or market.build(state))["capabilities"]
    caps = (passport.get("capabilities") or {}).get("value") or {}
    for cap, top in caps.items():
        if cap not in mk or mk[cap]["owner"] != sid:
            v.append("CLAIMS_UNLISTED_CAPABILITY: %s" % cap)
        elif top == "PROVEN" or (top == "AVAILABLE" and mk[cap]["top"] != "AVAILABLE"):
            v.append("CLAIMS_BEYOND_THE_MARKET: %s says %s, the market says %s" % (cap, top, mk[cap]["top"]))
    allowed = {e["from"] for e in state["graph"]["edges"] if e["type"] == "MAY_REQUEST" and e["to"] in caps}
    for a in (passport.get("allowedAudiences") or {}).get("value") or []:
        if a not in allowed:
            v.append("CLAIMS_UNALLOWED_AUDIENCE: %s" % a)
    if (passport.get("identity") or {}).get("value") and not state["systems"].get(sid, {}).get("admitted"):
        v.append("CLAIMS_IDENTITY_WITHOUT_ADMISSION")
    return v

"""THREE-BRAIN FACTS (COLLECTION-X §021): what each brain OWNS today, derived from the state -- roles as the Founder
stated them, truth ceilings, authority ceilings, exports and graph edges -- so the prose in docs/collection-x can never
drift from the machine (a test compares them). Overlaps are named, not resolved: assigning a responsibility needs
demonstrated need, not elegance."""
from collections import Counter

BRAINS = ("MIND", "WHITEBOXX", "CAPTAIN_MIND")


def facts(state):
    out = {}
    for sid in BRAINS:
        s, g = state["systems"].get(sid) or {}, state["gates"].get(sid) or {}
        caps = [c for c in state["capabilities"] if c.get("owner") == sid]
        out[sid] = {"role": s.get("role"), "roleSource": s.get("roleSource"), "truthCeiling": g.get("truthCeiling"),
                    "authorityCeilings": dict(sorted(Counter(c.get("authorityCeiling") for c in caps).items(), key=str)),
                    "capabilityStates": dict(sorted(Counter(c.get("state") for c in caps).items(), key=str)), "exported": len(g.get("exported") or {}),
                    "edgesFrom": dict(sorted(Counter(e["type"] for e in state["graph"]["edges"] if e["from"] == sid).items())),
                    "admitted": bool(s.get("admitted")), "connectionState": g.get("connectionState")}
    overlaps = []
    if out["MIND"]["truthCeiling"] == out["CAPTAIN_MIND"]["truthCeiling"]:
        overlaps.append("MIND and CAPTAIN_MIND share the truth ceiling %s and both carry a MAY_ADVISE edge: 'explain' is not owned by one brain" % out["MIND"]["truthCeiling"])
    if not out["WHITEBOXX"]["admitted"]:
        overlaps.append("the only VERIFIED_EVIDENCE ceiling belongs to WHITEBOXX, which is not admitted: the verification brain is VACANT")
    mem = [sid for sid in BRAINS if any("memory" in c["capabilityId"] or "knowledge" in c.get("description", "") for c in state["capabilities"] if c.get("owner") == sid)]
    overlaps.append("memory is held by %s (each its own kind); cross-system memory (black box, time machine) is the Empire's, which is not a brain" % ", ".join(mem or ["nobody"]))
    return {"brains": out, "overlaps": overlaps, "notABrain": ["orchestration (the Empire transport)", "security (transport, immune system)", "evidence (knowledge layer)"]}

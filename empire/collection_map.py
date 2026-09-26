"""COLLECTION UNIVERSE MAP (COLLECTION-X §001). One card per product, derived from the Empire's own state and nothing
else. Every field is either a VALUE with the file it came from, or UNKNOWN with the reason -- a field is never filled to
make a card look complete. Names are labels, not evidence: nothing is 'frozen' because its name says FREEZE. Absence is
not permission: a product with no recorded restriction has UNKNOWN restrictions, not none."""
UNKNOWN = "UNKNOWN"


def _u(why):
    return {"state": UNKNOWN, "why": why}


def _v(value, source):
    return {"value": value, "source": source}


def build(state):
    caps, gates, edges = state["capabilities"], state["gates"], state["graph"]["edges"]
    incidents = state.get("incidents") or []
    sm = (state.get("statusModel") or {}).get("systems", {})
    slots = {}
    for x in state.get("slots") or []:
        if x.get("status") != "SATISFIED":
            for sys_ in x.get("systems") or []:                           # the slot's own explicit field, never its name
                slots.setdefault(sys_, []).append(x)
    cards = {}
    for sid, s in sorted(state["systems"].items()):
        adm = next((c for c in s["candidates"] if c["identityKey"] == s.get("admitted")), None)
        g = gates.get(sid) or {}
        mine = [c for c in caps if c.get("owner") == sid]
        mine_ids = {c["capabilityId"] for c in mine}
        forbidden = sorted({e["to"] for e in edges if e["type"] == "MAY_NOT_WRITE" and e["from"] == sid})
        deps = sorted({(e["type"], e["to"]) for e in edges if e["type"] in ("REQUIRES", "EXTERNAL_REQUIRED") and (e["from"] == sid or e["from"] in mine_ids)})
        bridges = [{"to": e["to"], "deliverable": e.get("deliverable")} for e in edges if e["type"] == "MAY_REQUEST" and e["from"] == sid]
        card = {
            "name": _v(s.get("name"), "state/registry.json") if s.get("name") else _u("no name recorded"),
            "identity": (_v({k: adm.get(k) for k in ("candidateId", "commit", "tree", "artifactSha256")}, "state/registry.json admitted candidate") if adm
                         else _u("candidates exist but none is admitted" if s["candidates"] else "no artifact has ever been supplied")),
            "version": (_v(adm["version"], "state/registry.json admitted candidate") if adm and adm.get("version")
                        else _u("the admitted candidate declares no version" if adm else "no admitted candidate")),
            "frozen": _u("the registry carries no frozen marker; names are labels, not evidence"),
            "admission": _v((sm.get(sid) or {}).get("admission"), "state/status-model.json") if sm.get(sid) else _u("no status-model row"),
            "role": _v({"role": s["role"], "roleSource": s.get("roleSource")}, "state/registry.json") if s.get("role") else _u("no Founder-stated role"),
            "authority": _v({"truthCeiling": g.get("truthCeiling"), "authorizedBy": sorted({e["from"] for e in edges if e["type"] == "AUTHORIZES" and e["to"] == sid})},
                            "state/gates.json, state/graph.json") if g else _u("no Edge Gate"),
            "capabilities": _v(sorted(({"id": c["capabilityId"], "state": c.get("state"), "maturity": c.get("maturity")} for c in mine), key=lambda x: x["id"]),
                               "state/capabilities.json") if mine else _u("no capability recorded"),
            "forbidden": _v(forbidden, "state/graph.json MAY_NOT_WRITE") if forbidden else _u("no restriction recorded -- absence is not permission"),
            "interfaces": _v({"exported": {k: v["kind"] for k, v in (g.get("exported") or {}).items()}, "connectionState": g.get("connectionState")},
                             "state/gates.json") if g else _u("no Edge Gate"),
            "dependencies": _v([{"type": t, "on": o} for t, o in deps], "state/graph.json") if deps else _u("no dependency recorded"),
            "bridges": _v(bridges, "state/graph.json MAY_REQUEST") if bridges else _u("no request path recorded"),
            "evidence": (_v({"reproduced": adm.get("reproduced"), "passportProbe": (adm.get("lastProbe") or {}).get("state"),
                             "capabilityEvidenceItems": sum(len(c.get("evidence") or []) for c in mine), "connection": g.get("connection")},
                            "state/registry.json, state/capabilities.json, state/gates.json") if adm else _u("no admitted candidate to hold evidence")),
            "incidents": _v(sorted(i["id"] for i in incidents if sid in (i.get("systems") or [])), "state/incidents.json"),
            "health": _u("an offline snapshot cannot know what is live now"),
            "freshness": _v({"passportProbeAt": (adm.get("lastProbe") or {}).get("at") if adm else None,
                             "connectionVerifiedAt": (g.get("connection") or {}).get("at")}, "state/registry.json, state/gates.json"),
            "decisions": _v(sorted(r["id"] for r in state["rulings"] if r.get("status") == "CURRENT" and sid in (r.get("systems") or [])), "data/founder/rulings.json"),
            "blockers": (_v(list(s.get("externalBlockers") or []) + ["%s: %s" % (x["id"], x["status"]) for x in slots.get(sid, [])],
                            "state/registry.json, state/slots.json") if (s.get("externalBlockers") or slots.get(sid)) else _u("no blocker recorded")),
        }
        card["unknowns"] = sorted(k for k, v in card.items() if isinstance(v, dict) and v.get("state") == UNKNOWN)
        cards[sid] = card
    undeclared = {}
    for q in state.get("openQuestions") or []:
        if "Commander Vault" in q["question"]:
            undeclared["COMMANDER_VAULT"] = {"state": "NOT A DECLARED SYSTEM", "why": "its role is an open Founder question (%s)" % q["id"],
                                             "source": "data/founder/open-questions.json"}
    return {"note": "derived from the Empire's state only; every field is a VALUE with its source or UNKNOWN with its reason",
            "products": cards, "undeclared": undeclared}

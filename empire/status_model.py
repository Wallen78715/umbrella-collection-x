"""THE ONE STATUS MODEL (FINAL MASSIVE INTEGRATION §025, §026, §011, §012). Every Founder-facing answer is derived
here from the derived state -- never hand-written, never collapsed into green/red. Dimensions stay separate: connected
is not configured is not available is not proven; decided is not technically complete; review-ready is not reviewed.

Foundation/Frontier is NOT defined in this line: that classification belongs to the newer Empire line, which is a
missing artefact (SLOT-NEWER-EMPIRE-LINE); every tier is therefore UNKNOWN rather than guessed."""
import os

LIVE_ADAPTERS = {"MIND": "mind_live", "CAPTAIN_MIND": "captain_live", "LION_BEAT": "lionbeat_live", "LION_LAND": "lionland_live",
                 "HEALTHKIDZ": "healthkidz_live", "HOLLYWOOD_ZERO": "hollywoodzero_live"}
TIER = "UNKNOWN (Foundation/Frontier is defined by the newer Empire line, which this line does not have)"
SLOT_WORDS = {"SATISFIED": "AVAILABLE", "MISSING": "WAITING ON EXTERNAL ARTIFACT", "FOUNDER_ACTION_PENDING": "WAITING ON FOUNDER ACTION",
              "EXTERNAL_PENDING": "WAITING ON EXTERNAL PARTY", "WAITING_ON_PRODUCT_WRITER": "WAITING ON PRODUCT WRITER",
              "VERIFICATION_LIMITATION": "UNPROVEN", "PRESENT_NOT_TAKEN_IN": "WAITING ON INTAKE"}
ACCEPTED = ("GREEN", "PARTIAL_ALL_FAILURES_ATTRIBUTED_TO_MISSING_DEPENDENCIES")


def _adapter_present(sid):
    mod = LIVE_ADAPTERS.get(sid)
    return bool(mod) and os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), mod + ".py"))


def _requesters():
    from .transport import trust_registry
    return sorted(trust_registry())


def systems(state):
    out = {}
    for sid, s in sorted(state["systems"].items()):
        g = state["gates"].get(sid) or {}
        adm = next((c for c in s["candidates"] if c["identityKey"] == s.get("admitted")), None)
        connected = g.get("connectionState") == "CONNECTED"
        proven = bool(adm and adm.get("reproduced") in ACCEPTED and (adm.get("lastProbe") or {}).get("state") == "VERIFIED")
        out[sid] = {"tier": TIER, "connection": "CONNECTED" if connected else ("SHADOW (observes, never delivers)" if g.get("connectionState") == "SHADOW" else "NOT CONNECTED"),
                    "configuration": "CONFIGURED" if connected else "NOT CONFIGURED",
                    "availability": "UNKNOWN (an offline snapshot cannot know what is live now)",
                    "adapter": "PRESENT" if _adapter_present(sid) else "ABSENT",
                    "admission": "ADMITTED" if adm else ("ARTIFACT MISSING" if not s["candidates"] else "NOT ADMITTED"),
                    "proof": "PROVEN BY THE BUILDER (not independently reviewed)" if proven else "UNPROVEN",
                    "connectionDetail": g.get("connection")}
    return out


def open_decisions(state):
    from .journeys import founder_decisions
    return founder_decisions(state)


def questions(state):
    sy, slots = systems(state), state.get("slots") or []
    decisions = open_decisions(state)
    return {
        "WHAT NEEDS MY DECISION?": [{"item": d["question"], "id": d["id"], "blocking": d.get("blocking", False), "meanwhile": d["meanwhile"]}
                                    for d in decisions],
        "WHAT NEEDS MY ACTION?": [{"item": s["artifact"], "id": s["id"], "unblocks": s["blocks"], "how": s["insertion"]}
                                  for s in slots if s["status"] != "SATISFIED" and s.get("whoActs") == "FOUNDER"],
        "WHAT ISN'T READY?": [{"item": s["artifact"], "id": s["id"], "state": SLOT_WORDS.get(s["status"], "UNKNOWN")}
                              for s in slots if s["status"] != "SATISFIED"] +
                             [{"item": sid, "id": sid, "state": "NOT CONNECTED (%s)" % v["admission"]} for sid, v in sy.items()
                              if v["connection"] != "CONNECTED"],
        "WHAT IS CONNECTED?": [{"item": sid, "scope": v["connectionDetail"]["scope"], "artifact": v["connectionDetail"]["artifact"],
                                "verifiedAt": v["connectionDetail"]["at"],
                                "whoCanUseIt": "requesters with a registered signing key: %s" % (", ".join(_requesters()) or
                                               "NONE yet -- only the builder's local connection check reaches it")}
                               for sid, v in sy.items() if v["connection"] == "CONNECTED"],
        "WHICH ADAPTERS EXIST BUT ARE NOT CONNECTED?": [{"item": sid, "why": v["admission"]} for sid, v in sy.items()
                                                       if v["adapter"] == "PRESENT" and v["connection"] != "CONNECTED"],
        "WHAT IS MISSING?": [{"item": s["artifact"], "id": s["id"], "who": s.get("whoActs")} for s in slots
                             if s["status"] in ("MISSING", "WAITING_ON_PRODUCT_WRITER", "FOUNDER_ACTION_PENDING", "EXTERNAL_PENDING")],
        "WHAT HAS ACTUALLY BEEN PROVEN?": [{"item": sid, "how": v["proof"]} for sid, v in sy.items() if v["proof"] != "UNPROVEN"] +
                                          [{"item": "%s connection" % sid, "how": "an answered request at the admitted identity, verified %s by the builder"
                                            % v["connectionDetail"]["at"]} for sid, v in sy.items() if v["connection"] == "CONNECTED"],
        "WHAT CHANGED?": [{"item": t.get("what") or t.get("summary") or str(t)[:120], "at": t.get("at")} for t in (state.get("timeline") or [])[-8:]],
        "IS IT INDEPENDENTLY REVIEWED?": [{"item": "No. Independent review is %s; only builder verification exists."
                                                   % next((SLOT_WORDS[s["status"]] for s in slots if s["id"] == "SLOT-INDEPENDENT-REVIEW"), "UNKNOWN")}],
    }


def build(state):
    return {"note": "derived from the state; an offline snapshot -- nothing here is live", "tier": TIER,
            "systems": systems(state), "slots": {s["id"]: SLOT_WORDS.get(s["status"], "UNKNOWN") for s in state.get("slots") or []},
            "decisions": {"decided": sorted(r["id"] for r in state["rulings"] if r.get("status") == "CURRENT"),
                          "undecided": [d["id"] for d in open_decisions(state)]},
            "questions": questions(state)}

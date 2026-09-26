"""CROSS-SYSTEM JOURNEYS (§032, §034, §035, §037, §087, §088).

J-001 FOUNDER PORTFOLIO BRIEF  "What changed across Lion Brand Studios?"  -> the No-Tech questions, from machine state.
J-002 FOUNDER DECISIONS        "What actually needs me?"                  -> only items that need human authority.
J-003 CAPTAIN RELAY            Captain presents a MIND result without strengthening it.

Every answer line carries an epistemic state. A section whose source record is broken degrades to RECORD_UNREADABLE
for that system only; it never takes the rest of the brief down.
"""
from .truth import forbid_strengthening, TruthViolation

NO_TECH = ("WHERE ARE WE?", "WHAT CHANGED?", "WHAT WORKS?", "WHAT IS STILL FAKE / SIMULATED?", "WHAT IS BLOCKED?",
           "WHAT NEEDS MONEY?", "WHAT NEEDS A PARTNER?", "WHAT NEEDS AN ASSET?", "WHAT NEEDS MY DECISION?",
           "WHAT CAN GO TO MARKET?", "WHAT CAN'T WE CLAIM YET?")


def _line(text, state, source=None):
    return {"text": text, "state": state, "source": source}


def _where(state):
    out = []
    for row in state["truthTable"]:
        try:
            if row["currentCandidate"] == "ARTIFACT_MISSING":
                out.append(_line("%s: no artifact supplied yet." % state["systems"][row["system"]]["name"], "OBSERVED",
                                 "registry"))
            else:
                adm = row.get("admittedCandidate")
                tail = (" Admitted to the Empire: %s%s." % (adm, "; the newer candidate waits as pending successor"
                                                            if row.get("pendingSuccessor") else "")) if adm else \
                       " Not admitted to the Empire."
                out.append(_line("%s: newest %s at %s — %s.%s" % (state["systems"][row["system"]]["name"],
                                                                row["currentCandidate"], row["commit"][:7],
                                                                row["verificationState"], tail), "OBSERVED", "intake"))
        except Exception as e:     # isolation: one broken record never breaks the brief
            out.append(_line("%s: RECORD_UNREADABLE (%s)" % (row.get("system", "?"), type(e).__name__), "UNKNOWN"))
    return out


def founder_brief(state, available=None):
    """available: which live peers are reachable right now. Default: none (Track 1 has no live transport)."""
    caps = state["capabilities"]
    works = {}
    for c in caps:
        if c["state"] in ("IMPLEMENTED", "VERIFIED"):
            works.setdefault(c["owner"], []).append(c["capabilityId"])
    answers = {q: [] for q in NO_TECH}
    answers["WHERE ARE WE?"] = _where(state)
    answers["WHAT CHANGED?"] = [_line("%s — %s: %s" % (e["at"][:10], e["system"], e["what"]), "OBSERVED", "timeline")
                               for e in state["timeline"][-8:]]
    for owner, ids in sorted(works.items()):
        name = state["systems"][owner]["name"]
        answers["WHAT WORKS?"].append(_line("%s: %d capabilities implemented and builder-tested (its own battery reproduced "
                                            "green by Track 1). Nothing is independently assured." % (name, len(ids)),
                                            "OBSERVED", "census"))
    for sid, s in sorted(state["systems"].items()):
        for c in s["candidates"]:
            lp = c.get("lastProbe")
            if lp and lp["state"] == "VERIFIED":
                answers["WHAT WORKS?"].append(_line(
                    "%s %s answered a live read-only probe on %s: identity, platform API and %d of its own laws held. "
                    "A probe is a moment, not a standing connection." % (s["name"], c["candidateId"], lp["at"][:10],
                                                                          sum(1 for v in lp["laws"].values() if v)),
                    "OBSERVED", "data/probes"))
    for sid, cp in sorted((state.get("capabilityProbes") or {}).items()):
        if cp.get("state") == "EXERCISED":
            answers["WHAT WORKS?"].append(_line(cp.get("summary") or "%s exercised %s." % (sid, cp.get("exercised")),
                                                "OBSERVED", "data/capabilities"))
    sim = [c for c in caps if c["state"] == "SIMULATED"]
    conn = sorted(sid for sid, g in state["gates"].items() if g["connectionState"] == "CONNECTED")
    answers["WHAT IS STILL FAKE / SIMULATED?"] = [
        _line("No live connection exists between any two systems. Every Edge Gate is a contract only; requests it would "
              "accept are still not delivered.", "OBSERVED", "gates") if not conn else
        _line("The only standing connections are the Empire transport's local, read-only connections to %s. Every other Edge "
              "Gate is a contract only; requests it would accept are still not delivered." % ", ".join(conn), "OBSERVED", "gates")] + [
        _line("%s is simulated." % c["capabilityId"], "OBSERVED") for c in sim] + [
        _line("%d capabilities are stated by the directive but have no artifact behind them."
              % sum(1 for c in caps if c["state"] == "ARTIFACT_MISSING"), "OBSERVED", "census")]
    answers["WHAT IS BLOCKED?"] = [_line("%s (%s)" % (i["summary"], i["id"]), "OBSERVED", "incidents")
                                   for i in state["incidents"] if i["severity"] in ("HIGH", "MEDIUM")]
    answers["WHAT NEEDS MONEY?"] = [_line("Unknown: no budget or commercial record has been supplied to Track 1.", "UNKNOWN")]
    cost = state.get("cost") or {}
    unmetered = sorted(sid for sid, c in cost.items() if sid in state["systems"]
                       and c["dimensions"]["MODEL_INFERENCE"] == "NONE_OBSERVED")
    if unmetered:
        answers["WHAT NEEDS MONEY?"].append(_line(
            "Running cost: %s run locally with no metered model use, by their own evidence. Every other system's running "
            "cost is unknown." % " and ".join(state["systems"][s]["name"] for s in unmetered), "OBSERVED", "cost"))
    answers["WHAT NEEDS A PARTNER?"] = [
        _line("An independent reviewer for MIND V3.1 (Review 02 has not started).", "OBSERVED", "MIND tag message"),
        _line("An independent reviewer for any UMBRELLA candidate (builder-tested only).", "OBSERVED", "RESTORE.txt")]
    answers["WHAT NEEDS AN ASSET?"] = [_line("%s: %s" % (m["system"], m["needed"]), "OBSERVED", "missing queue")
                                       for m in state["missingQueue"]]
    if state.get("assets"):
        cap = state["assets"]["captain"]
        answers["WHAT NEEDS AN ASSET?"].append(_line(
            "Captain canon assets: %d of %d approved (model, rig, still, animation, voice, costume, persona); no product may "
            "show Captain until persona and model are approved." % (sum(1 for v in cap.values() if v["state"] == "APPROVED"),
                                                                      len(cap)), "OBSERVED", "asset contracts"))
    answers["WHAT NEEDS MY DECISION?"] = [_line(d["question"], "OBSERVED", d["id"]) for d in founder_decisions(state)] or [
        _line("Nothing right now: every open question has a current Founder ruling.", "OBSERVED", "ruling register")]
    ready = [(sid, d) for sid, s in state["systems"].items() for d, v in s["readiness"].items() if v == "READY"]
    answers["WHAT CAN GO TO MARKET?"] = ([_line("Nothing yet. No system is READY on any readiness dimension; passing "
                                                 "tests is not launch readiness.", "OBSERVED", "readiness")] if not ready else
                                         [_line("%s is READY on %s" % r, "OBSERVED") for r in ready])
    answers["WHAT CAN'T WE CLAIM YET?"] = [_line(c, "OBSERVED", "MIND claim ceiling")
                                           for c in state["systems"]["MIND"].get("claimCeiling") or []] + [
        _line("That any two Lion Brand Studios systems talk to each other: the only connections run from the Empire transport, "
              "locally and read-only, to %s." % (", ".join(conn) or "no system"), "OBSERVED", "gates"),
        _line("That MIND synthesises the portfolio: the advisory contract (FR-T1-011) is built and enforced, but MIND "
              "ships no synthesis surface yet.", "OBSERVED", "capability mind.portfolio_synthesis")]
    return {"journey": "J-001", "question": "What changed across Lion Brand Studios?", "answers": answers,
            "mindSynthesis": mind_synthesis(state, available), "snapshot": state["snapshot"]}


def mind_synthesis(state, available):
    """Ruling FR-T1-011: synthesis comes from MIND through the advisory contract; see empire/synthesis.route."""
    from .synthesis import route
    return route(state, available)


STOP_CATEGORIES = ("canon", "product meaning", "irreversible commitment", "high-impact authority ambiguity",
                   "major accepted limitation", "repository integrity problem", "contradictory Founder rulings")


# Questions keyed by the incident's KEY (kind + systems), never by kind alone: two incidents of one kind can need two
# different decisions (sweep finding: the Captain-relay incident would have been shown MIND's synthesis question).
KEYED = {
    "PROSE_MACHINE_DISAGREEMENT:MIND": ("product meaning",
        "MIND is a screenplay reasoning engine, not a general brain. Should Empire synthesis (Founder brief, CEO "
        "intelligence) come from a different system, or should MIND's scope be widened in a separate MIND programme?",
        "Founder briefs are raw machine state, labelled 'no MIND synthesis'."),
    "PROSE_MACHINE_DISAGREEMENT:CAPTAIN_MIND,MIND": ("product meaning",
        "Captain Mind has no surface to relay another system's result. Should the Captain programme add one, or should "
        "the Empire keep its labelled relay harness?",
        "The relay is Track 1's SIMULATED / FEDERATION HARNESS, never presented as Captain."),
    "STALE_METADATA:LION_BEAT": ("canon", "Which Lion Beat candidate is the current ruled one? Please send its bundle.",
                                 "Lion Beat's candidate is UNKNOWN; stale metadata is not adopted."),
}


def _decision_for(i):
    if i["key"] in KEYED:
        cat, q, meanwhile = KEYED[i["key"]]
        return {"category": cat, "question": q, "meanwhile": meanwhile}
    if i["kind"] == "UNANCHORED_ARTIFACT":
        sha = i["summary"].split("sha256 ")[1].split(" ")[0] if "sha256 " in i["summary"] else "?"
        return {"category": "repository integrity problem",
                "question": "Send the checksum file for bundle %s… (carries %s)." % (sha[:16], ", ".join(i["systems"])),
                "meanwhile": "held at CHECKSUM_PENDING_VERIFICATION; not admitted"}
    return {"category": "product meaning", "question": "Decide how to resolve: %s" % i["summary"],
            "meanwhile": "held as recorded in incident %s" % i["id"]}


def founder_decisions(state):
    """Only what needs human authority (§035, §098). Each item names its stop category and what Track 1 does meanwhile."""
    out = []
    for i in state["incidents"]:
        if not i["needsFounder"]:
            continue
        out.append(dict(_decision_for(i), id="D-" + i["id"]))
    resolved = {r.get("resolves") for r in state["rulings"] if r.get("status") == "CURRENT" and r.get("resolves")}
    for q in state.get("openQuestions") or []:                   # §011: a question stays open until a ruling resolves it
        if q["id"] not in resolved:
            out.append({"id": "D-" + q["id"], "category": q["category"], "question": q["question"], "meanwhile": q["meanwhile"],
                        "blocking": q.get("blocking", False)})
    for r in state["rulings"]:
        # only an interpretation that explicitly asks for confirmation becomes a decision, with ITS OWN question
        if r.get("confirmationQuestion") and not r.get("resolvedBy"):
            out.append({"id": "D-" + r["id"], "category": "high-impact authority ambiguity",
                        "question": r["confirmationQuestion"], "meanwhile": r["trackOneInterpretation"]})
    return out


RELAY_WORDING = {"MODEL_OUTPUT": "MIND suggests", "HYPOTHESIS": "MIND thinks it possible that",
                 "PROPOSAL": "MIND proposes", "UNKNOWN": "MIND does not know whether",
                 "CONFLICTED": "MIND has conflicting information about", "OBSERVED": "It was observed that",
                 "VERIFIED_EVIDENCE": "WHITEBOXX verified that", "REPORTED": "It is reported that"}


def captain_relay(result, presented_state=None):
    """J-003: Captain phrases a result for a human. It may weaken, never strengthen, and never drops provenance."""
    src = result["state"]
    shown = presented_state or src
    forbid_strengthening(src, shown, who="Captain")
    if not result.get("provenance"):
        raise TruthViolation("Captain may not relay a result without provenance")
    return {"say": "%s %s" % (RELAY_WORDING.get(shown, "It is stated that"), result["text"]), "state": shown,
            "provenance": result["provenance"], "sourceState": src,
            "relayedBy": RELAY_HARNESS, "isCaptain": False}


# Ruling FR-T1-015: this relay is Track 1's harness, never a Captain capability. Every output says so.
RELAY_HARNESS = "SIMULATED / FEDERATION HARNESS (Track-1 stand-in; the real Captain Mind has no relay surface)"

"""PORTFOLIO SEARCH (§070), DECISION IMPACT (§069), WHAT-IF (§072) over the digital twin (§071).

Answers come from the derived state only. What-if results are labelled SIMULATION and never written back.
"""
import copy
import os

from .edgegate import build_gate
from .fabric import build_graph
from .journeys import founder_decisions
from .synthesis import route

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _owner_of(cap_id, state):
    return next((c["owner"] for c in state["capabilities"] if c["capabilityId"] == cap_id), None)


# ------------------------------------------------------------------------------------------------ search
def where_used(state, term):
    """'Where is Captain used?' — systems whose role or capabilities mention the term, and systems that may request a
    capability owned by a system whose name matches it."""
    t = term.lower()
    exact = {sid for sid, s in state["systems"].items() if t in (s["name"].lower(), sid.lower())}
    owners = exact or {sid for sid, s in state["systems"].items() if t in s["name"].lower() or t in sid.lower()}
    mentions = sorted({c["owner"] for c in state["capabilities"] if t in c["description"].lower()} - owners)
    requesters = sorted({e["from"] for e in state["graph"]["edges"]
                         if e["type"] == "MAY_REQUEST" and _owner_of(e["to"], state) in owners})
    return {"question": "Where is %s used?" % term, "owners": sorted(owners), "mentionedBy": mentions,
            "mayRequestByContract": requesters, "state": "OBSERVED"}


def depends_on(state, system):
    """'Which products depend on MIND?' — contract requesters, declared REQUIRES edges, and external pins."""
    reqs = sorted({e["from"] for e in state["graph"]["edges"]
                   if e["type"] == "MAY_REQUEST" and _owner_of(e["to"], state) == system})
    requires = sorted({e["from"] for e in state["graph"]["edges"] if e["type"] == "REQUIRES" and e["to"] == system})
    return {"question": "Which systems depend on %s?" % system, "byContract": reqs, "capabilitiesRequiring": requires,
            "pinnedByTrack2": bool((state["systems"].get(system) or {}).get("pinnedByTrack2")), "state": "OBSERVED"}


def needs_external(state):
    out = {}
    for c in state["capabilities"]:
        if c["state"] in ("ARTIFACT_MISSING", "BLOCKED_EXTERNAL"):
            out.setdefault(c["owner"], []).append(c["capabilityId"])
    return {"question": "Which projects need external assets?", "systems": {k: len(v) for k, v in sorted(out.items())},
            "queue": [m["system"] for m in state["missingQueue"]], "state": "OBSERVED"}


def lacks_assurance(state):
    return {"question": "What still lacks independent assurance?",
            "systems": sorted(sid for sid, s in state["systems"].items()
                              if s["readiness"]["INDEPENDENT_ASSURANCE"] != "INDEPENDENTLY_REVIEWED"),
            "track1": "this repository itself (builder-tested only)", "state": "OBSERVED"}


def shares(state, term):
    t = term.lower()
    return {"question": "Which systems share %s?" % term,
            "systems": sorted({c["owner"] for c in state["capabilities"] if t in c["description"].lower()}),
            "note": "stated capabilities are ARTIFACT_MISSING until an artifact proves them", "state": "OBSERVED"}


def ask(state, question):
    """Tiny router for the Founder's standard questions. Unknown questions are refused, not guessed."""
    q = question.lower()
    if q.startswith("where is") and "used" in q:
        return where_used(state, question[len("where is "):q.index(" used")].strip())
    if q.startswith("which products depend on") or q.startswith("which systems depend on"):
        name = question.rsplit(" ", 1)[-1].strip("?").upper()
        return depends_on(state, name)
    if "external asset" in q:
        return needs_external(state)
    if "independent assurance" in q:
        return lacks_assurance(state)
    if q.startswith("which systems share"):
        return shares(state, question[len("which systems share "):].strip("? "))
    return {"question": question, "state": "UNKNOWN", "answer": "not a question this cockpit can answer from machine state"}


# ------------------------------------------------------------------------------------------------ impact
def _repo_mentions(needle, bases=("empire", "tests", "data/seed", "data/lab", "data/founder")):
    hits = []
    for base in bases:
        for dp, _, fs in os.walk(os.path.join(ROOT, base)):
            for fn in sorted(fs):
                if fn.endswith((".py", ".json", ".md")):
                    p = os.path.join(dp, fn)
                    with open(p, encoding="utf-8", errors="replace") as f:
                        if needle in f.read():
                            hits.append(os.path.relpath(p, ROOT))
    return sorted(hits)


def impact(state, change):
    """change: {'kind': 'CANDIDATE_CHANGED'|'RULING_CHANGED', 'system' | 'ruling': ...}"""
    if change["kind"] == "CANDIDATE_CHANGED":
        sid = change["system"]
        s = state["systems"][sid]
        return {"change": change, "state": "OBSERVED",
                "capabilities": sorted(c["capabilityId"] for c in state["capabilities"] if c["owner"] == sid),
                "requestersToRepin": depends_on(state, sid)["byContract"],
                "externalPins": ["UMBRELLA_TRACK2"] if s.get("pinnedByTrack2") else [],
                "incidents": sorted(i["id"] for i in state["incidents"] if sid in i["systems"]),
                "labExperiments": sorted(x["id"] for x in state["lab"]["experiments"] if sid in x["systems"]),
                "readinessToReassess": sorted(d for d, v in s["readiness"].items() if v not in ("NOT_ASSESSED",)),
                "files": _repo_mentions(sid),
                "derived": "every file under state/, docs/ and cockpit/ (re-derive with scripts/build_state.py)"}
    if change["kind"] == "RULING_CHANGED":
        r = next((x for x in state["rulings"] if x["id"] == change["ruling"]), None)
        if r is None:
            return {"change": change, "state": "UNKNOWN", "answer": "no such ruling"}
        systems = sorted(state["systems"]) if "*" in r["systems"] else r["systems"]
        return {"change": change, "state": "OBSERVED", "systems": systems,
                "decisionsAffected": [d["id"] for d in founder_decisions(state) if d["id"] == "D-" + r["id"]],
                "files": _repo_mentions(r["id"]), "section": r["section"]}
    return {"change": change, "state": "UNKNOWN", "answer": "unknown change kind"}


# ------------------------------------------------------------------------------------------------ what-if
def whatif_disconnect(state, system):
    """SIMULATION: remove one system's artifact and re-derive gates and graph. Reports what is lost and proves that no
    other system's own record changed (failure isolation, §088)."""
    sim = copy.deepcopy(state)
    sim["systems"][system]["candidates"] = []
    sim["gates"] = {sid: build_gate(s, sim["capabilities"]) for sid, s in sim["systems"].items()}
    sim["gates"][system]["exported"] = {}
    sim["gates"][system]["identity"] = None
    sim["graph"] = build_graph(sim["systems"], sim["capabilities"], sim["gates"])
    before = {(e["from"], e["to"]) for e in state["graph"]["edges"] if e["type"] == "MAY_REQUEST"}
    after = {(e["from"], e["to"]) for e in sim["graph"]["edges"] if e["type"] == "MAY_REQUEST"}
    others_unchanged = all(sim["systems"][sid] == state["systems"][sid] and sim["gates"][sid] == state["gates"][sid]
                           for sid in state["systems"] if sid != system)
    return {"label": "SIMULATION", "whatIf": "%s is disconnected" % system,
            "lostContractEdges": sorted("%s -> %s" % e for e in before - after),
            "gainedContractEdges": sorted("%s -> %s" % e for e in after - before),
            "labExperimentsAffected": sorted(x["id"] for x in state["lab"]["experiments"] if system in x["systems"]),
            "otherSystemsRecordsUnchanged": others_unchanged,
            "mindSynthesis": route(sim, {})["state"]}                  # the route's real state, never a stored phrase


def whatif_upgrade(state, system, new_api):
    """SIMULATION: the system's platform API moves to new_api. Which callers at today's version would still be accepted?"""
    from .edgegate import compatible
    old = state["gates"][system]["schemaVersions"].get("platformApi")
    pin = (state["systems"][system].get("pinnedByTrack2") or {}).get("platformApi") or {}
    t2 = pin.get("PLATFORM_API_VERSION")
    return {"label": "SIMULATION", "whatIf": "%s platform API %s -> %s" % (system, old, new_api),
            "empireCallersAt%s" % old: "ACCEPTED" if old and compatible(old, new_api) else "REFUSED",
            "track2PinnedCallerAt%s" % t2: ("ACCEPTED" if t2 and compatible(t2, new_api) else "REFUSED") if t2 else "n/a",
            "policy": state["gates"][system]["schemaVersions"].get("policy")}

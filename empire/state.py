"""EMPIRE STATE: one deterministic derivation from the committed evidence (the portfolio digital twin, §071).

    build_state() -> {systems, capabilities, gates, graph, truthTable, incidents, missingQueue, timeline, rulings,
                      track2Intake, snapshot}

No wall-clock time enters the state: re-deriving from the same evidence gives byte-identical output, which is what
the drift check (scripts/build_state.py --check) relies on.
"""
import hashlib
import json
import os

from .census import load_inputs, build_registry, build_capabilities, truth_table
from .cost import cost_states
from .assets import summary as asset_summary
from .edgegate import build_gate
from .fabric import build_graph, detect_incidents, missing_queue, feed_queue, timeline, mermaid

# Where Track 1 and Track 2 overlap by function. Neither side's version wins by volume (§064, §104): each pair is
# compared on evidence at convergence; until then both are preserved.
OVERLAP = {
    "portfolio registry": ("umbrella/portfolio/registry.py", "empire/census.py"),
    "artifact intake": ("umbrella/portfolio/intake.py", "empire/intake.py"),
    "no-tech founder answers": ("umbrella/portfolio/notech.py", "empire/journeys.py"),
    "single writer": ("umbrella/portfolio/writer.py", "empire/lock.py"),
    "truth vocabulary": ("umbrella/federation/truth.py", "empire/truth.py"),
    "capability graph": ("umbrella/mesh/graph.py", "empire/fabric.py"),
    "system manifests / edge contract": ("umbrella/manifests.py", "empire/edgegate.py"),
}


def _suite_line(t):
    if not t:
        return "NOT_RUN: the Track-2 gate needs MIND-MASTER.bundle and the WHITEBOXX bundle (not supplied)"
    a = t.get("accounting") or {}
    return ("%s: %s discovered, %s never started (setup needs WHITEBOXX), %s ran: %s passed, %s not passing; %s. "
            "Causes %s. Dependencies from anchored bundles at Track 2's pins; WHITEBOXX absent. Not Track 2's gate."
            % (t["result"], a.get("discovered"), a.get("neverStarted"), a.get("testsRun"), a.get("passed"),
               a.get("testsNotPassing"), a.get("explanation"), t.get("causes")))


def track2_lane(inp, systems):
    """§062: verify a Track-2 package; never trust it for coming from our own team."""
    u = systems.get("UMBRELLA_TRACK2", {})
    # found by CLASSIFICATION (which was keyed by content hash), never by upload name (FR-T1-020)
    name, art = next(((n, a) for n, a in sorted(inp["artifacts"].items())
                      if (a.get("classification") or {}).get("class") == "TRACK2_REFERENCE"), (None, {}))
    f = inp["facts"].get("UMBRELLA@universal-01", {})
    checks = {
        "packageSha256": "VERIFIED" if art.get("hashState") == "VERIFIED_AGAINST_ANCHOR" else "NOT_VERIFIED",
        "candidateIdentity": "VERIFIED" if art.get("identityConfirmed") else "NOT_VERIFIED",
        "tree": "OBSERVED (RESTORE.txt claims no tree)",
        "tests": _suite_line(inp.get("track2Suite")),
        "compatibilityContract": "PRESENT: manifest versions %s" % sorted({m.get("manifestVersion") for m in
                                                                           f.get("manifests", {}).values() if isinstance(m, dict)}),
        "exportedApis": "%d python modules under umbrella/" % len(f.get("modules", [])),
        "migrationNotes": "ABSENT (no TRACK-2 -> EMPIRE package has been sent)",
        "limitations": "builder-tested only, not independently reviewed",
    }
    present = set(f.get("modules", []))
    overlap = [{"function": k, "track2": t2, "track1": t1, "track2Present": t2 in present,
                "classification": "UNDECIDED — compare on evidence at UMBRELLA-CONVERGENCE-01"}
               for k, (t2, t1) in OVERLAP.items()]
    suite = inp.get("track2Suite") or {}
    return {"suite": {k: suite.get(k) for k in ("result", "ran", "passed", "final", "causes", "dependencies", "absent", "nature",
                                                 "accounting")},
            "package": name, "packageSha256": art.get("sha256"), "classifiedAs": "TRACK-2 / EXTERNAL FEDERATION CORE (FR-T1-013, FR-T1-021)",
            "candidate": u.get("candidates", [{}])[0].get("candidateId"),
            "checks": checks, "verdict": "VERIFIED_IN_PART / NOT_YET_ADOPTABLE",
            "why": "It is not a frozen TRACK-2 -> EMPIRE package, and its own gate cannot be reproduced here.",
            "overlap": overlap}


def build_state(root=None):
    inp = load_inputs(root)
    systems = build_registry(inp)
    caps = build_capabilities(inp, systems)
    gates = {sid: build_gate(s, caps) for sid, s in systems.items()}
    graph = build_graph(systems, caps, gates)
    incidents = detect_incidents(inp, systems, caps)
    tl = timeline(inp)
    fq = feed_queue(inp, systems)
    evidence_digest = hashlib.sha256(json.dumps([inp["index"], inp["repro"], sorted(inp["facts"])], sort_keys=True)
                                     .encode()).hexdigest()
    out = _assemble(inp, systems, caps, gates, graph, incidents, tl, fq, evidence_digest)
    from .slots import derive as _slots                                  # §013: derived from evidence, never hand-set
    out["slots"] = _slots(out, root or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    out["openQuestions"] = inp.get("openQuestions") or []
    from .status_model import build as _status                          # §025: the one status model, derived last
    out["statusModel"] = _status(out)
    from .collection_map import build as _map                            # COLLECTION-X §001: one card per product
    out["collectionMap"] = _map(out)
    from .knowledge import catalogue as _claims                           # COLLECTION-X §011: the claims, clock-free
    out["claims"] = _claims(out)
    from .market import build as _market                                  # COLLECTION-X §005: the ladder, clock-free
    from .passport import build as _passport                              # COLLECTION-X §006: one standard document each
    out["market"] = _market(out)
    out["passports"] = {sid: _passport(out, sid) for sid in sorted(out["systems"])}
    from .radar import scan as _radar                                     # COLLECTION-X §004: findings, never changes
    out["radar"] = _radar(out)
    from .brains import facts as _brains                                  # COLLECTION-X §021: what each brain owns, mechanically
    out["brains"] = _brains(out)
    from .ledgers import build as _ledgers                                # COLLECTION-X §034: five ledgers, derived
    import os as _os
    out["ledgers"] = _ledgers(out, root or _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
    return out


def _assemble(inp, systems, caps, gates, graph, incidents, tl, fq, evidence_digest):
    return {
        "snapshot": {"kind": "OFFLINE_SNAPSHOT", "latestEvent": tl[-1]["at"] if tl else None,
                     "evidenceDigest": evidence_digest,
                     "notice": "A record of what Track 1 verified. It says nothing about what is live right now."},
        "systems": systems, "capabilities": caps, "gates": gates, "graph": graph, "mermaid": mermaid(graph, systems),
        "truthTable": truth_table(inp, systems), "incidents": incidents, "feedQueue": fq, "missingQueue": missing_queue(fq),
        "timeline": tl, "rulings": inp["rulings"]["rulings"], "decisions": inp["decisions"]["decisions"],
        "track2Intake": track2_lane(inp, systems), "lab": inp["lab"], "cost": cost_states(inp, systems),
        "capabilityProbes": {p["system"]: p for p in sorted(inp.get("capabilityProbes", []), key=lambda p: p["at"])}, "assets": asset_summary(inp),
        "intake": inp["index"], "reproductions": {k: {x: v.get(x) for x in ("result", "ran", "commit", "tree", "seconds", "gateDetail", "verdict",
                                                                              "sourceUnchanged", "environment", "carrier", "route")}
                                                   for k, v in inp["repro"].items()},
    }

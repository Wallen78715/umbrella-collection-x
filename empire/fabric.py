"""EMPIRE GRAPH (§012), INCIDENT REGISTER (§059), MISSING QUEUE (§061), TIMELINE (§067).

All generated mechanically from the registry, the census, the gates and the intake records.
"""
from .edgegate import evaluate

GRAPH_EDGES = ("OWNS", "MAY_REQUEST", "MAY_ADVISE", "MAY_VERIFY", "MAY_READ", "MAY_WRITE", "MAY_NOT_WRITE",
               "REQUIRES", "BLOCKED_BY", "EXTERNAL_REQUIRED", "AUTHORIZES")


def build_graph(systems, capabilities, gates):
    nodes = [{"id": "FOUNDER", "kind": "HUMAN_AUTHORITY"}]
    edges = []
    for sid, s in systems.items():
        nodes.append({"id": sid, "kind": "SYSTEM", "state": "PRESENT" if s["candidates"] else "ARTIFACT_MISSING"})
        edges.append({"from": "FOUNDER", "to": sid, "type": "AUTHORIZES"})
    for c in capabilities:
        nodes.append({"id": c["capabilityId"], "kind": "CAPABILITY", "state": c["state"]})
        edges.append({"from": c["owner"], "to": c["capabilityId"], "type": "OWNS"})
        for d in c["dependencies"]:
            edges.append({"from": c["capabilityId"], "to": d, "type": "REQUIRES"})
            if not systems.get(d, {}).get("candidates"):
                edges.append({"from": c["capabilityId"], "to": d, "type": "BLOCKED_BY"})
        if c["state"] in ("ARTIFACT_MISSING", "BLOCKED_EXTERNAL"):
            edges.append({"from": c["capabilityId"], "to": "EXTERNAL", "type": "EXTERNAL_REQUIRED"})
    # contract edges: evaluate every (requester, READ capability) pair through the real gate
    for rid, r in systems.items():
        cur = next((c for c in r["candidates"] if c["label"] == "current"), None)
        for tid, g in gates.items():
            if tid == rid:
                continue
            for cid, cap in g["exported"].items():
                req = {"requester": {"systemId": rid, "identityKey": cur["identityKey"] if cur else None},
                       "capability": cid, "apiVersion": g["schemaVersions"].get("platformApi")}
                v = evaluate(g, req, systems)
                if cap["kind"] == "READ" and v["verdict"] == "ACCEPT_BY_CONTRACT":
                    edges.append({"from": rid, "to": cid, "type": "MAY_REQUEST", "deliverable": v["deliverable"]})
                if cap["kind"] == "WRITE":
                    edges.append({"from": rid, "to": cid, "type": "MAY_NOT_WRITE", "reasons": v["reasons"]})
    if "MIND" in systems:
        edges.append({"from": "MIND", "to": "FOUNDER", "type": "MAY_ADVISE"})
    if "WHITEBOXX" in systems:
        edges.append({"from": "WHITEBOXX", "to": "EMPIRE", "type": "MAY_VERIFY",
                      "state": "ARTIFACT_MISSING" if not systems["WHITEBOXX"]["candidates"] else "CONTRACT_ONLY"})
    if "CAPTAIN_MIND" in systems:
        edges.append({"from": "CAPTAIN_MIND", "to": "FOUNDER", "type": "MAY_ADVISE", "note": "communication only"})
    return {"nodes": nodes, "edges": edges}


def mermaid(graph, systems):
    lines = ["graph LR", "  FOUNDER((Founder))"]
    for sid, s in systems.items():
        label = s["name"].replace('"', "'")
        lines.append('  %s["%s"]' % (sid, label) if s["candidates"] else '  %s[/"%s: missing"/]' % (sid, label))
    seen = set()
    for e in graph["edges"]:
        if e["type"] == "MAY_REQUEST":
            owner = e["to"].split(".")[0].upper()
            key = (e["from"], owner)
            if key not in seen and owner in systems:
                seen.add(key)
                lines.append("  %s -. may request .-> %s" % key)
        if e["type"] == "MAY_ADVISE":
            lines.append("  %s -. advises .-> FOUNDER" % e["from"])
    lines.append("  FOUNDER == authorizes ==> MIND")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------------------- incidents
def detect_incidents(inp, systems, capabilities):
    inc = []

    def add(kind, systems_, summary, evidence, regression, severity="MEDIUM", needsFounder=False):
        inc.append({"id": "INC-%03d" % (len(inc) + 1), "kind": kind, "systems": systems_, "summary": summary,
                    "evidence": evidence, "regression": regression, "severity": severity, "needsFounder": needsFounder,
                    "status": "OPEN"})

    dups = sorted(n for n, i in inp["index"].items() if i["class"] == "DUPLICATE")
    if dups:
        add("DUPLICATE_UPLOAD", [], "%d of %d uploads are byte-identical re-wrappings of another upload"
            % (len(dups), len(inp["index"])), ["duplicateCheck confirmed by sha256 in data/intake/artifacts/%s.json" % d
                                               for d in dups], "tests/test_intake.py::test_duplicate_claim_is_hash_checked",
            severity="LOW")
    unanchored = {}
    for sid, s in systems.items():
        for c in s["candidates"]:
            if c["hashAnchor"] == "UNANCHORED":
                unanchored.setdefault(c["artifactSha256"], []).append((sid, c["candidateId"]))
    for sha, users in sorted(unanchored.items()):
        add("UNANCHORED_ARTIFACT", sorted({u[0] for u in users}), "bundle sha256 %s has no independent checksum; it "
            "carries %s" % (sha, ", ".join("%s %s" % u for u in users)), ["intake hashState RECORDED_UNANCHORED"],
            "tests/test_census.py::test_unanchored_bundle_raises_one_incident", needsFounder=True)
    by_artifact = {}
    for sid, s in systems.items():
        cur = next((c for c in s["candidates"] if c["label"] == "current"), None)
        if cur:
            by_artifact.setdefault(cur["artifactSha256"], []).append(sid)
    for sha, sids in sorted(by_artifact.items()):
        if len(sids) > 1:
            add("SOVEREIGNTY_DEPENDENCY", sids, "%s share one recovery artifact (bundle %s…): %s cannot be restored "
                "without the other's bundle, so its recovery package is not independent (directive §083)"
                % (" and ".join(sids), sha[:12], sids[-1]), ["registry candidates share artifactSha256"],
                "tests/test_census.py::test_shared_recovery_artifact_is_an_incident", needsFounder=False)
    pin = systems.get("MIND", {}).get("pinnedByTrack2")
    cur = next((c for c in systems.get("MIND", {}).get("candidates", []) if c["label"] == "current"), None)
    if pin and cur and pin.get("commit") != cur["commit"]:
        add("STALE_CANDIDATE", ["UMBRELLA_TRACK2", "MIND"],
            "Track-2 UMBRELLA pins MIND at %s (%s, platform API %s); the current MIND candidate is %s (%s, API 1.4.0)"
            % (pin.get("tag"), pin["commit"][:7], (pin.get("platformApi") or {}).get("PLATFORM_API_VERSION"),
               cur["candidateId"], cur["commit"][:7]),
            ["facts/UMBRELLA__universal-01.json manifests.MIND_MANIFEST", "facts/MIND__v31c2.json provenance"],
            "tests/test_gates.py::test_stale_candidate_refused", severity="HIGH")
    brain = systems.get("MIND", {}).get("machineIdentity") or ""
    if "cinematic" in brain.lower():
        add("PROSE_MACHINE_DISAGREEMENT", ["MIND"],
            "The directive describes MIND as a general THINK/MODEL/EXPLAIN brain and plans portfolio synthesis on it; "
            "MIND's own passport says: %s. Portfolio synthesis is NOT_IMPLEMENTED on MIND." % brain,
            ["directive §013, §034", "passport identity.brain", "capability mind.general_reasoning = NOT_IMPLEMENTED"],
            "tests/test_journeys.py::test_brief_does_not_fake_mind_synthesis", severity="HIGH", needsFounder=True)
    lb = (systems.get("LION_BEAT", {}).get("reportedByTrack2") or {})
    if any("Candidate 4" in n for n in (lb.get("notes") or [])):
        add("STALE_METADATA", ["LION_BEAT"], "Track-2 registry records Lion Beat as 'Founder states Candidate 4'; ruling "
            "FR-T1-006 forbids Candidate-4-era metadata overriding the current ruled candidate, and no Lion Beat artifact "
            "was supplied: current candidate is UNKNOWN", ["facts/UMBRELLA__universal-01.json portfolioRegistry.LION_BEAT"],
            "tests/test_census.py::test_lion_beat_candidate4_not_adopted", needsFounder=True)
    missing = [sid for sid, s in systems.items() if not s["candidates"]]
    if missing:
        add("MISSING_ARTIFACT", missing, "%d Empire systems have no artifact in Track 1" % len(missing),
            ["registry recovery = ARTIFACT_MISSING"], "tests/test_census.py::test_missing_systems_export_nothing")
    if systems.get("UMBRELLA_TRACK2"):
        add("MISSING_BUNDLE", ["UMBRELLA_TRACK2", "WHITEBOXX"], "Track-2 UMBRELLA gate cannot be reproduced: it needs "
            "MIND-MASTER.bundle (f54f6cbc…) and whiteboxx-pre-external-01.bundle (81fb7ffe…), neither supplied",
            ["UMBRELLA-HANDOFF.md pins", "materialize.py refuses substitutes"], "tests/test_state.py::test_track2_lane_blocks_without_pins")
    cap_probe = next((p for p in sorted(inp.get("probes", []), key=lambda p: p["at"], reverse=True)
                      if p.get("system") == "CAPTAIN_MIND" and p.get("state") == "VERIFIED"), None)
    if cap_probe is not None and cap_probe.get("relaySurface") is False:
        add("PROSE_MACHINE_DISAGREEMENT", ["CAPTAIN_MIND", "MIND"],
            "The directive's Captain-asks-MIND journey (§037) needs Captain to relay another system's result; the "
            "probed Captain Mind (%s) has no relay surface. The journey runs only with Track 1's Empire-side relay "
            "standing in for Captain." % cap_probe.get("mindVersion"),
            ["data/probes/captain_mind.json relaySurface=false", "directive §015, §037"],
            "tests/test_captain_live.py::test_no_relay_surface_is_recorded", severity="MEDIUM")
    for ob in inp.get("observations", []):
        add(ob["kind"], ob["systems"], ob["summary"], ob["evidence"], ob.get("regression", "for the owning system"),
            severity=ob.get("severity", "LOW"))
    return inc


def missing_queue(systems):
    q = []
    for sid, s in systems.items():
        if not s["candidates"]:
            q.append({"system": sid, "needed": "a frozen bundle (git) or archive with a checksum sidecar and an identity claim",
                      "scaffold": "registry entry, Edge Gate exporting nothing, stated capabilities as ARTIFACT_MISSING",
                      "pinnedElsewhere": s.get("pinnedByTrack2")})
    q.append({"system": "COMMANDER_VAULT", "needed": "the Commander Vault artifact (directive §061); probed Captain Mind "
              "reports captain_vault NOT CONNECTED", "scaffold": "Captain probe law vaultNotConnected guards against a "
              "fabricated vault"})
    q.append({"system": "UMBRELLA_TRACK2 dependencies", "needed": "MIND-MASTER.bundle sha256 f54f6cbc…, "
              "WHITEBOXX-PRE-EXTERNAL-01-HANDOFF.zip (bundle sha256 81fb7ffe…)", "scaffold": "TRACK2_INTAKE lane records the gap"})
    q.append({"system": "LION-BRAND-STUDIOS-MASTER-ARCHIVE-2026-09-25", "needed": "the master archive named in directive §004",
              "scaffold": "intake pipeline ready; seed entries needed per artifact"})
    return q


def timeline(inp):
    ev = []
    for fid, f in inp["facts"].items():
        pv = f.get("provenance", {})
        if fid.startswith("MIND"):
            for a in inp["artifacts"].values():
                for loc_rec in _bundles(a.get("inspection", {})):
                    t = loc_rec.get("tags", {}).get(pv.get("ref"))
                    if t and t.get("taggerDate"):
                        ev.append({"at": t["taggerDate"], "event": "CANDIDATE_FROZEN", "system": "MIND",
                                   "what": "%s (%s)" % (pv["ref"], t["commit"][:7])})
    for a in inp["artifacts"].values():
        for b in _bundles(a.get("inspection", {})):
            for ref, t in b.get("tags", {}).items():
                if ref.startswith("umbrella-") and t.get("taggerDate"):
                    ev.append({"at": t["taggerDate"], "event": "CANDIDATE_FROZEN", "system": "UMBRELLA_TRACK2",
                               "what": "%s (%s)" % (ref, t["commit"][:7])})
            br = b.get("branches", {}).get("heads/umbrella-universal-01")
            if br:
                ev.append({"at": br["committerDate"], "event": "LINE_ADVANCED", "system": "UMBRELLA_TRACK2",
                           "what": "umbrella-universal-01 at %s" % br["commit"][:7]})
    ev.append({"at": inp["rulings"]["source"]["received"], "event": "FOUNDER_DIRECTIVE", "system": "*",
               "what": "Track-1 directive received (%d rulings registered)" % len(inp["rulings"]["rulings"])})
    uniq = {(e["at"], e["event"], e["system"], e["what"]): e for e in ev}
    return sorted(uniq.values(), key=lambda e: (e["at"], e["what"]))


def _bundles(rec):
    if rec.get("kind") == "GIT_BUNDLE":
        yield rec
    for sub in (rec.get("nested") or {}).values():
        yield from _bundles(sub)

"""§101 EXACT CANDIDATE DOCUMENT and §100 ENDGAME CHECKLIST, derived from the Empire state.

Identity (commit, tree, tag, bundle, checksum) cannot live inside the tree it describes; it is bound by the tag message
and by the EMPIRE-PACKAGE/1 manifest produced after tagging (scripts/make_package.py). Everything else is here.
Known limitations are DERIVED from state, so a limitation disappears only when the state that causes it changes.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# §100: every endgame item, the evidence that covers it, and whether the evidence is continuous or taken at freeze
ENDGAME = (
    ("project intake checks", "data/intake/INDEX.json", "tests/test_intake.py", "CONTINUOUS"),
    ("capability census", "state/capabilities.json", "tests/test_census.py", "CONTINUOUS"),
    ("route census", "state/gates.json", "tests/test_gates.py", "CONTINUOUS"),
    ("cross-product journeys", "state/founder-brief.json", "tests/test_journeys.py", "PARTIAL"),
    ("plug/unplug", "state/whatif.json", "tests/test_query.py", "CONTINUOUS"),
    ("degraded-state campaign", "state/campaigns.json", "tests/test_campaigns.py", "CONTINUOUS"),
    ("hostile campaign", "state/campaigns.json", "tests/test_campaigns.py", "CONTINUOUS"),
    ("mutation campaign", "scripts/mutation.py", "tests/test_harness.py", "AT_FREEZE"),
    ("stale-state campaign", "state/campaigns.json", "tests/test_gates.py", "CONTINUOUS"),
    ("identity campaign", "state/campaigns.json", "tests/test_gates.py", "CONTINUOUS"),
    ("authority campaign", "state/campaigns.json", "tests/test_synthesis.py", "CONTINUOUS"),
    ("recovery", "scripts/resume_check.py", "tests/test_resume.py", "CONTINUOUS"),
    ("clean room", "scripts/battery.py", "tests/test_lock.py", "AT_FREEZE"),
    ("portfolio artifact census", "state/feed-queue.json", "tests/test_state.py", "CONTINUOUS"),
    ("cockpit truth audit", "cockpit/index.html", "tests/test_state.py", "CONTINUOUS"),
    ("documentation drift audit", "scripts/build_state.py", "tests/test_state.py", "CONTINUOUS"),
)
PARTIAL_WHY = {"cross-product journeys": "journeys run on machine state and simulated products; no two real products "
                                         "are connected yet"}


def known_limitations(state):
    lim = []
    conn = sorted(sid for sid, g in state["gates"].items() if g["connectionState"] == "CONNECTED")
    if not conn:
        lim.append("No standing connection between any systems: every Edge Gate is contract-only; probes are dated moments.")
    else:                                                    # a connection never silences the limitation; it names itself
        lim.append("Standing connections exist only for %s: %s. Every other Edge Gate is contract-only; probes are dated moments."
                   % (", ".join(conn), " | ".join("%s -- %s" % ((state["gates"][s].get("connection") or {}).get("scope", "scope unknown"),
                                                             (state["gates"][s].get("connection") or {}).get("artifact", "artifact unknown")) for s in conn)))
    if any(r["id"] == "FR-T1-015" for r in state["rulings"]):
        lim.append("The Captain relay is a SIMULATED / FEDERATION HARNESS; the real Captain Mind has no relay surface.")
    syn = next((c for c in state["capabilities"] if c["capabilityId"] == "mind.portfolio_synthesis"), None)
    if syn and syn["state"] != "IMPLEMENTED":
        lim.append("MIND portfolio synthesis: contract enforced, route BLOCKED_CAPABILITY_ABSENT (FR-T1-011).")
    missing = sorted(s for s, x in state["systems"].items() if not x["candidates"])
    if missing:
        lim.append("%d systems have no artifact: %s." % (len(missing), ", ".join(missing)))
    pend = [c["candidateId"] for s in state["systems"].values() for c in s["candidates"]
            if c["hashAnchor"] == "CHECKSUM_PENDING_VERIFICATION"]
    if pend:
        lim.append("Checksum pending: %s (FR-T1-014)." % ", ".join(pend))
    if any(i["kind"] == "SOVEREIGNTY_DEPENDENCY" for i in state["incidents"]):
        lim.append("Captain Mind can only be restored from MIND's bundle (§083).")
    t2 = state["track2Intake"]
    lim.append("Track 2: %s; its official gate cannot run without WHITEBOXX." % t2["verdict"])
    lim.append("Shared-universe and asset/rights/localization contracts are exercised on SIMULATED or synthetic records only.")
    if any(v != "INDEPENDENTLY_REVIEWED" for v in [s["readiness"]["INDEPENDENT_ASSURANCE"] for s in state["systems"].values()]):
        lim.append("Builder-verified only: no independent assurance of Track 1 or of any product (FR-T1-016).")
    lim.append("The mutation campaign runs in slices because one builder command is limited to 300 seconds.")
    return lim


def build(state):
    routes = sorted({(e["from"], e["to"]) for e in state["graph"]["edges"] if e["type"] == "MAY_REQUEST"})
    checklist = []
    for item, evidence, test, mode in ENDGAME:
        ok = os.path.exists(os.path.join(ROOT, evidence)) and os.path.exists(os.path.join(ROOT, test))
        status = ("MISSING_EVIDENCE" if not ok else "PARTIAL" if mode == "PARTIAL" else
                  "EVIDENCED_AT_FREEZE" if mode == "AT_FREEZE" else "EVIDENCED")
        checklist.append({"item": item, "status": status, "evidence": evidence, "test": test,
                          "note": PARTIAL_WHY.get(item, "evidence/CANDIDATE-<n>-EVIDENCE.json" if mode == "AT_FREEZE" else "")})
    return {
        "identity": "bound outside the tree: the candidate tag message and the EMPIRE-PACKAGE/1 manifest beside the bundle",
        "registry": {sid: {"admitted": s.get("admittedCandidate"), "pendingSuccessor": s.get("pendingSuccessor"),
                           "recovery": s["recovery"]} for sid, s in sorted(state["systems"].items())},
        "capabilityGraph": {"nodes": len(state["graph"]["nodes"]), "edges": len(state["graph"]["edges"]),
                            "capabilities": len(state["capabilities"])},
        "routeInventory": [{"from": a, "to": b, "deliverable": False} for a, b in routes],
        "onboardedSystems": sorted(s for s, x in state["systems"].items() if x.get("admitted")),
        "missingSystems": sorted(s for s, x in state["systems"].items() if not x["candidates"]),
        "hostile": state.get("campaignSummary"),
        "recovery": "git clone <bundle>; checkout the candidate tag; python3 scripts/battery.py --strict; "
                    "scripts/resume_check.py chooses the newest Track-1 bundle among uploads",
        "knownLimitations": known_limitations(state),
        "externalBlockers": [m["system"] for m in state["missingQueue"]],
        "reviewState": "BUILDER_VERIFIED_ONLY",
        "endgameChecklist": checklist,
    }


def package_manifest(doc, identity, evidence):
    """The EMPIRE-PACKAGE/1 manifest for a frozen Track-1 candidate. identity: {tag, branch, commit, tree, bundleSha256};
    evidence: the candidate's committed evidence record."""
    import glob
    apis = [{"surface": "empire/%s" % os.path.basename(p), "kind": "library"} for p in sorted(glob.glob(os.path.join(ROOT, "empire", "*.py")))
            if not p.endswith("__init__.py")]
    apis += [{"surface": "scripts/%s" % os.path.basename(p), "kind": "command"} for p in sorted(glob.glob(os.path.join(ROOT, "scripts", "*.py")))]
    b, mu = evidence.get("battery", {}), evidence.get("mutation", {})
    return {"spec": "EMPIRE-PACKAGE/1", "track": "TRACK1", "builder": "umbrella-empire-builder (Claude Opus 5.5)",
            "candidate": identity,
            "tests": {"command": b.get("command"), "result": b.get("result"), "count": b.get("tests"),
                      "evidence": evidence.get("_path")},
            "mutation": {"command": mu.get("command") or mu.get("method"), "result": mu.get("result"),
                         "evidence": evidence.get("_path")},
            "compatibilityContract": {"name": "Empire Edge Gate contract + EMPIRE-PACKAGE/1", "version": "1",
                                      "document": "empire/edgegate.py; docs/TRACK2-TO-EMPIRE-PACKAGE-SPEC.md"},
            "exportedApis": apis, "migrationNotes": "NONE: first Track-1 package",
            "limitations": doc["knownLimitations"], "externalBlockers": doc["externalBlockers"],
            "reviewState": doc["reviewState"],
            "recovery": {"method": doc["recovery"], "verifiedBy": "clean room: %s" % evidence.get("cleanRoom", {}).get("result")}}


def markdown(doc):
    out = ["# Track-1 exact candidate (§101)", "",
           "Generated by `scripts/build_state.py`. Identity: %s." % doc["identity"], "",
           "**Review state:** %s. **Onboarded (admitted, contract only):** %s. **Missing:** %s." % (
               doc["reviewState"], ", ".join(doc["onboardedSystems"]) or "none", ", ".join(doc["missingSystems"])), "",
           "**Graph:** %(nodes)d nodes, %(edges)d edges, %(capabilities)d capabilities." % doc["capabilityGraph"], "",
           "## Route inventory (contract only, none deliverable)", ""]
    out += ["- %s → %s" % (r["from"], r["to"]) for r in doc["routeInventory"]]
    out += ["", "## Endgame checklist (§100)", "", "| Item | Status | Evidence | Test |", "|---|---|---|---|"]
    out += ["| %s | %s | `%s` | `%s` |" % (c["item"], c["status"] + (" (%s)" % c["note"] if c["note"] else ""),
                                            c["evidence"], c["test"]) for c in doc["endgameChecklist"]]
    out += ["", "## Known limitations (derived from state)", ""] + ["- " + x for x in doc["knownLimitations"]]
    out += ["", "## External blockers (Founder's order)", ""] + ["- " + x for x in doc["externalBlockers"]]
    out += ["", "## Recovery", "", doc["recovery"]]
    return "\n".join(out) + "\n"

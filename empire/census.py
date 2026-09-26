"""SYSTEM REGISTRY (§009) + CAPABILITY CENSUS (§010) + PORTFOLIO TRUTH TABLE (§007).

Derived only from: data/intake (machine evidence Track 1 produced), data/seed (which evidence belongs to whom, and
Founder-stated roles), data/founder (rulings). Nothing here is typed as fact by hand. A capability that has no
Track-1 evidence is ARTIFACT_MISSING or REPORTED, never IMPLEMENTED.
"""
import json
import os

from .identity import candidate_identity
from .truth import CAPABILITY_STATES, READINESS_DIMENSIONS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# MIND platform operations, classified from the passport's own write_boundary / platform laws.
MIND_WRITE_OPS = {"ingest": "writes MIND's own project store", "anchor": "writes MIND's own story clock",
                  "register_source": "writes MIND's source register", "reveal_secret": "writes MIND's knowledge store",
                  "register_ingestor": "mutates the MIND process (not a store)"}
MIND_READ_OPS = {"doctor": "health self-check (non-mutating)", "report": "reads a derived report",
                 "resolve_evidence": "resolves one MIND evidence id to its source", "to_json": "serialises state",
                 "validate_bridge_request": "checks a bridge request's shape and authority (connects nothing)",
                 "validate_bridge_response": "checks a bridge response's shape and authority (connects nothing)",
                 "validate_hz_output": "checks a Hollywood Zero output's shape (HZ is not connected)"}


def load_json(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return json.load(f)


def load_inputs(root=None):
    base = root or ROOT
    def rd(*p):
        with open(os.path.join(base, *p), encoding="utf-8") as f:
            return json.load(f)
    facts = {}
    fdir = os.path.join(base, "data", "intake", "facts")
    for n in sorted(os.listdir(fdir)):
        if n.endswith(".json"):                            # a stray temporary file is never read as a fact (H16)
            facts[n[:-5].replace("__", "@")] = rd("data", "intake", "facts", n)
    artifacts = {}
    adir = os.path.join(base, "data", "intake", "artifacts")
    for n in sorted(os.listdir(adir)):
        if n.endswith(".json"):
            r = rd("data", "intake", "artifacts", n)
            artifacts[record_key(r, n)] = r
    cdir = os.path.join(base, "data", "connections")
    connections = []
    for n in (sorted(os.listdir(cdir)) if os.path.isdir(cdir) else []):
        if n.endswith(".json"):
            try:
                connections.append(dict(rd("data", "connections", n), _file=n))
            except (ValueError, OSError) as e:                        # unreadable evidence is REJECTED visibly, never a crash
                connections.append({"_file": n, "_unreadable": str(e)[:160]})
    oq = rd("data", "founder", "open-questions.json")["questions"] if os.path.exists(os.path.join(base, "data", "founder", "open-questions.json")) else []
    return {"openQuestions": oq, "connections": connections, "seed": rd("data", "seed", "systems.json"), "uploads": rd("data", "seed", "uploads.json"),
            "index": rd("data", "intake", "INDEX.json"), "repro": rd("data", "intake", "reproductions.json"),
            "facts": facts, "artifacts": artifacts, "rulings": rd("data", "founder", "rulings.json"),
            "decisions": rd("data", "founder", "decisions.json"), "lab": rd("data", "lab", "lab.json"),
            "feedOrder": rd("data", "seed", "feed-order.json"),
            "capabilityProbes": [pr for n in sorted(os.listdir(os.path.join(base, "data", "capabilities")))
                                 if n.endswith(".json") for pr in rd("data", "capabilities", n)["probes"]]
            if os.path.isdir(os.path.join(base, "data", "capabilities")) else [],
            "intakeRun": rd("data", "intake", "RUN.json"),
            "anchorClaims": {a["sha256"] for a in rd("data", "intake", "ANCHORS.json").get("anchors", [])},
            "seedAnchors": {v for e in rd("data", "seed", "uploads.json")["artifacts"].values()
                            for k, v in (e.get("anchors") or {}).items() if k == v}
            if os.path.exists(os.path.join(base, "data", "intake", "RUN.json")) else None,
            "track2Suite": rd("data", "intake", "track2-suite.json")
            if os.path.exists(os.path.join(base, "data", "intake", "track2-suite.json")) else None,
            "observations": rd("data", "seed", "observations.json")["observations"],
            "probes": [pr for n in sorted(os.listdir(os.path.join(base, "data", "probes")))
                       if n.endswith(".json") for pr in rd("data", "probes", n)["probes"]]
            if os.path.isdir(os.path.join(base, "data", "probes")) else []}


def record_key(record, filename):
    """The record's own name (members of an estate have names their flattened file name cannot carry, R3)."""
    return record.get("recordName") or record.get("artifact") or filename[:-5]


def _tag_lines(msg):
    out = {}
    for ln in (msg or "").splitlines():
        if ":" in ln:
            k, v = ln.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _bundle_hash_state(inp, bundle_sha):
    ranked = sorted(inp["artifacts"].items(), key=lambda kv: (kv[1].get("classification") or {}).get("class") == "DUPLICATE")
    for name, art in ranked:
        for loc, r in _walk(art.get("inspection", {})):
            if r.get("sha256") == bundle_sha and r.get("kind") == "GIT_BUNDLE" and r.get("derived"):
                # a raw repository carried as files has NO hash of its own: at most its carrier archive is verified
                carrier = r["derived"].get("carrierSha256")
                carrier_own = (any(s["ok"] for _, p in _walk(art["inspection"]) for s in p.get("sidecars", []) if s["claimed"] == carrier)
                               or carrier in inp.get("anchorClaims", ()) or carrier in inp.get("seedAnchors", ()))
                return {"artifact": name, "anchor": "CARRIER_HASH_VERIFIED" if carrier_own else "CONTAINER_ANCHORED",
                        "carrier": carrier}
            if r.get("sha256") == bundle_sha and r.get("kind") == "GIT_BUNDLE":
                anchored = any(s["ok"] for _, p in _walk(art["inspection"]) for s in p.get("sidecars", [])
                               if s["claimed"] == bundle_sha)
                ext = bool(inp["index"].get(name, {}).get("externalAnchors"))      # the CONTAINER's own checksum
                ext_own = bundle_sha in inp.get("anchorClaims", ())               # an uploaded checksum naming THIS bundle
                recorded = bundle_sha in inp.get("seedAnchors", ())                # recorded by a separately sourced document
                return {"artifact": name, "anchor": ("SIDECAR_AND_EXTERNAL_VERIFIED" if anchored and (ext or ext_own) else
                                                     "SIDECAR_VERIFIED" if anchored else
                                                     "EXTERNAL_VERIFIED" if ext_own else
                                                     "RECORDED_HASH_VERIFIED" if recorded else
                                                     "CONTAINER_ANCHORED" if ext else   # FR-T1-038: not admissible
                                                     "CHECKSUM_PENDING_VERIFICATION")}
    return {"artifact": None, "anchor": "NOT_IN_INTAKE"}


def _walk(rec):
    yield None, rec
    for sub in (rec.get("nested") or {}).values():
        yield from _walk(sub)


BATTERY_ACCEPTED = ("GREEN", "PORTABLE_VERIFICATION_CARRIER")     # one list for admission, readiness and customs


def _carrier_ok(repro, commit, tree):
    """FR-T1-039: a run at the verification carrier counts only when every field is present and proves it."""
    c = repro.get("carrier") or {}
    return (c.get("frozenProductCommit") == commit and c.get("frozenProductTree") == tree
            and c.get("verificationCarrierCommit") == repro.get("commit") and c.get("verificationCarrierTree") == repro.get("tree")
            and bool(c.get("canonicalProductManifest")) and c.get("byteIdentity") is True and c.get("sourceStability") is True
            and c.get("verifierResult") == "GREEN" and repro.get("result") == "GREEN" and c.get("recoveryVerify") is True)


def _reproduced(repro, commit, tree):
    """H23: a reproduction counts for a candidate only when it ran at THAT candidate's commit and tree; a run at another
    commit (for example a product's transfer or recovery route) is recorded as such and never admits."""
    if not repro:
        return "NOT_RUN"
    if (repro.get("commit"), repro.get("tree")) != (commit, tree):
        return "PORTABLE_VERIFICATION_CARRIER" if _carrier_ok(repro, commit, tree) else "REPRODUCED_AT_OTHER_COMMIT"
    return repro.get("result", "NOT_RUN")


def _candidate(inp, system, label, fact_id=None, repro_id=None):
    """One candidate row, with the strongest verification state the evidence supports and no stronger."""
    fact = inp["facts"].get(fact_id) if fact_id else None
    repro = inp["repro"].get(repro_id) if repro_id else None
    if fact and "provenance" in fact:
        pv = fact["provenance"]
        commit, tree, bsha, ref = pv["commit"], pv["tree"], pv["bundleSha256"], pv["ref"]
    elif repro:
        commit, tree, bsha, ref = repro["commit"], repro["tree"], repro["bundleSha256"], repro_id
    else:
        return None
    confirmed = any(c["commit"] == commit and c["tree"] == tree
                    for a in inp["artifacts"].values() for c in a.get("identityConfirmed", []))
    hs = _bundle_hash_state(inp, bsha)
    row = candidate_identity(system["systemId"], system["repositoryId"], ref, ref, commit, tree, bsha)
    by_pin = bool(repro and repro.get("pinSource") and repro.get("result") == "GREEN")
    row.update(label=label, identityState="CONFIRMED" if confirmed else ("CONFIRMED_BY_PIN" if by_pin else "OBSERVED"),
               hashAnchor=hs["anchor"],
               artifact=hs["artifact"], reproduced=_reproduced(repro, commit, tree),
               testsRan=(repro or {}).get("ran"))
    return row


def build_registry(inp):
    t2 = inp["facts"].get("UMBRELLA@universal-01", {})
    t2reg = t2.get("portfolioRegistry", {})
    aliases = inp["seed"]["trackTwoRegistryAliases"]
    systems = {}
    for s in inp["seed"]["systems"]:
        sid = s["systemId"]
        cands = []
        for label in ("current", "reviewed"):
            c = _candidate(inp, s, label, (s.get("facts") or {}).get(label), (s.get("reproductions") or {}).get(label))
            if c:
                cands.append(c)
        reported = t2reg.get(aliases.get(sid, ""), {})
        readiness = {d: "NOT_ASSESSED" for d in READINESS_DIMENSIONS}
        readiness["FEDERATION"] = "NONE"
        readiness["INDEPENDENT_ASSURANCE"] = "NONE"
        if any(c["reproduced"] in BATTERY_ACCEPTED for c in cands):
            readiness["TECHNOLOGY"] = "BUILDER_TESTED"
        entry = {
            "systemId": sid, "name": s["name"], "role": s["role"], "roleSource": "directive §" + s["section"],
            "trustDomain": s["trustDomain"], "privacyClass": s["privacyClass"], "childFacing": s["childFacing"],
            "candidates": cands, "readiness": readiness,
            "connectionState": "NOT_CONFIGURED",       # Track 1 has configured no live transport to any system
            "recovery": "RESTORABLE_FROM_BUNDLE" if cands else "ARTIFACT_MISSING",
            "reportedByTrack2": {k: reported.get(k) for k in ("maturity", "review", "notes", "blockers")} if reported else None,
            "externalBlockers": [], "reviewStatus": "UNKNOWN",
            "empireParticipant": s["producerKind"] != "TRACK2",
        }
        if not cands:
            entry["externalBlockers"].append("ARTIFACT_MISSING: no artifact for %s has been supplied to Track 1" % s["name"])
        systems[sid] = entry
    _enrich_mind(inp, systems)
    _enrich_track2(inp, systems)
    _attach_probes(inp, systems)
    _admit(systems, inp["facts"].get("LINEAGE", {}).get("pairs", []))
    _attach_connections(inp, systems)
    return systems


def _attach_connections(inp, systems):
    """§005/§006: CONNECTED only from committed evidence of an answered request that travelled gate -> kernel -> the
    system's own adapter, restored at the ADMITTED identity (commit AND tree). Anything less stays NOT_CONFIGURED,
    and rejected evidence is shown, never silently dropped."""
    for rec in inp.get("connections", []):
        filed = systems.get(rec.get("_file", "")[:-5])
        if rec.get("_unreadable"):
            if filed:
                filed["externalBlockers"].append("CONNECTION_EVIDENCE_UNREADABLE: %s" % rec["_unreadable"])
            continue
        if rec.get("_file") and rec["_file"] != "%s.json" % rec.get("system"):   # evidence is bound to its own file
            for s_ in (filed, systems.get(rec.get("system"))):
                if s_:
                    s_["externalBlockers"].append("CONNECTION_EVIDENCE_MISFILED: %s claims %s" % (rec["_file"], rec.get("system")))
            continue
        s = systems.get(rec.get("system"))
        if not s:
            continue
        adm = next((c for c in s["candidates"] if c["identityKey"] == s.get("admitted")), None)
        ident = rec.get("identity") or {}
        ok = (adm is not None and rec.get("gateVerdict") == "ACCEPT_BY_CONTRACT" and rec.get("kernelState") == "RESULT"
              and rec.get("probeState") == "VERIFIED" and ident.get("commit") == adm["commit"] and ident.get("tree") == adm["tree"])
        if ok:
            if "SIMULATION" in str(rec.get("scope") or "").upper():                       # §018: a simulation is never production evidence
                s["externalBlockers"].append("CONNECTION_EVIDENCE_REJECTED: %s -- scope is a SIMULATION" % rec.get("evidenceFile"))
                continue
            s["connectionState"] = "SHADOW" if rec.get("mode") == "SHADOW" else "CONNECTED"   # §017: shadow observes only
            s["connection"] = {k: rec[k] for k in ("scope", "artifact", "capability", "at")}
            s["connection"]["evidence"] = "data/connections/%s.json" % rec["system"]
        else:
            s["externalBlockers"].append("CONNECTION_EVIDENCE_REJECTED: the record does not prove an answered request at the admitted identity")


ANCHORED = ("SIDECAR_VERIFIED", "SIDECAR_AND_EXTERNAL_VERIFIED", "EXTERNAL_VERIFIED", "RECORDED_HASH_VERIFIED")


def admissible(c):
    """Customs law: bytes anchored by a checksum (FR-T1-014/018), own battery green, passport probe VERIFIED (FR-T1-017)."""
    return (c["hashAnchor"] in ANCHORED and c["reproduced"] in BATTERY_ACCEPTED
            and (c.get("lastProbe") or {}).get("state") == "VERIFIED")


def by_lineage(cands, pairs):
    """Newest first, by git ancestry: X is newer than Y when Y is an ancestor of X. Candidates with no proven relation
    keep their seed order (label 'current' first) as a fallback, and that fallback is reported, not hidden."""
    anc = {(p["ancestor"], p["descendant"]) for p in pairs}
    depth = {c["commit"]: sum(1 for o in cands if (o["commit"], c["commit"]) in anc) for c in cands}
    return sorted(cands, key=lambda c: (-depth[c["commit"]], c["label"] != "current"))


def _admit(systems, pairs=()):
    """The admitted candidate is the newest admissible one BY LINEAGE; a newer candidate that is not admissible yet is
    recorded as the pending successor. Historical candidates never override a newer admissible one (FR-T1-020)."""
    for s in systems.values():
        ordered = by_lineage(s["candidates"], pairs)
        s["lineageOrder"] = [c["candidateId"] for c in ordered]
        adm = next((c for c in ordered if admissible(c)), None)
        s["admitted"] = adm["identityKey"] if adm else None
        s["admittedCandidate"] = adm["candidateId"] if adm else None
        s["pendingSuccessor"] = (ordered[0]["candidateId"] if adm and ordered and ordered[0] is not adm else None)


def _attach_probes(inp, systems):
    """Every candidate gets its latest dated probe. A VERIFIED probe moves FEDERATION to PARTIAL, never further."""
    for sid, s in systems.items():
        for c in s["candidates"]:
            pr = [p for p in inp.get("probes", []) if p.get("system") == sid
                  and p.get("pin", {}).get("commit") == c["commit"] and p.get("pin", {}).get("tree") == c["tree"]]
            if pr:
                last = sorted(pr, key=lambda p: p["at"])[-1]
                c["lastProbe"] = {"state": last["state"], "at": last["at"], "laws": last.get("laws"),
                                  "note": "a dated read-only probe, not a standing connection"}
        if any((c.get("lastProbe") or {}).get("state") == "VERIFIED" for c in s["candidates"]):
            s["readiness"]["FEDERATION"] = "PARTIAL"


def _enrich_mind(inp, systems):
    m = systems["MIND"]
    cur = inp["facts"].get("MIND@v31c2", {})
    tl = _tag_lines(cur.get("tagMessage"))
    p = cur.get("passport", {})
    m["reviewStatus"] = "Review 01 attacked d54de94; V3.1 repairs it. %s. %s" % (
        tl.get("Findings", "findings: UNKNOWN"), "Independent assurance: " + tl.get("Independent assurance", "UNKNOWN"))
    m["machineIdentity"] = p.get("identity", {}).get("brain")
    m["externalState"] = p.get("external_state")
    m["knownLimitations"] = [x["limitation"] for x in p.get("known_limitations", [])]
    m["claimCeiling"] = p.get("claim_ceiling")
    m["truthSemantics"] = {"nativeClasses": p.get("outputs", {}).get("truth_classes"),
                           "atEmpireBoundary": "MODEL_OUTPUT (ruling FR-T1-003: MIND output is never evidence or canon)"}
    m["authorityCeiling"] = "ADVISORY"
    m["externalBlockers"].append("Independent review of V3.1 (Review 02) not started")
    for c in m["candidates"]:
        if c["hashAnchor"] == "CHECKSUM_PENDING_VERIFICATION":
            m["externalBlockers"].append("CHECKSUM_PENDING_VERIFICATION: bundle sha256 %s… needs its checksum file (ruling FR-T1-014: "
                                         "a message is not a checksum)" % c["artifactSha256"][:12])
    systems["MIND"]["readiness"]["INDEPENDENT_ASSURANCE"] = "PARTIAL"   # Review 01 happened on d54de94; none on V3.1


def _enrich_track2(inp, systems):
    t2 = inp["facts"].get("UMBRELLA@universal-01", {})
    man = t2.get("manifests", {})
    u = systems["UMBRELLA_TRACK2"]
    u["reviewStatus"] = "Builder-tested only; not independently reviewed (RESTORE.txt)"
    u["recovery"] = "RESTORABLE_FROM_BUNDLE (gate needs MIND-MASTER + WHITEBOXX bundles: not supplied)"
    u["externalBlockers"].append("Umbrella's own gate cannot run: MIND-MASTER.bundle and WHITEBOXX bundle not supplied")
    wm = man.get("WHITEBOXX_MANIFEST", {})
    if wm:
        systems["WHITEBOXX"]["pinnedByTrack2"] = dict(wm.get("candidateIdentity", {}), state="REPORTED")
    cm = man.get("CAPTAIN_MIND_MANIFEST", {})
    systems["CAPTAIN_MIND"]["authorityCeiling"] = "COMMUNICATION_ONLY"
    systems["CAPTAIN_MIND"]["reviewStatus"] = "No review record in any supplied artifact"
    if cm:
        systems["CAPTAIN_MIND"]["track2Version"] = cm.get("systemVersion")
    mm = man.get("MIND_MANIFEST", {})
    if mm:
        systems["MIND"]["pinnedByTrack2"] = dict(mm.get("candidateIdentity", {}), platformApi=mm.get("protocolVersions"),
                                                 state="REPORTED")
    systems["WHITEBOXX"]["authorityCeiling"] = "VERIFY_ONLY (no business decisions: FR-T1-004)"


# --------------------------------------------------------------------------------------------------- capabilities
def _cap(cid, owner, description, state, **kw):
    assert state in CAPABILITY_STATES, state
    c = {"capabilityId": cid, "owner": owner, "description": description, "state": state,
         "input": kw.get("input", "UNKNOWN"), "output": kw.get("output", "UNKNOWN"),
         "truthState": kw.get("truth", "UNKNOWN"), "authorityCeiling": kw.get("ceiling", "NONE"),
         "privacyScope": kw.get("privacy", "UNKNOWN"), "dependencies": kw.get("deps", []),
         "freshness": kw.get("freshness", "UNKNOWN"), "degraded": kw.get("degraded", "UNKNOWN"),
         "evidence": kw.get("evidence", []), "maturity": kw.get("maturity", "UNKNOWN"), "writes": kw.get("writes"),
         "surface": kw.get("surface", True)}
    return c


def build_capabilities(inp, systems):
    caps = []
    p = inp["facts"].get("MIND@v31c2", {}).get("passport", {})
    r = inp["repro"].get("mind-v31-closure-candidate-2", {})
    ev = ["MIND passport @ mind-v31-closure-candidate-2", "own battery reproduced by Track-1 intake: %s, %s tests"
          % (r.get("result"), r.get("ran"))]
    fmt = ", ".join(sorted(p.get("inputs", {}).get("screenplay_formats", {}).keys())) + " + shot-list CSV"
    fresh = p.get("freshness", {}).get("stale_derived_state", "UNKNOWN")
    unplug = p.get("unplug_behaviour", "UNKNOWN")
    ops = p.get("public_callable_surfaces", {}).get("platform_operations", [])
    for op in ops:
        if op in MIND_WRITE_OPS:
            caps.append(_cap("mind." + op, "MIND", MIND_WRITE_OPS[op], "IMPLEMENTED", writes="MIND_OWN_STATE",
                             input=fmt if op == "ingest" else "operator/Founder-authorised request",
                             output="MIND store change, via engine refusals", truth="MODEL_OUTPUT", ceiling="OWN_STATE_ONLY",
                             privacy="PROJECT_CONTENT", freshness=fresh, degraded=unplug, evidence=ev, maturity="BUILDER_TESTED"))
        elif op in MIND_READ_OPS:
            caps.append(_cap("mind." + op, "MIND", MIND_READ_OPS[op], "IMPLEMENTED", writes=None,
                             input="MIND project", output="truth-labelled result", truth="MODEL_OUTPUT", ceiling="ADVISORY",
                             privacy="PROJECT_CONTENT", freshness=fresh, degraded=unplug, evidence=ev, maturity="BUILDER_TESTED"))
        else:
            caps.append(_cap("mind." + op, "MIND", "unclassified platform operation", "UNKNOWN", evidence=ev))
    _mark_exercised(caps, exercised_by(inp, "MIND"), "mind.", needs_truth=True)
    caps.append(_cap("mind.hz_exchange", "MIND", "exchange cinematic analyses with Hollywood Zero (%s)"
                     % ", ".join(p.get("public_callable_surfaces", {}).get("hz_output_kinds", [])), "BLOCKED_EXTERNAL",
                     deps=["HOLLYWOOD_ZERO"], evidence=["passport external_state.hollywood_zero = %s"
                                                        % p.get("external_state", {}).get("hollywood_zero")]))
    caps.append(_cap("mind.general_reasoning", "MIND", "general-purpose reasoning outside screenplays (e.g. portfolio synthesis)",
                     "NOT_IMPLEMENTED", evidence=["passport identity.brain: %s" % p.get("identity", {}).get("brain"),
                                                  "passport external_state.model_provider = %s"
                                                  % p.get("external_state", {}).get("model_provider")]))
    caps.append(_cap("mind.portfolio_synthesis", "MIND", "advisory portfolio synthesis under the FR-T1-011 contract "
                     "(synthesize, explain, compare, identify dependencies, frame decisions)", "NOT_IMPLEMENTED",
                     input="empire/synthesis.build_request (cited machine state)", output="ADVISORY statements with citations",
                     truth="MODEL_OUTPUT", ceiling="ADVISORY",
                     evidence=["contract ready and enforced: empire/synthesis.py, tests/test_synthesis.py",
                               "MIND passport identity.brain: %s" % p.get("identity", {}).get("brain"),
                               "no such operation in MIND's platform_operations"]))
    cr = inp["repro"].get("captain-mind@3018537", {})
    cm = inp["facts"].get("UMBRELLA@universal-01", {}).get("manifests", {}).get("CAPTAIN_MIND_MANIFEST", {})
    for cid, spec in (cm.get("capabilities") or {}).items():
        caps.append(_cap(cid, "CAPTAIN_MIND", "surface %s (identified by Track 2)" % spec.get("surface"),
                         "IMPLEMENTED" if cr.get("result") == "GREEN" else "REPORTED", truth="MODEL_OUTPUT",
                         ceiling="COMMUNICATION_ONLY", privacy="CONVERSATION",
                         evidence=["Track-2 manifest (REPORTED)", "own battery at 3018537 reproduced by Track 1: %s, %s tests"
                                   % (cr.get("result"), cr.get("ran"))], maturity="BUILDER_TESTED"))
    caps.extend(_captain_self_census(inp, cr))
    _mark_exercised(caps, exercised_by(inp, "CAPTAIN_MIND"), "captain_mind.self.", needs_truth=False)
    wm = inp["facts"].get("UMBRELLA@universal-01", {}).get("manifests", {}).get("WHITEBOXX_MANIFEST", {})
    for cid, spec in (wm.get("capabilities") or {}).items():
        caps.append(_cap(cid, "WHITEBOXX", "%s — %s" % (spec.get("surface"), spec.get("limits", "")), "ARTIFACT_MISSING",
                         ceiling="VERIFY_ONLY", evidence=["Track-2 manifest (REPORTED); artifact not supplied to Track 1"]))
    for s in inp["seed"]["systems"]:
        for i, name in enumerate(s.get("statedCapabilities", [])):
            caps.append(_cap("%s.stated.%02d" % (s["systemId"].lower(), i + 1), s["systemId"], name, "ARTIFACT_MISSING",
                             privacy=s["privacyClass"], evidence=["Founder directive §%s ('may include'): stated, not observed"
                                                                  % s["section"]]))
    ids = [c["capabilityId"] for c in caps]
    assert len(ids) == len(set(ids)), "duplicate capability ids"
    return caps


def _mark_exercised(caps, cp, prefix, needs_truth):
    """Attach 'exercised' evidence to the capabilities whose operations the probe ran successfully. MIND's operations
    must also answer with truth labels; Captain's behaviours are checked by the probe itself."""
    if not cp:
        return
    for c in caps:
        if not c["capabilityId"].startswith(prefix):
            continue
        op = c["capabilityId"][len(prefix):]
        ran = [k for k in cp["ops"] if k == op or k.startswith(op + ".")]
        if ran and all(cp["ops"][k].get("ok") and (cp["ops"][k].get("truth") or not needs_truth) for k in ran):
            c["exercised"] = {"state": "EXERCISED", "at": cp["at"], "ops": ran}
            c["evidence"].append("exercised by Track 1 at %s in a disposable workspace on synthetic input: %s behaved as "
                                 "declared (capability probe; quality not judged)" % (cp["at"], ", ".join(ran)))


def exercised_by(inp, system):
    """Latest EXERCISED capability probe of a system's ADMITTED candidate (capability probes never affect admission)."""
    ok = [p for p in inp.get("capabilityProbes", []) if p.get("system") == system and p.get("state") == "EXERCISED"]
    return sorted(ok, key=lambda p: p["at"])[-1] if ok else None


def _captain_self_census(inp, repro):
    """Captain's internal capabilities, from Captain's OWN status() under a VERIFIED probe. Internal: never exported
    through Captain's Edge Gate (surface=False). Without a VERIFIED probe nothing is added: no census from prose."""
    from .captain_live import STATE_MAP
    pr = sorted((p for p in inp.get("probes", []) if p.get("system") == "CAPTAIN_MIND" and p.get("state") == "VERIFIED"),
                key=lambda p: p["at"])
    if not pr:
        return []
    green = repro.get("result") == "GREEN"
    out = []
    for name, v in sorted(pr[-1].get("capabilities", {}).items()):
        state = STATE_MAP.get(v["state"], "UNKNOWN")
        if state == "IMPLEMENTED" and not green:
            state = "REPORTED"
        out.append(_cap("captain_mind.self." + name, "CAPTAIN_MIND", "Captain reports %s: %s%s"
                        % (name, v["state"], (" (" + v["note"] + ")") if v.get("note") else ""), state,
                        truth="MODEL_OUTPUT" if state == "IMPLEMENTED" else "REPORTED", ceiling="COMMUNICATION_ONLY",
                        privacy="CONVERSATION", surface=False, maturity="BUILDER_TESTED" if state == "IMPLEMENTED" else "UNKNOWN",
                        evidence=["Captain status() self-report under a VERIFIED probe at %s" % pr[-1]["at"],
                                  "Captain's own evidence note: %s" % (v.get("evidence") or "none"),
                                  "own battery at 3018537 reproduced by Track 1: %s, %s tests" % (repro.get("result"), repro.get("ran"))]))
    return out


def truth_table(inp, systems):
    rows = []
    for sid, s in systems.items():
        cur = next((c for c in s["candidates"] if c["label"] == "current"), None)
        alts = [c["candidateId"] for c in s["candidates"] if c["label"] != "current"]
        if s.get("pinnedByTrack2"):
            alts.append("Track-2 pin %s (%s)" % (s["pinnedByTrack2"].get("tag") or s["pinnedByTrack2"].get("commit", "")[:12],
                                                 s["pinnedByTrack2"]["state"]))
        rows.append({
            "system": sid, "currentCandidate": cur["candidateId"] if cur else "ARTIFACT_MISSING",
            "commit": cur["commit"] if cur else None, "tree": cur["tree"] if cur else None,
            "bundle": cur["artifact"] if cur else None, "sha256": cur["artifactSha256"] if cur else None,
            "source": "Track-1 intake" if cur else "none",
            "verificationState": ("%s identity, %s hash, battery %s" % (cur["identityState"], cur["hashAnchor"], cur["reproduced"]))
                                 if cur else "ARTIFACT_MISSING",
            "historicalAlternatives": alts, "missingMaterial": [b for b in s["externalBlockers"] if "MISSING" in b or "not supplied" in b],
            "reviewState": s["reviewStatus"], "externalBlockers": s["externalBlockers"],
            "admittedCandidate": s.get("admittedCandidate"), "pendingSuccessor": s.get("pendingSuccessor")})
    return rows

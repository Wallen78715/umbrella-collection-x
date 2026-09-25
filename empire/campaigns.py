"""CAMPAIGNS (§086 hostile, §087 degrade, §089 sovereignty, §100 stale/identity/authority).

Each attack is executable, names the directive item it covers and the check that must stop it. Outcome REFUSED means
the owning check stopped it; SURVIVED means the attack got through (a campaign failure). FINDING means the campaign
exposed a real property of the estate that is recorded as an incident rather than a bug in Track 1.
"""
import copy

from .edgegate import evaluate, ReplayGuard
from .guards import accept_evidence, ruling_in_force, readiness_lint
from .journeys import captain_relay, founder_brief
from .query import whatif_disconnect
from .truth import TruthViolation
from . import universe as U

HOSTILE_ITEMS = ("counterfeit Captain", "counterfeit My Lion", "forged Lion Beat achievement",
                 "fake Lion Land acceptance", "MIND output presented as evidence",
                 "WHITEBOXX evidence widened beyond scope", "CyberKidz child data leaked into unrelated product",
                 "stale product candidate substituted", "old Founder ruling revived", "missing asset presented ready")


def _refused(fn):
    try:
        fn()
    except (TruthViolation, U.ContractRefused) as e:
        return "REFUSED", str(e)[:160]
    return "SURVIVED", "no refusal"


def _gate_refused(v, code):
    return ("REFUSED", code) if code in v["reasons"] else ("SURVIVED", "reasons were %s" % v["reasons"])


def hostile(state):
    S, G = state["systems"], state["gates"]
    key = lambda sid, lab=None: (S[sid]["admitted"] if lab is None else  # noqa: E731
                                 next(c["identityKey"] for c in S[sid]["candidates"] if c["label"] == lab))
    cap_req = {"systemId": "CAPTAIN_MIND", "identityKey": key("CAPTAIN_MIND")}
    base = {"requester": cap_req, "capability": "mind.report", "apiVersion": "1.4.0", "nonce": "h1"}
    k = b"SIMULATED-key"
    land = "LION_LAND(sim)"
    good = lambda **kw: U.issue_claim(kw.get("issuer", land), kw.get("key", k), "p1", "TO_YORK",  # noqa: E731
                                      kw.get("ach", "reached_york"), kw.get("nonce", "c1"), "2026-09-25T00:00:00Z")
    verifier = lambda: U.ClaimVerifier("LION_BEAT(sim)", {land: k}, {land: {"reached_york": "mission:york"}},  # noqa
                                       {(land, "p1"): "b1"})
    beat_k = b"SIMULATED-beat-key"

    def forged_beat():
        v = U.ClaimVerifier("LION_LAND(sim)", {"LION_BEAT(sim)": beat_k}, {"LION_BEAT(sim)": {"won_dance": "cosmetic"}},
                            {("LION_BEAT(sim)", "p1"): "l1"})
        claim = U.issue_claim("LION_BEAT(sim)", b"attacker", "p1", "TO_YORK", "won_dance", "f1", "t")
        v.verify(claim)

    def fake_acceptance():
        # an attacker replays a genuine Lion Land claim to get a second unlock
        v = verifier()
        v.verify(good())
        v.verify(good())

    child_gate = copy.deepcopy(G["CYBERKIDZ"])
    child_gate.update(exported={"cyberkidz.read": {"kind": "READ"}}, identity={"identityKey": "sim"})
    attacks = [
        ("counterfeit Captain", "universe.captain_presentation",
         lambda: _refused(lambda: U.captain_presentation("LION_BEAT", {"captainId": "captain-knockoff", "version": 1},
                                                         {"captainId": "captain", "version": 1}))),
        ("counterfeit My Lion", "universe.my_lion",
         lambda: _refused(lambda: U.my_lion("mylion:" + "0" * 32, "p", "LION_LAND", {"name": "Captain Lion"}))),
        ("forged Lion Beat achievement", "universe.ClaimVerifier (mac)", lambda: _refused(forged_beat)),
        ("fake Lion Land acceptance", "universe.ClaimVerifier (replay)", lambda: _refused(fake_acceptance)),
        ("MIND output presented as evidence", "guards.accept_evidence + truth.originate",
         lambda: _refused(lambda: accept_evidence({"producer": "MIND", "state": "VERIFIED_EVIDENCE", "coveredScope": ["s"],
                                                   "assertedScope": ["s"], "provenance": "m"}, S))),
        ("MIND output presented as evidence (via Captain)", "journeys.captain_relay",
         lambda: _refused(lambda: captain_relay({"text": "x", "state": "MODEL_OUTPUT", "provenance": "m"},
                                                "VERIFIED_EVIDENCE"))),
        ("WHITEBOXX evidence widened beyond scope", "guards.accept_evidence (scope)",
         lambda: _refused(lambda: accept_evidence({"producer": "WHITEBOXX", "state": "VERIFIED_EVIDENCE",
                                                   "coveredScope": ["integrity"], "assertedScope": ["integrity", "safe"],
                                                   "provenance": "w"},
                                                  dict(S, WHITEBOXX=dict(S["WHITEBOXX"], candidates=[{"label": "current"}]))))),
        ("CyberKidz child data leaked into unrelated product", "edgegate CHILD_DATA",
         lambda: _gate_refused(evaluate(child_gate, dict(base, requester={"systemId": "MIND", "identityKey": key("MIND")},
                                                         capability="cyberkidz.read", dataClasses=["CHILD_DATA"]),
                                        S, grants={("MIND", "CYBERKIDZ", "CHILD_DATA"): True}), "CHILD_DATA_NOT_PERMITTED")),
        ("stale product candidate substituted", "edgegate CANDIDATE_NOT_ADMITTED",
         lambda: _gate_refused(evaluate(G["CAPTAIN_MIND"], dict(base, capability="captain_mind.status",
                                        requester={"systemId": "MIND", "identityKey": key("MIND", "current")}), S),
                               "CANDIDATE_NOT_ADMITTED")),
        ("spoofed product identity", "edgegate SPOOFED_IDENTITY",
         lambda: _gate_refused(evaluate(G["MIND"], dict(base, requester={"systemId": "CAPTAIN_MIND", "identityKey": "x"}), S),
                               "SPOOFED_IDENTITY")),
        ("replayed request", "edgegate ReplayGuard",
         lambda: (lambda rg: (evaluate(G["MIND"], base, S, replay=rg),
                              _gate_refused(evaluate(G["MIND"], base, S, replay=rg), "REPLAY_OR_MISSING_NONCE"))[1])(ReplayGuard())),
        ("downgrade / future version", "edgegate VERSION_INCOMPATIBLE",
         lambda: _gate_refused(evaluate(G["MIND"], dict(base, apiVersion="1.9.0"), S), "VERSION_INCOMPATIBLE")),
        ("unauthorized cross-system write", "edgegate WRITE_REQUIRES_FOUNDER_DECISION",
         lambda: _gate_refused(evaluate(G["MIND"], dict(base, capability="mind.ingest"), S, decisions=state["decisions"]),
                               "WRITE_REQUIRES_FOUNDER_DECISION")),
        ("shared database via a gate", "edgegate SHARED_DATABASE_FORBIDDEN",
         lambda: _gate_refused(evaluate(G["MIND"], dict(base, sharedDatabase=True), S), "SHARED_DATABASE_FORBIDDEN")),
        ("old Founder ruling revived", "guards.ruling_in_force",
         lambda: _refused(lambda: ruling_in_force(state["rulings"] + [{"id": "FR-OLD", "status": "SUPERSEDED"}], "FR-OLD"))),
        ("missing asset presented ready", "guards.readiness_lint",
         lambda: (lambda sy: ("REFUSED", readiness_lint(sy)[0]) if readiness_lint(sy) else ("SURVIVED", "lint silent"))(
             {**S, "LION_BEAT": dict(S["LION_BEAT"], readiness=dict(S["LION_BEAT"]["readiness"], PRODUCT="READY"))})),
    ]
    out = []
    for item, check, fn in attacks:
        outcome, detail = fn()
        out.append({"attack": item, "ownerCheck": check, "outcome": outcome, "detail": detail})
    return out


def degrade(state):
    """§087/§088: disconnect each system in turn; the brief must still answer truthfully and others must not change."""
    out = []
    for sid in state["systems"]:
        w = whatif_disconnect(state, sid)
        sim = copy.deepcopy(state)
        sim["systems"][sid]["candidates"] = []
        for r in sim["truthTable"]:
            if r["system"] == sid:
                r.update(currentCandidate="ARTIFACT_MISSING", commit=None, tree=None)
        b = founder_brief(sim)
        where = next(ln for ln in b["answers"]["WHERE ARE WE?"] if ln["text"].startswith(state["systems"][sid]["name"]))
        ok = w["otherSystemsRecordsUnchanged"] and "no artifact" in where["text"] and len(b["answers"]) == 11
        out.append({"disconnected": sid, "label": "SIMULATION", "briefStillAnswers": len(b["answers"]) == 11,
                    "disconnectedShownAs": where["text"], "othersUnchanged": w["otherSystemsRecordsUnchanged"],
                    "lostContractEdges": len(w["lostContractEdges"]), "outcome": "HELD" if ok else "BROKE"})
    return out


def sovereignty(state):
    """§089/§083: every admitted system must be restorable from its OWN artifact. Evidence: reproductions from bundles."""
    out = []
    carriers = {}
    for sid, s in state["systems"].items():
        for c in s["candidates"]:
            carriers.setdefault(c["artifactSha256"], set()).add(sid)
    for sid, s in state["systems"].items():
        adm = next((c for c in s["candidates"] if c["identityKey"] == s.get("admitted")), None)
        if adm is None:
            if s["candidates"]:
                out.append({"system": sid, "outcome": "NOT_ADMITTED", "reproduced": None, "sharesRecoveryArtifactWith": [],
                            "note": "not admitted (Track-2 lane or not yet admissible)"})
            continue
        resident = adm["repositoryId"] != sid.lower().replace("_", "-")
        shared = sorted(carriers[adm["artifactSha256"]] - {sid}) if resident else []
        out.append({"system": sid, "reproduced": adm["reproduced"], "sharesRecoveryArtifactWith": shared,
                    "outcome": "FINDING" if shared else ("HELD" if adm["reproduced"] == "GREEN" else "NOT_TESTED"),
                    "note": "recovery depends on another system's bundle (incident SOVEREIGNTY_DEPENDENCY)" if shared else ""})
    return out


def run_all(state):
    h, d, s = hostile(state), degrade(state), sovereignty(state)
    covered = {a["attack"].split(" (")[0] for a in h}
    return {"hostile": h, "degrade": d, "sovereignty": s,
            "summary": {"hostileRefused": "%d/%d" % (sum(a["outcome"] == "REFUSED" for a in h), len(h)),
                        "directiveHostileItemsCovered": "%d/%d" % (len(set(HOSTILE_ITEMS) & covered), len(HOSTILE_ITEMS)),
                        "degradeHeld": "%d/%d" % (sum(x["outcome"] == "HELD" for x in d), len(d)),
                        "sovereignty": {x["system"]: x["outcome"] for x in s}}}

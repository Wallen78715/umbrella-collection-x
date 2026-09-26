"""THE CUSTOMS BORDER — one report per system, composed only from parts that already exist and are tested:

    identity -> claimed capabilities -> observed behaviour -> discrepancies -> safe export surface -> recommendation

Claims come from the Founder directive, the system's own passport or self-report, and Track-2 reports, each labelled
with its source. Observations come only from Track-1 machine evidence (intake, battery reproduction, passport probe).
The recommendation is mechanical; it is advice to the Founder, never an admission decision by itself.
"""
from collections import Counter

from .census import admissible, ANCHORED, BATTERY_ACCEPTED

RECOMMENDATIONS = ("ADMITTED_CONTRACT_ONLY", "HOLD_PENDING_CHECKSUM", "HOLD_PASSPORT_FAILED", "HOLD_AWAITING_PASSPORT_PROBE",
                   "HOLD_BATTERY_NOT_GREEN", "HOLD_AWAITING_BATTERY", "HOLD_REPRODUCED_AT_OTHER_COMMIT", "TRACK2_LANE",
                   "AWAITING_ARTIFACT")


def _claims(state, sid, s):
    out = [{"claim": s["role"], "source": "Founder directive " + s["roleSource"], "state": "FOUNDER_STATED"}]
    if s.get("machineIdentity"):          # any system whose own passport describes it (today: MIND)
        out.append({"claim": s["machineIdentity"], "source": "%s passport identity" % sid, "state": "SELF_REPORTED"})
    for c in state["capabilities"]:
        if c["owner"] == sid and c["state"] == "ARTIFACT_MISSING":
            out.append({"claim": c["description"], "source": c["evidence"][0] if c["evidence"] else "unknown",
                        "state": "STATED_NOT_OBSERVED"})
    if s.get("reportedByTrack2"):
        m = (s["reportedByTrack2"].get("maturity") or {})
        out.append({"claim": "maturity %s" % m.get("value"), "source": "Track-2 registry (%s)" % m.get("class"),
                    "state": "REPORTED"})
    return out


def report(state, sid):
    s = state["systems"][sid]
    g = state["gates"][sid]
    cands = s["candidates"]
    newest = next((c for c in cands if c["label"] == "current"), None)
    adm = next((c for c in cands if c["identityKey"] == s.get("admitted")), None)
    caps = Counter(c["state"] for c in state["capabilities"] if c["owner"] == sid)
    observed = [{"candidate": c["candidateId"], "identity": c["identityState"], "checksum": c["hashAnchor"],
                 "battery": "%s (%s tests)" % (c["reproduced"], c["testsRan"]) if c.get("testsRan") else c["reproduced"],
                 "passport": "%s at %s, %s laws held" % (c["lastProbe"]["state"], c["lastProbe"]["at"],
                                                         "%d/%d" % (sum((c["lastProbe"]["laws"] or {}).values()),
                                                                    len(c["lastProbe"]["laws"] or {})))
                 if c.get("lastProbe") else "NOT_PROBED"} for c in cands]
    disc = [{"incident": i["id"], "key": i["key"], "summary": i["summary"], "answeredBy": i.get("answeredBy")}
            for i in state["incidents"] if sid in i["systems"] and i["kind"] not in ("DUPLICATE_UPLOAD",)]
    cp = (state.get("capabilityProbes") or {}).get(sid)
    if cp:
        refusals, lims = cp.get("refusals") or {}, cp.get("limitations") or {}
        observed.append({"candidate": cp.get("candidateId"), "capabilityProbe": "%s %s at %s; refusals held: %d/%d%s" % (
            cp["state"], cp.get("exercised"), cp["at"], sum(bool(v) for v in refusals.values()), len(refusals),
            "; declared limitations observed: %d/%d" % (sum(bool(v) for v in lims.values()), len(lims)) if lims else "")})
        disc += [{"incident": "capability-probe", "key": "CAPABILITY_DISCREPANCY:%s" % sid, "summary": d, "answeredBy": None}
                 for d in cp.get("discrepancies", [])]
    if not cands:
        rec, why = "AWAITING_ARTIFACT", "no artifact supplied; the gate exports nothing"
    elif not s.get("empireParticipant", True):
        rec, why = "TRACK2_LANE", "Track-2 line (FR-T1-013): verified as a package, adopted only through convergence"
    elif adm:
        rec = "ADMITTED_CONTRACT_ONLY"
        battery = ("battery proven through its PORTABLE VERIFICATION CARRIER against frozen-product-equivalent bytes (FR-T1-039; "
                   "the portable tooling exists at the carrier commit, not at the frozen commit)"
                   if adm["reproduced"] == "PORTABLE_VERIFICATION_CARRIER" else "battery green")
        why = "admitted candidate %s is checksum-anchored, %s and passport VERIFIED; exports by contract only" % (adm["candidateId"], battery)
        if newest and newest is not adm and not admissible(newest):
            why += "; newer %s held (%s)" % (newest["candidateId"], newest["hashAnchor"])
    else:
        c = newest or cands[0]
        if c["hashAnchor"] not in ANCHORED:                    # census's list: one source of truth for anchoring
            rec, why = (("HOLD_PENDING_CHECKSUM", "a raw repository carried as files has no hash of its own; its carrier "
                         "archive is verified by its own recorded hash, which does not authenticate the repository "
                         "unless the Founder rules so (FR-T1-038 covers bundles)")
                        if c["hashAnchor"] == "CARRIER_HASH_VERIFIED" else
                        ("HOLD_PENDING_CHECKSUM", "no checksum anchors the bytes"))
        elif c["reproduced"] == "REPRODUCED_AT_OTHER_COMMIT":
            rec, why = ("HOLD_REPRODUCED_AT_OTHER_COMMIT", "its own verification ran (see the reproduction record) but at another "
                        "commit, a declared route; a run elsewhere never counts for this candidate (H23) without a Founder ruling")
        elif c["reproduced"] == "NOT_RUN":
            rec, why = "HOLD_AWAITING_BATTERY", "own battery not yet reproduced by Track 1"      # not run is not failed
        elif c["reproduced"] not in BATTERY_ACCEPTED:
            rec, why = "HOLD_BATTERY_NOT_GREEN", "own battery reproduced and not green (%s)" % c["reproduced"]
        else:
            rec, why = (("HOLD_PASSPORT_FAILED", "passport probe ran and was not VERIFIED: %s"
                         % ("laws not held %s" % sorted(k for k, v in (c["lastProbe"].get("laws") or {}).items() if not v)
                            if any(not v for v in (c["lastProbe"].get("laws") or {}).values())
                            else c["lastProbe"].get("state"))) if c.get("lastProbe")
                        else ("HOLD_AWAITING_PASSPORT_PROBE", "no passport probe has run yet"))   # missing is not failed
    return {"system": sid, "name": s["name"], "identity": {"newest": newest["candidateId"] if newest else None,
                                                          "admitted": s.get("admittedCandidate"),
                                                          "pendingSuccessor": s.get("pendingSuccessor")},
            "claimed": _claims(state, sid, s), "observed": observed, "capabilityStates": dict(sorted(caps.items())),
            "discrepancies": disc, "exportSurface": {"status": g["status"], "exported": sorted(g["exported"]),
                                                     "passport": g.get("passport")},
            "recommendation": rec, "why": why, "nature": "ADVICE to the Founder, not an admission decision"}


def all_reports(state):
    return {sid: report(state, sid) for sid in state["systems"]}

"""SEAM GUARDS for the hostile programme (§086) that are not Edge-Gate requests.

    accept_evidence   evidence is accepted only from a present producer, within the producer's ceiling AND its
                      declared scope (WHITEBOXX evidence can never be widened beyond what it covered)
    ruling_in_force   an old or unknown Founder ruling cannot be revived
    readiness_lint    a system without an artifact can never be shown as ready on any dimension
"""
from .truth import originate, TruthViolation


def accept_evidence(claim, systems):
    p = claim.get("producer")
    sysrec = systems.get(p)
    if sysrec is None or not sysrec.get("candidates"):
        raise TruthViolation("PRODUCER_ARTIFACT_MISSING: %s cannot originate evidence in this Empire" % p)
    if not sysrec.get("admitted"):
        # a candidate is not trust: passport before trust (FR-T1-017); hardening H20, exposed by the first
        # registered-but-unadmitted systems (Lion Beat C18, WHITEBOXX pre-external-01)
        raise TruthViolation("PRODUCER_NOT_ADMITTED: %s has a candidate but is not admitted" % p)
    originate(p, claim.get("state"))
    covered, asserted = set(claim.get("coveredScope") or []), set(claim.get("assertedScope") or [])
    if not asserted or not asserted <= covered:
        raise TruthViolation("SCOPE_WIDENED: asserts %s but covered only %s" % (sorted(asserted - covered), sorted(covered)))
    if not claim.get("provenance"):
        raise TruthViolation("NO_PROVENANCE")
    return {"accepted": True, "producer": p, "state": claim["state"], "scope": sorted(asserted)}


def ruling_in_force(rulings, ruling_id):
    r = next((x for x in rulings if x["id"] == ruling_id), None)
    if r is None:
        raise TruthViolation("UNKNOWN_RULING: %s is not in the register" % ruling_id)
    if r.get("status") != "CURRENT":
        raise TruthViolation("RULING_NOT_IN_FORCE: %s is %s" % (ruling_id, r.get("status")))
    return r


def readiness_lint(systems):
    problems = []
    for sid, s in systems.items():
        for d, v in s["readiness"].items():
            if ((v in ("READY", "INDEPENDENTLY_REVIEWED") and not s.get("admitted")) or        # H21: needs admission
                    (v == "BUILDER_TESTED" and not s["candidates"])):                      # a reproduced battery is a fact
                problems.append("%s shows %s=%s without an artifact" % (sid, d, v))
    return problems

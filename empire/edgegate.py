"""EDGE GATES (§022, §023, §056, §057, §058).

Every system gets exactly one gate. A gate is a contract, evaluated before any transport exists:

    ACCEPT_BY_CONTRACT  the request is allowed by the contract (it is still NOT delivered unless the gate is CONNECTED)
    REFUSE              with every reason that applied (reasons are stable codes; tests and mutants key on them)

Accepting by contract is not delivery (CONNECTED != AUTHORIZED, and AUTHORIZED != delivered). Missing systems get a
gate that exports nothing, so every request to them is refused truthfully rather than faked.
"""
import re

from .truth import rank

VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
CHILD = "CHILD_DATA"
# H5: the only data classes a request may declare -- the privacy classes the gates themselves declare. An unknown or
# misspelled class is REFUSED, never read as "no such data" ("CHILD-DATA" once slipped past the child-data rule).
DATA_CLASSES = ("CHILD_DATA", "CONVERSATION", "FOUNDER_PRIVATE", "PROJECT_CONTENT", "SECURITY_EVIDENCE")


def compatible(caller, platform):
    """MIND's own published policy (passport.compatibility): MAJOR must match; caller MINOR <= platform MINOR;
    PATCH ignored; missing or malformed fails closed."""
    a, b = VERSION.match(caller or ""), VERSION.match(platform or "")
    if not a or not b:
        return False
    return a.group(1) == b.group(1) and int(a.group(2)) <= int(b.group(2))


def build_gate(system, capabilities):
    # The gate speaks for the ADMITTED candidate only (checksum-anchored, battery green, passport VERIFIED).
    cur = next((c for c in system["candidates"] if c["identityKey"] == system.get("admitted")), None)
    # LAW FR-T1-017, passport before trust: nothing is exported until the admitted candidate passed a passport probe
    passport_ok = bool(cur) and (cur.get("lastProbe") or {}).get("state") == "VERIFIED"
    exported = {c["capabilityId"]: {"kind": "WRITE" if c.get("writes") else "READ", "state": c["state"],
                                    "truthState": c["truthState"], "ceiling": c["authorityCeiling"]}
                for c in capabilities if c["owner"] == system["systemId"] and c["state"] in ("IMPLEMENTED", "VERIFIED")
                and c.get("surface", True) and passport_ok}
    api = None
    if system["systemId"] == "MIND":
        api = "1.4.0"
    return {
        "systemId": system["systemId"],
        "identity": {k: cur[k] for k in ("identityKey", "candidateId", "commit", "tree")} if cur else None,
        "notAdmitted": [c["identityKey"] for c in system["candidates"] if c["identityKey"] != system.get("admitted")],
        "pendingSuccessor": system.get("pendingSuccessor"),
        "exported": exported,
        "schemaVersions": {"platformApi": api, "policy": "MAJOR match, caller MINOR <= platform MINOR, fail closed"}
                          if api else {},
        "truthCeiling": "MODEL_OUTPUT" if system["systemId"] in ("MIND", "CAPTAIN_MIND") else
                        ("VERIFIED_EVIDENCE" if system["systemId"] == "WHITEBOXX" else "OBSERVED"),
        "authorityCeiling": system.get("authorityCeiling", "OWN_STATE_ONLY"),
        "privacy": {"class": system["privacyClass"], "acceptsChildData": system["privacyClass"] == CHILD,
                    "minimumContext": True},
        "provenanceRequired": True,
        "connectionState": system["connectionState"],
        "connection": system.get("connection"),
        "degraded": "UNAVAILABLE is reported as UNAVAILABLE; nothing is served from cache as if current",
        "disconnect": "the product stays independently valid from its own bundle; Empire records only lose freshness",
        "passport": "VERIFIED_AT_PROBE %s" % cur["lastProbe"]["at"] if passport_ok else "NO_VERIFIED_PASSPORT_PROBE",
        "status": "CONTRACT_ONLY" if exported else ("AWAITING_PASSPORT_PROBE" if cur and not passport_ok else
                                                    "NOT_ADMITTED" if system["candidates"] else
                                                    "EXPORTS_NOTHING (artifact missing)"),
    }


class ReplayGuard:
    def __init__(self):
        self.seen = set()

    def check(self, nonce):
        if not nonce or nonce in self.seen:
            return False
        self.seen.add(nonce)
        return True


def evaluate(gate, request, registry, decisions=None, replay=None, grants=None):
    """Evaluate one request against one gate. Returns {'verdict', 'reasons', 'deliverable'}."""
    decisions, grants = decisions or {}, grants or {}
    reasons = []
    req = request.get("requester") or {}
    rid = req.get("systemId")
    known = registry.get(rid)
    if rid == "FOUNDER":
        pass
    elif not known:
        reasons.append("UNKNOWN_REQUESTER")
    elif not known.get("empireParticipant", True):
        reasons.append("NOT_AN_EMPIRE_PARTICIPANT")
    else:
        cands = {c["identityKey"]: c for c in known["candidates"]}
        key = req.get("identityKey")
        if not known["candidates"]:
            reasons.append("REQUESTER_ARTIFACT_MISSING")
        elif known.get("admitted") is None:
            reasons.append("REQUESTER_NOT_ADMITTED")
        elif key != known["admitted"]:
            reasons.append("CANDIDATE_NOT_ADMITTED" if key in cands else "SPOOFED_IDENTITY")
    if replay is not None and not replay.check(request.get("nonce")):
        reasons.append("REPLAY_OR_MISSING_NONCE")
    cap = gate["exported"].get(request.get("capability"))
    if gate["identity"] is None:
        reasons.append("TARGET_ARTIFACT_MISSING")
    if cap is None:
        reasons.append("CAPABILITY_NOT_EXPORTED")
    else:
        if cap["kind"] == "WRITE" and rid != gate["systemId"]:
            d = decisions.get(request.get("founderDecisionId") or "")
            if not (d and d.get("status") == "CURRENT" and gate["systemId"] in d.get("systems", [])
                    and request.get("capability") in d.get("capabilities", [])):
                reasons.append("WRITE_REQUIRES_FOUNDER_DECISION")
    api = gate["schemaVersions"].get("platformApi")
    if api and not compatible(request.get("apiVersion"), api):
        reasons.append("VERSION_INCOMPATIBLE")
    wanted = request.get("wantsTruthState", gate["truthCeiling"])
    try:
        if rank(wanted) > rank(gate["truthCeiling"]):
            reasons.append("ABOVE_TRUTH_CEILING")
    except Exception:
        reasons.append("UNKNOWN_TRUTH_STATE")
    classes = set(request.get("dataClasses") or [])
    unknown = sorted(str(c) for c in classes if c not in DATA_CLASSES)
    if unknown:
        reasons.append("UNKNOWN_DATA_CLASS: %s" % ", ".join(unknown))
    if CHILD in classes:
        grant = grants.get((rid, gate["systemId"], CHILD))
        if not gate["privacy"]["acceptsChildData"] or not (known and known.get("childFacing")) or not grant:
            reasons.append("CHILD_DATA_NOT_PERMITTED")
    if request.get("sharedDatabase"):
        reasons.append("SHARED_DATABASE_FORBIDDEN")
    verdict = "REFUSE" if reasons else "ACCEPT_BY_CONTRACT"
    return {"verdict": verdict, "reasons": reasons,
            "deliverable": verdict == "ACCEPT_BY_CONTRACT" and gate["connectionState"] == "CONNECTED"}

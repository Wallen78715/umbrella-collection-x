"""THE TRANSPORT UNDER THE EDGE GATES (FINAL MASSIVE INTEGRATION §005, §010): the vendored Track-2 kernel carries
requests, the Edge Gates decide them. There is ONE source of permission -- the gates.

deliver(): the gate evaluates first; a REFUSE never reaches the kernel. ACCEPT_BY_CONTRACT on a gate that is not
CONNECTED is UNAVAILABLE (NOT_CONNECTED) -- a contract is never reported as a delivery. Only an accepted request to a
connected gate is routed, through a kernel whose grants were COMPILED FROM the gates: the kernel holds no permission a
gate would refuse, and the gate's child-data rule becomes the kernel's sensitivity ceiling.
"""
import os
import sys
import time

_V = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor", "umbrella_track2")
if _V not in sys.path:
    sys.path.insert(0, _V)
from umbrella.core import authority as KA, kernel as KK  # noqa: E402

from . import edgegate  # noqa: E402

PURPOSE = "EDGE_GATE_CONTRACT"
ROUTER = "EMPIRE_TRANSPORT"


def compile_grants(gates):
    """Exactly the READ capabilities the gates export, for the transport's own identity -- nothing else."""
    out = []
    for g in gates:
        if g.get("identity") is None:
            continue
        for cap, spec in sorted(g["exported"].items()):
            if spec["kind"] == "READ":
                out.append({"principal": ROUTER, "action": "ask", "target": g["systemId"], "capability": cap, "purpose": PURPOSE})
    return out


def ceiling(gate):
    return "SENSITIVE" if gate["privacy"]["acceptsChildData"] else "INTERNAL"


def build_kernel(gates):
    return KK.Kernel(KA.Authority(compile_grants(gates)))


MAX_WINDOW = 300.0            # a signed request lives at most five minutes (H2)
SKEW = 30.0                   # tolerated clock difference for issuedAt (H2)
MAX_CONNECTION_AGE = 24 * 3600.0   # a recorded connection older than this must be re-verified before use (H3)
MAX_REQUEST_BYTES = 64 * 1024      # a signed request is refused above this size, before any signature work (H6)
COMPACT_AT = 256 * 1024            # a replay log larger than this is compacted, live keys kept (H7)
_NONCE_OK = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._:-")


def shape(request):
    """H4: a malformed request is REFUSED with the field named -- never a crash deeper in the path."""
    if not isinstance(request, dict):
        return ["MALFORMED_REQUEST: the request is not an object"]
    why = []
    rq = request.get("requester")
    if not isinstance(rq, dict) or not isinstance(rq.get("systemId"), str) or not 0 < len(rq["systemId"]) <= 64:
        why.append("MALFORMED_REQUEST: requester.systemId")
    cap = request.get("capability")
    if not isinstance(cap, str) or not 0 < len(cap) <= 128:
        why.append("MALFORMED_REQUEST: capability")
    n = request.get("nonce")
    if not isinstance(n, str) or not 0 < len(n) <= 128 or not set(n) <= _NONCE_OK:
        why.append("MALFORMED_REQUEST: nonce")
    if not isinstance(request.get("apiVersion", ""), str):
        why.append("MALFORMED_REQUEST: apiVersion")
    if "payload" in request and not isinstance(request["payload"], dict):
        why.append("MALFORMED_REQUEST: payload")
    if "founderDecisionId" in request and not isinstance(request["founderDecisionId"], str):
        why.append("MALFORMED_REQUEST: founderDecisionId")
    return why


def _envelope(request, gate):
    now = time.time()
    return {"requestId": "EMP-%s" % request["nonce"], "traceId": request.get("traceId", "empire"), "correlationId": request["nonce"],
            "parentRequest": None, "sourceSystem": ROUTER, "targetSystem": gate["systemId"], "sourceInstance": "empire-transport",
            "targetCapability": request["capability"], "principal": (request.get("requester") or {}).get("systemId", "UNKNOWN"),
            "purpose": PURPOSE, "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1.0", "createdAt": request.get("issuedAt", now),
            "expiresAt": request.get("expiresAt", now + 60), "freshnessCeiling": MAX_WINDOW, "nonce": request["nonce"], "replayToken": request["nonce"],
            "authorityCeiling": "ADVISORY", "truthSemantics": "PRESERVE", "provenance": ["edge-gate %s" % gate["systemId"]],
            "sensitivity": "SENSITIVE" if "CHILD_DATA" in (request.get("dataClasses") or []) else "INTERNAL",
            "expectedResponse": "answer", "timeoutMs": int(request.get("timeoutMs", 5000)), "cancellation": "NOT_CANCELLABLE",
            "idempotencyKey": None, "payload": dict(request.get("payload") or {})}


_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def trust_registry(root=None):
    """Requester keys the transport accepts: data/keys/<SYSTEM>.json records {systemId, publicKey, state ACTIVE, source}.
    FOUNDER is trusted only through the PRODUCTION key slot (a DEV_INTEGRATION key never speaks for the Founder)."""
    import json
    root, trust = root or _ROOT, {}
    d = os.path.join(root, "data", "keys")
    for n in (sorted(os.listdir(d)) if os.path.isdir(d) else []):
        if n.endswith(".json"):
            with open(os.path.join(d, n)) as f:
                k = json.load(f)
            if k.get("state") == "ACTIVE" and k.get("source") and k.get("systemId") == n[:-5] and k["systemId"] != "FOUNDER":
                trust[k["systemId"]] = k["publicKey"]
    from umbrella import founder_keys as FK
    try:
        reg = FK.load(os.path.join(root, "data", "founder", "production-key.json"), mode="production")
        act = [k for k in reg["keys"] if k["state"] == "ACTIVE"]
        if reg["status"] == "CONFIGURED" and act:
            trust["FOUNDER"] = act[-1]["publicKey"]
    except Exception:                                                      # a malformed registry trusts nobody
        pass
    return trust


def _register_decisions(root=None):
    """Founder decisions come from the committed register ONLY -- never from the caller or the request (§011, §018)."""
    import json
    p = os.path.join(root or _ROOT, "data", "founder", "decisions.json")
    if not os.path.isfile(p):
        return {}
    with open(p) as f:
        return json.load(f).get("decisions") or {}


def sign_request(request, signer, private_key):
    from umbrella.canonical import canonical
    return {"request": request, "signer": signer, "signature": private_key.sign(canonical(request)).hex()}


def authenticate(wrapper, trust):
    """Every reason this signed request must be refused; [] means its sender is who it says it is."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from umbrella.canonical import canonical
    if not isinstance(wrapper, dict) or set(wrapper) != {"request", "signer", "signature"} or not isinstance(wrapper["request"], dict):
        return ["UNSIGNED_OR_MALFORMED_REQUEST"]
    signer = wrapper["signer"]
    if signer not in trust:
        return ["UNKNOWN_SIGNER: %s holds no registered key" % signer]
    why = []
    if (wrapper["request"].get("requester") or {}).get("systemId") != signer:
        why.append("SIGNER_IS_NOT_THE_REQUESTER: %s signed a request claiming to come from %s"
                   % (signer, (wrapper["request"].get("requester") or {}).get("systemId")))
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(trust[signer])).verify(bytes.fromhex(wrapper["signature"]), canonical(wrapper["request"]))
    except (InvalidSignature, ValueError, TypeError):
        why.append("BAD_SIGNATURE")
    return why


def deliver(gate, request, registry, kernel, replay=None, grants=None):
    """An UNSIGNED request is only a claim about its sender (§018): it is refused before the gate is even asked."""
    return {"state": "REFUSED", "by": "TRANSPORT", "delivered": False,
            "reasons": ["REQUESTER_UNAUTHENTICATED: an unsigned request is only a claim about its sender; sign it with a registered key"]}


def freshness(request, now):
    """H2: a signed request carries its OWN signed issuedAt and expiresAt -- missing, future, expired or over-long is refused."""
    ia, ea = request.get("issuedAt"), request.get("expiresAt")
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in (ia, ea)):
        return ["UNSIGNED_FRESHNESS: a signed request must carry numeric issuedAt and expiresAt"]
    why = []
    if ia > now + SKEW:
        why.append("FUTURE_REQUEST: issued %.0f s ahead of this clock" % (ia - now))
    if ea <= now:
        why.append("EXPIRED_REQUEST")
    if ea - ia > MAX_WINDOW or ea <= ia:
        why.append("BAD_WINDOW: a request lives between 0 and %.0f s" % MAX_WINDOW)
    return why


def declared_classes(request):
    """H1: absence is not a declaration -- every request states its data classes; an empty list is a statement, a missing
    field is not (a signer who lies is now accountable for a signed false statement)."""
    dc = request.get("dataClasses")
    if not isinstance(dc, list) or not all(isinstance(x, str) for x in dc):
        return ["DATA_CLASSES_UNDECLARED: every request declares its data classes explicitly (an empty list is a declaration)"]
    return []


def deliver_signed(gate, wrapper, registry, kernel, trust, replay_log=None, replay=None, grants=None, now=None):
    """Every attempt -- delivered, refused or unavailable -- leaves one record in the black box that lives beside the
    replay log (COLLECTION-X §009): wherever there is replay memory there is a black box."""
    now = time.time() if now is None else now
    if replay_log is not None:                                          # COLLECTION-X §014: SAFE MODE comes first
        from . import blackbox, safemode
        base = replay_log.path if hasattr(replay_log, "path") else replay_log
        if not blackbox.tail_ok(base + ".blackbox"):                    # what cannot be recorded is not delivered
            safemode.enter(base, "BLACK_BOX_UNREADABLE: the forensic record cannot be extended", "TRANSPORT", now)
        sm = safemode.state(base)
        from . import immune
        held = immune.quarantined(base)                                 # §013: a contained sender is held; everyone else is not
        who = wrapper.get("signer") if isinstance(wrapper, dict) else None
        if not sm and (who in held or "*" in held):
            sm = {"reason": "SENDER_QUARANTINED: %s -- %s" % (who, held.get(who) or held.get("*"))}
        if sm:
            result = {"state": "REFUSED", "by": "TRANSPORT", "delivered": False, "reasons": ["SAFE_MODE: %s" % sm.get("reason")]}
            try:
                blackbox.record_delivery(base + ".blackbox", wrapper, result, now)
            except Exception:                                           # noqa: BLE001
                pass
            return result
    result = _decide(gate, wrapper, registry, kernel, trust, replay_log, replay, grants, now)
    if replay_log is not None:
        from . import blackbox
        base = replay_log.path if hasattr(replay_log, "path") else replay_log
        blackbox.record_delivery(base + ".blackbox", wrapper, result, now)
    return result


def _decide(gate, wrapper, registry, kernel, trust, replay_log, replay, grants, now):
    try:                                                     # H6: size first -- no signature work for an oversized request
        from umbrella.canonical import canonical as _c
        if len(_c(wrapper.get("request"))) > MAX_REQUEST_BYTES:
            return {"state": "REFUSED", "by": "TRANSPORT", "delivered": False,
                    "reasons": ["REQUEST_TOO_LARGE: a signed request is at most %d bytes" % MAX_REQUEST_BYTES]}
    except (AttributeError, TypeError, ValueError):
        pass                                                 # not canonicalizable: authenticate() refuses it below
    if isinstance(wrapper, dict) and isinstance(wrapper.get("request"), dict):
        why = shape(wrapper["request"])                      # H4: before anything reads the fields
        if why:
            return {"state": "REFUSED", "by": "TRANSPORT", "reasons": why, "delivered": False}
    why = authenticate(wrapper, trust)
    if why:
        return {"state": "REFUSED", "by": "TRANSPORT", "reasons": why, "delivered": False}
    req = wrapper["request"]
    why = freshness(req, now) + declared_classes(req)
    if why:
        return {"state": "REFUSED", "by": "TRANSPORT", "reasons": why, "delivered": False}
    if replay_log is None:                                   # H2: no durable memory, no delivery (fail closed)
        return {"state": "REFUSED", "by": "TRANSPORT", "delivered": False,
                "reasons": ["NO_DURABLE_REPLAY_LOG: signed requests are only accepted with a replay log that survives restarts"]}
    from umbrella.core import envelope as KE
    key = {"sourceSystem": wrapper["signer"], "nonce": req.get("nonce"), "expiresAt": req["expiresAt"],
           "requestId": "SIGNED:%s:%s" % (wrapper["signer"], req.get("nonce"))}
    if isinstance(replay_log, KE.DurableReplayGuard):
        code = replay_log.check_and_record(key, now)
    else:                                                    # a PATH: load, check and record under one exclusive file lock,
        import fcntl                                         # so two threads or processes can never both pass (H2)
        with open(replay_log + ".lock", "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            g = KE.DurableReplayGuard(replay_log)
            code = g.check_and_record(key, now)
            if os.path.getsize(replay_log) > COMPACT_AT:     # H7: bounded -- expired keys go, live keys always stay
                KE.compact(g, now)
    if code:
        return {"state": "REFUSED", "by": "TRANSPORT", "delivered": False, "reasons": ["REPLAY_ACROSS_RESTARTS: %s" % code]}
    return _deliver(gate, req, registry, kernel, replay, grants, now)


def _parse_at(text):
    import calendar
    try:
        return float(calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ")))
    except (TypeError, ValueError):
        return None


def _deliver(gate, request, registry, kernel, replay=None, grants=None, now=None):
    now = time.time() if now is None else now
    verdict = edgegate.evaluate(gate, request, registry, _register_decisions(), replay, grants)
    if verdict["verdict"] != "ACCEPT_BY_CONTRACT":
        return {"state": "REFUSED", "by": "EDGE_GATE", "reasons": verdict["reasons"], "delivered": False}
    if gate.get("connectionState") == "SHADOW":                 # §017: observed, never delivered -- the kernel is never called
        return {"state": "SHADOWED", "by": "TRANSPORT", "delivered": False, "wouldBe": verdict["verdict"],
                "reasons": ["SHADOW_MODE: accepted by contract and observed; a shadow gate never delivers"]}
    if not verdict["deliverable"]:
        return {"state": "UNAVAILABLE", "by": "EDGE_GATE", "reasons": ["NOT_CONNECTED: accepted by contract, but %s is %s"
                                                                          % (gate["systemId"], gate["connectionState"])], "delivered": False}
    at = _parse_at((gate.get("connection") or {}).get("at"))
    if at is None:                                           # H3: CONNECTED without its evidence is not a connection
        return {"state": "UNAVAILABLE", "by": "TRANSPORT", "delivered": False,
                "reasons": ["CONNECTION_UNEVIDENCED: %s says CONNECTED but carries no verified connection time" % gate["systemId"]]}
    if now - at > MAX_CONNECTION_AGE:                        # H3: a historical connection is re-verified before use
        return {"state": "UNAVAILABLE", "by": "TRANSPORT", "delivered": False,
                "reasons": ["CONNECTION_STALE: %s was verified at %s; re-verify with scripts/connect_live.py" % (gate["systemId"], gate["connection"]["at"])]}
    out = kernel.route(_envelope(request, gate), now=now)          # ONE clock for the whole delivery
    return {"state": out["state"], "by": out["responder"], "reasons": [out["refusalReason"]] if out.get("refusalReason") else [],
            "result": out.get("result"), "truthState": out.get("truthState"), "delivered": out["state"] == "RESULT", "response": out}


def enter_safe_mode(replay_log, reason, by):
    from . import safemode
    return safemode.enter(replay_log, reason, by)


def leave_safe_mode(replay_log, decision_id):
    """Only a CURRENT Founder decision from the COMMITTED register (action EXIT_SAFE_MODE) ends safe mode."""
    from . import safemode
    return safemode.leave(replay_log, decision_id, _register_decisions())


def lift_quarantine(replay_log, sender, decision_id):
    """Only a CURRENT Founder decision from the COMMITTED register (action LIFT_QUARANTINE, naming the sender) lifts it."""
    from . import immune
    return immune.lift(replay_log, sender, decision_id, _register_decisions())


def verify_connection(gate, peer, capability, nonce):
    """The ONE request allowed to travel before a connection exists (§006): a Founder-initiated CONNECTION CHECK whose
    only output is evidence. The gate must accept it by contract; the kernel must route it to the real adapter."""
    from . import edgegate as _g
    req = {"requester": {"systemId": "FOUNDER"}, "capability": capability, "nonce": nonce, "apiVersion": "1.0.0", "timeoutMs": 600000}
    verdict = _g.evaluate(gate, req, {})
    k = build_kernel([gate])
    k.register(peer)
    out = k.route(_envelope(req, gate)) if verdict["verdict"] == "ACCEPT_BY_CONTRACT" else None
    return {"system": gate["systemId"], "capability": capability, "gateVerdict": verdict["verdict"], "gateReasons": verdict["reasons"],
            "kernelState": out["state"] if out else "NOT_ROUTED", "servedBy": k.trace[-1].get("servedBy") if k.trace else None,
            "kernelReason": out.get("refusalReason") if out else None}

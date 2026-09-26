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


def _envelope(request, gate):
    now = time.time()
    return {"requestId": "EMP-%s" % request["nonce"], "traceId": request.get("traceId", "empire"), "correlationId": request["nonce"],
            "parentRequest": None, "sourceSystem": ROUTER, "targetSystem": gate["systemId"], "sourceInstance": "empire-transport",
            "targetCapability": request["capability"], "principal": (request.get("requester") or {}).get("systemId", "UNKNOWN"),
            "purpose": PURPOSE, "protocolVersion": "2.0", "schemaVersion": "2.0", "capabilityVersion": "1.0", "createdAt": now,
            "expiresAt": now + 60, "freshnessCeiling": 30.0, "nonce": request["nonce"], "replayToken": request["nonce"],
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


def deliver_signed(gate, wrapper, registry, kernel, trust, replay=None, grants=None):
    why = authenticate(wrapper, trust)
    if why:
        return {"state": "REFUSED", "by": "TRANSPORT", "reasons": why, "delivered": False}
    return _deliver(gate, wrapper["request"], registry, kernel, replay, grants)


def _deliver(gate, request, registry, kernel, replay=None, grants=None):
    verdict = edgegate.evaluate(gate, request, registry, _register_decisions(), replay, grants)
    if verdict["verdict"] != "ACCEPT_BY_CONTRACT":
        return {"state": "REFUSED", "by": "EDGE_GATE", "reasons": verdict["reasons"], "delivered": False}
    if not verdict["deliverable"]:
        return {"state": "UNAVAILABLE", "by": "EDGE_GATE", "reasons": ["NOT_CONNECTED: accepted by contract, but %s is %s"
                                                                          % (gate["systemId"], gate["connectionState"])], "delivered": False}
    out = kernel.route(_envelope(request, gate))
    return {"state": out["state"], "by": out["responder"], "reasons": [out["refusalReason"]] if out.get("refusalReason") else [],
            "result": out.get("result"), "truthState": out.get("truthState"), "delivered": out["state"] == "RESULT", "response": out}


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

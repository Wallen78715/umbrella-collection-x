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


def deliver(gate, request, registry, kernel, decisions=None, replay=None, grants=None):
    verdict = edgegate.evaluate(gate, request, registry, decisions, replay, grants)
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

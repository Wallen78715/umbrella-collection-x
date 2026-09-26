"""COLLECTION BLACK BOX (COLLECTION-X §009): an append-only, hash-chained record of every delivery attempt through the
transport -- who signed, who it claimed to be, what was asked of whom, which data classes were declared, the decision
and why. The payload is NEVER stored, only its sha256: reconstruction and accountability, not surveillance.

Each record carries the previous record's hash, so an edited, deleted or reordered record breaks the chain. Cutting
records off the END leaves a valid shorter chain: that is caught only against an anchor (a count and head hash kept
elsewhere) -- verify() takes one."""
import fcntl
import hashlib
import json
import os

GENESIS = "0" * 64


def _h(rec):
    body = {k: v for k, v in rec.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _tail(path):
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return 0, GENESIS
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        pos, buf = f.tell(), b""
        while pos > 0 and buf.count(b"\n") < 2:
            step = min(4096, pos)
            pos -= step
            f.seek(pos)
            buf = f.read(step) + buf
    last = json.loads(buf.strip().split(b"\n")[-1])
    return last["seq"], last["hash"]


def tail_ok(path):
    """Can the chain be extended? An unreadable last record means the forensic record is broken."""
    try:
        _tail(path)
        return True
    except (ValueError, KeyError, IndexError):
        return False


def append(path, event):
    with open(path + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)                     # one writer at a time, across threads and processes
        seq, prev = _tail(path)
        rec = dict(event, seq=seq + 1, prev=prev)
        rec["hash"] = _h(rec)
        with open(path, "a") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")
            f.flush()
            os.fsync(f.fileno())
    return rec


def record_delivery(path, wrapper, result, at):
    req = wrapper.get("request") if isinstance(wrapper, dict) else None
    req = req if isinstance(req, dict) else {}
    payload = req.get("payload")
    try:
        psha = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest() if payload is not None else None
    except (TypeError, ValueError):
        psha = "UNHASHABLE"
    rq = req.get("requester")
    return append(path, {"event": "DELIVERY_ATTEMPT", "at": at,
                         "signer": wrapper.get("signer") if isinstance(wrapper, dict) else None,
                         "claimedRequester": rq.get("systemId") if isinstance(rq, dict) else None,
                         "capability": req.get("capability") if isinstance(req.get("capability"), str) else None,
                         "nonce": req.get("nonce") if isinstance(req.get("nonce"), str) else None,
                         "dataClasses": req.get("dataClasses") if isinstance(req.get("dataClasses"), list) else None,
                         "payloadSha256": psha, "state": result.get("state"), "by": result.get("by"),
                         "reasons": list(result.get("reasons") or []), "delivered": bool(result.get("delivered"))})


def verify(path, anchor=None):
    """Recompute the chain. anchor = {'count': n, 'head': hash} catches records cut off the end."""
    problems, prev, n, head = [], GENESIS, 0, GENESIS
    if os.path.exists(path):
        with open(path) as f:
            for i, line in enumerate(f, 1):
                try:
                    rec = json.loads(line)
                except ValueError:
                    problems.append("UNREADABLE_RECORD at line %d" % i)
                    break
                if rec.get("seq") != i:
                    problems.append("SEQUENCE_BROKEN at line %d" % i)
                if rec.get("prev") != prev:
                    problems.append("CHAIN_BROKEN at line %d" % i)
                if rec.get("hash") != _h(rec):
                    problems.append("RECORD_ALTERED at line %d" % i)
                prev, n, head = rec.get("hash"), i, rec.get("hash")
    if anchor and (n < anchor["count"] or (n == anchor["count"] and head != anchor["head"])):
        problems.append("TRUNCATED_OR_REPLACED: the anchor says %d records ending %s..., found %d" % (anchor["count"], anchor["head"][:12], n))
    return {"ok": not problems, "count": n, "head": head, "problems": problems}

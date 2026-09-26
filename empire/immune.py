"""COLLECTION IMMUNE SYSTEM (COLLECTION-X §013, containment for §008). Reads the black box and reports abnormal
cross-system behaviour -- a replay storm, probing (repeated malformed, unknown-class, unexported or badly signed
requests), a sender asking outside its own bridges. It CONTAINS in the safe direction only: it may quarantine ONE
sender, so a compromised Lion Beat is shut out while everyone else keeps working. It never changes a product, and a
quarantine is lifted only by a CURRENT Founder decision (action LIFT_QUARANTINE, naming the sender) from the register."""
import json
import os
import time
from collections import Counter

from . import blackbox

THRESHOLD = 5
PROBE_CODES = ("MALFORMED_REQUEST", "UNKNOWN_DATA_CLASS", "CAPABILITY_NOT_EXPORTED", "BAD_SIGNATURE", "SIGNER_IS_NOT_THE_REQUESTER",
               "REQUEST_TOO_LARGE", "WRITE_REQUIRES_FOUNDER_DECISION", "CHILD_DATA_NOT_PERMITTED")


def _records(box):
    if not os.path.exists(box):
        return []
    with open(box) as f:
        out = []
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                break
        return out


def scan(box, state):
    recs = [r for r in _records(box) if r.get("event") == "DELIVERY_ATTEMPT" and r.get("signer")]
    bridges = {(e["from"], e["to"]) for e in state["graph"]["edges"] if e["type"] == "MAY_REQUEST"}
    replay, probe, outside = Counter(), Counter(), Counter()
    for r in recs:
        reasons = " ".join(r.get("reasons") or [])
        if "REPLAY_ACROSS_RESTARTS" in reasons:
            replay[r["signer"]] += 1
        if any(code in reasons for code in PROBE_CODES):
            probe[r["signer"]] += 1
        if r["signer"] != "FOUNDER" and r.get("capability") and (r["signer"], r["capability"]) not in bridges:
            outside[r["signer"]] += 1
    findings = []
    for kind, counter in (("REPLAY_STORM", replay), ("PROBING", probe), ("OUTSIDE_ITS_BRIDGES", outside)):
        for signer, n in sorted(counter.items()):
            if n >= THRESHOLD:
                findings.append({"kind": kind, "sender": signer, "count": n, "evidence": box})
    return findings


def _qfile(base):
    return base + ".quarantine.json"


def quarantined(base):
    p = _qfile(base)
    if not os.path.exists(p):
        return {}
    try:
        with open(p) as f:
            return json.load(f)
    except (ValueError, OSError):
        return {"*": "QUARANTINE_LIST_UNREADABLE"}                       # unreadable -> everyone is held (safe direction)


def _write(base, q):
    tmp = _qfile(base) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(q, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, _qfile(base))


def contain(base, findings, now=None):
    now = time.time() if now is None else now
    q = quarantined(base)
    for f in findings:
        if f["sender"] not in q:
            q[f["sender"]] = "%s (%d records)" % (f["kind"], f["count"])
            try:
                blackbox.append(base + ".blackbox", {"event": "SENDER_QUARANTINED", "at": now, "sender": f["sender"], "finding": f["kind"]})
            except Exception:                                             # noqa: BLE001
                pass
    _write(base, q)
    return q


def lift(base, sender, decision_id, decisions, now=None):
    now = time.time() if now is None else now
    d = (decisions or {}).get(decision_id) or {}
    if not (d.get("status") == "CURRENT" and d.get("action") == "LIFT_QUARANTINE" and sender in (d.get("senders") or [])):
        return {"lifted": False, "reasons": ["LIFT_REQUIRES_FOUNDER_DECISION: no CURRENT decision %r lifting %s" % (decision_id, sender)]}
    q = quarantined(base)
    q.pop(sender, None)
    _write(base, q)
    try:
        blackbox.append(base + ".blackbox", {"event": "QUARANTINE_LIFTED", "at": now, "sender": sender, "decision": decision_id})
    except Exception:                                                     # noqa: BLE001
        pass
    return {"lifted": True}

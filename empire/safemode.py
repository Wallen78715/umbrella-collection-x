"""COLLECTION SAFE MODE (COLLECTION-X §014). When evidence becomes unreliable the Collection freezes every bridge,
keeps every read-only view, keeps every piece of evidence, and refuses uncertain operations until the FOUNDER says
otherwise. ENTERING is always allowed -- the safe direction needs no authority; LEAVING needs a CURRENT Founder decision
with action EXIT_SAFE_MODE from the committed register, never from a caller. Nothing here deletes evidence."""
import json
import os
import time

from . import blackbox


def _flag(base):
    return base + ".safemode"


def state(base):
    p = _flag(base)
    if not os.path.exists(p):
        return None
    try:
        with open(p) as f:
            return json.load(f)
    except (ValueError, OSError):
        return {"reason": "SAFE_MODE_FLAG_UNREADABLE"}                     # an unreadable flag is still safe mode


def _note(base, event):
    try:
        blackbox.append(base + ".blackbox", event)
    except Exception:                                                     # noqa: BLE001 -- a broken black box is often WHY
        pass                                                              # we are here; it must never block the safe direction


def enter(base, reason, by, now=None):
    now = time.time() if now is None else now
    rec = {"reason": reason, "by": by, "enteredAt": now}
    tmp = _flag(base) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(rec, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, _flag(base))
    _note(base, {"event": "SAFE_MODE_ENTERED", "at": now, "reason": reason, "by": by})
    return rec


def leave(base, decision_id, decisions, now=None):
    now = time.time() if now is None else now
    d = (decisions or {}).get(decision_id) or {}
    if not (d.get("status") == "CURRENT" and d.get("action") == "EXIT_SAFE_MODE"):
        _note(base, {"event": "SAFE_MODE_EXIT_REFUSED", "at": now, "decision": decision_id})
        return {"left": False, "reasons": ["EXIT_REQUIRES_FOUNDER_DECISION: no CURRENT decision %r with action EXIT_SAFE_MODE in the register" % decision_id]}
    if os.path.exists(_flag(base)):
        os.remove(_flag(base))
    _note(base, {"event": "SAFE_MODE_EXITED", "at": now, "decision": decision_id})
    return {"left": True, "decision": decision_id}

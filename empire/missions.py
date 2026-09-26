"""MULTI-SYSTEM MISSIONS (COLLECTION-X §019): bounded workflows across sovereign systems, every step travelling through
the transport under the Edge Gates. compile() refuses before anything runs: a step's capability must be exported by its
target's gate, and a WRITE step needs a CURRENT Founder decision in the register -- and since the transport never
delivers a write, such a mission can only be dry-run. run() keeps identity (one signer for every step), provenance (every
step in the black box under the mission id), authority (the gate decides each step), UNKNOWN and failure (a step that is
not RESULT stops its dependents and the mission ends PARTIALLY_COMPLETED, which is neither COMPLETED nor FAILED), and
disagreement (steps that answer one question differently end in CONFLICT with every answer shown, never averaged)."""
import time

from . import blackbox, transport


def compile(state, defn):
    problems, decisions = [], transport._register_decisions()
    ids = {s["id"] for s in defn["steps"]}
    for s in defn["steps"]:
        g = state["gates"].get(s["target"])
        spec = (g or {}).get("exported", {}).get(s["capability"])
        if not spec:
            problems.append("NOT_EXPORTED: %s/%s" % (s["target"], s["capability"]))
        elif spec["kind"] == "WRITE":
            d = decisions.get(s.get("founderDecisionId") or "")
            if not (d and d.get("status") == "CURRENT" and s["target"] in (d.get("systems") or []) and s["capability"] in (d.get("capabilities") or [])):
                problems.append("NEEDS_FOUNDER_DECISION: %s/%s" % (s["target"], s["capability"]))
            problems.append("WRITE_NEVER_DELIVERED: %s/%s -- the transport has no write path; dry run only" % (s["target"], s["capability"]))
        for dep in s.get("dependsOn") or []:
            if dep not in ids:
                problems.append("UNKNOWN_DEPENDENCY: %s -> %s" % (s["id"], dep))
    deps = {s["id"]: set(s.get("dependsOn") or []) for s in defn["steps"]}
    done, remaining = set(), dict(deps)
    for _ in range(len(deps) + 1):                                         # bounded: terminates whatever the guard says
        ready = [k for k, v in remaining.items() if v <= done]
        if not ready:
            break
        done.update(ready)
        for k in ready:
            remaining.pop(k)
    if remaining:                                                          # steps whose dependencies can never all run
        problems.append("DEADLOCK: %s wait on each other" % ", ".join(sorted(remaining)))
    return {"mission": defn["id"], "valid": not problems, "problems": problems}


def run(state, defn, gates, kernel, signer, private_key, trust, replay_log, now=None):
    now = time.time() if now is None else now
    c = compile(state, defn)
    if not c["valid"]:
        return {"mission": defn["id"], "state": "NOT_STARTED", "problems": c["problems"], "steps": {}}
    steps, answers = {}, {}
    blackbox.append(replay_log + ".blackbox", {"event": "MISSION_STARTED", "at": now, "mission": defn["id"], "signer": signer})
    for s in defn["steps"]:
        blocked = [d for d in (s.get("dependsOn") or []) if steps.get(d, {}).get("state") != "RESULT"]
        if blocked:
            steps[s["id"]] = {"state": "NOT_RUN", "why": "depends on %s" % ", ".join(blocked)}
            continue
        req = {"requester": {"systemId": signer}, "capability": s["capability"], "nonce": "%s-%s-%d" % (defn["id"], s["id"], int(now * 1000)),
               "apiVersion": "1.0.0", "dataClasses": list(s.get("dataClasses") or []), "issuedAt": now, "expiresAt": now + 120,
               "payload": dict(s.get("payload") or {}), "traceId": defn["id"]}
        g = gates[s["target"]]
        r = transport.deliver_signed(g, transport.sign_request(req, signer, private_key), state["systems"], kernel, trust, replay_log=replay_log, now=now)
        steps[s["id"]] = {"state": r["state"], "delivered": r["delivered"], "reasons": r.get("reasons"), "result": r.get("result"),
                          "servedBy": (r.get("response") or {}).get("responder"), "target": s["target"]}
        if s.get("question") and r["state"] == "RESULT":                  # UNKNOWN or unavailable is not a disagreement
            answers.setdefault(s["question"], []).append({"step": s["id"], "system": s["target"], "answer": r.get("result")})
        blackbox.append(replay_log + ".blackbox", {"event": "MISSION_STEP", "at": now, "mission": defn["id"], "step": s["id"], "state": r["state"]})
    conflicts = {q: a for q, a in answers.items() if len({str(x["answer"]) for x in a}) > 1}
    if conflicts:
        state_ = "CONFLICT"
    elif all(v["state"] == "RESULT" for v in steps.values()):
        state_ = "COMPLETED"
    elif any(v["state"] == "RESULT" for v in steps.values()):
        state_ = "PARTIALLY_COMPLETED"
    else:
        state_ = "FAILED"
    blackbox.append(replay_log + ".blackbox", {"event": "MISSION_ENDED", "at": now, "mission": defn["id"], "state": state_})
    return {"mission": defn["id"], "state": state_, "steps": steps, "signer": signer,
            "conflicts": {q: {"answers": a, "rule": "shown side by side; never averaged"} for q, a in conflicts.items()}}

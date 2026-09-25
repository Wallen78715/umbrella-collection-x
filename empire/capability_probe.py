"""CAPABILITY PROBE (FR-T1-034): the customs stage 'observable capabilities'.

A passport probe checks what a system SAYS about itself; a capability probe watches what it DOES. MIND is restored at
its admitted pin and, in a disposable runtime root, given a short SYNTHETIC screenplay (original, not canon, not
Lion Brand Studios IP). Each public operation is exercised and must return truth-labelled output; an unknown format
must be refused; and two of MIND's own DECLARED LIMITATIONS are checked for actually being there.

A declared limitation that no longer shows is not a failure: it is a DISCREPANCY between passport and behaviour, and
it is reported as one. Nothing here judges analytical quality; 'exercised' means 'ran and answered truthfully shaped'.
Records live in data/capabilities/, never beside passport probes (they must not be read as admission evidence).
"""
import json

from .probe_common import run_pinned

FIXTURE = """Title: SYNTHETIC TEST SCREENPLAY (Track 1 capability probe; not canon, not Lion Brand Studios IP)

INT. LIGHTHOUSE KITCHEN - NIGHT

ARNE (60s), a keeper with salt in his beard, sets two cups on the table.

ARNE
She said she would come before the storm.

A knock. THE WOMAN (30s) steps in from the rain.

THE WOMAN
The road is gone. I walked the cliff path.

BANG!

EXT. CLIFF PATH - CONTINUOUS

The lantern swings. Rain hammers the rocks.

INT. LIGHTHOUSE KITCHEN - LATER

MAYA
I kept the letter. You never read it.

ARNE
I read it every night.

Maya puts the letter on the table.
"""

REPORTS = ("scenes", "clock", "continuity", "evidence-audit", "epistemic-audit", "scorecard")

CHILD = r'''
import json, os, sys, tempfile, shutil
sys.path.insert(0, os.getcwd())
from mind_universe import platform as P
out = {"ops": {}, "limitations": {}}
root = tempfile.mkdtemp(prefix="empire-capability-root-")
try:
    p = P.MindPlatform(os.path.join(root, "rt"), "EMPIRE_CAPABILITY_PROBE")
    try:
        r = p.ingest(FIXTURE, "fountain", "synthetic.fountain")
        out["ops"]["ingest"] = {"ok": True, "truth": r.get("truth"), "scenes": r.get("scenes"),
                                "characters": sorted(r.get("characters_created") or [])}
    except Exception as e:
        out["ops"]["ingest"] = {"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:160])}
    for kind in REPORTS:
        try:
            rep = p.report(kind)
            out["ops"]["report." + kind] = {"ok": True, "truth": rep.get("truth") if isinstance(rep, dict) else None,
                                            "size": len(json.dumps(rep, default=str))}
        except Exception as e:
            out["ops"]["report." + kind] = {"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:160])}
    try:
        p.ingest(FIXTURE, "pdf", "x.pdf")
        out["refusesUnknownFormat"] = False
    except Exception as e:
        out["refusesUnknownFormat"] = type(e).__name__
    chars = out["ops"].get("ingest", {}).get("characters", [])
    out["limitations"]["genericRoleNotLinkedToLaterName"] = ("THE WOMAN" in chars and "MAYA" in chars)
    out["limitations"]["soundEffectIsNotACharacter"] = not any("BANG" in c for c in chars)
finally:
    shutil.rmtree(root, ignore_errors=True)
print("EMPIRE_PROBE_JSON=" + json.dumps(out, sort_keys=True))
'''

LIMITATION_TEXT = {
    "genericRoleNotLinkedToLaterName": "A generic role later identified by name",
    "soundEffectIsNotACharacter": "Sound effects are never characters",
}


EXPECTED_REFUSALS = {"unknownFormat": "SourceFormatNotRegistered", "tamperedAuditDetected": "AuditIntegrityError",
                     "founderSpeechNotStoredAsFact": "MemoryValidationError", "onlyFounderPromotesToFact": "MemoryAuthorityError"}


def probe(bundle, pin, workdir=None, timeout=300, now=None):
    # the data is prepended as plain assignments, so CHILD itself is ordinary Python (and can be swept)
    code = "FIXTURE = %s\nREPORTS = %s\n" % (json.dumps(FIXTURE), json.dumps(list(REPORTS))) + CHILD
    rec, out = run_pinned("MIND", bundle, pin, code, workdir, timeout, now)
    rec["kind"] = "CAPABILITY_PROBE"
    rec["fixture"] = "synthetic, non-canon Fountain screenplay (3 scenes) embedded in empire/capability_probe.py"
    if out is None:
        return rec
    ops = out["ops"]
    failed = sorted(k for k, v in ops.items() if not v.get("ok") or not v.get("truth"))
    # a refusal holds only when the system raises ITS OWN refusal, never an unrelated crash (a TypeError from a changed API
    # would otherwise read as 'refused')
    refused = out["refusesUnknownFormat"] == EXPECTED_REFUSALS["unknownFormat"]
    rec.update(ops=ops, refusesUnknownFormat=out["refusesUnknownFormat"], limitations=out["limitations"],
               refusals={"unknownFormat": refused})
    rec["exercised"] = "%d/%d" % (len(ops) - len(failed), len(ops))
    if ops.get("ingest", {}).get("scenes") != 3:
        failed.append("ingest.sceneCount")
    if not refused:
        failed.append("refusesUnknownFormat (%s)" % out["refusesUnknownFormat"])
    rec["discrepancies"] = sorted("declared limitation no longer observed: %s" % k
                                  for k, v in out["limitations"].items() if not v)
    rec["state"] = "CAPABILITY_FAILURE" if failed else "EXERCISED"
    if failed:
        rec["why"] = "operations failed or answered without a truth label: %s" % failed
    rec["summary"] = ("MIND did its job on a synthetic screenplay: %s operations answered with truth labels, an unknown "
                      "format was refused, and %d of %d of its declared limitations showed exactly as documented. "
                      "Synthetic input; quality not judged." % (rec["exercised"], sum(bool(v) for v in out["limitations"].values()),
                                                                len(out["limitations"])))
    return rec


CAPTAIN_CHILD = r'''
import json, os, sys, tempfile, shutil
sys.path.insert(0, os.getcwd())
from captain_mind.kernel import CaptainMind
from captain_mind.audit import AuditLedger
from captain_mind import memory as M
out = {"ops": {}, "refusals": {}}
root = tempfile.mkdtemp(prefix="empire-captain-capability-")
try:
    c1 = CaptainMind(root)
    a = (c1.identity.captain_id, c1.identity.boot_count)
    c2 = CaptainMind(root)                                      # a restart on the same root
    b = (c2.identity.captain_id, c2.identity.boot_count)
    out["ops"]["identity_persistence"] = {"ok": a[0] == b[0] and b[1] == a[1] + 1, "bootCounts": [a[1], b[1]]}
    n, entries = c2.audit.verify_chain(), len(c2.audit.entries())
    out["ops"]["audit"] = {"ok": n == entries > 0, "entries": entries}
    path = os.path.join(root, "var", "audit.jsonl")
    lines = open(path, encoding="utf-8").read().splitlines()
    lines[0] = lines[0].replace("CAPTAIN_BOOT", "CAPTAIN_B00T")
    tampered = os.path.join(root, "tampered.jsonl")
    open(tampered, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    try:
        AuditLedger(tampered).verify_chain()
        out["refusals"]["tamperedAuditDetected"] = False
    except Exception as e:
        out["refusals"]["tamperedAuditDetected"] = type(e).__name__
    pr = c2.brain.provider_for("reasoning")
    plan = pr.plan("Make a 20 second trailer for the launch")
    need = pr.interpret("make a short trailer film")["needed_capabilities"]
    out["ops"]["planning"] = {"ok": bool(plan) and "hollywood_zero.production" in need
                              and any(s["capability"] == "hollywood_zero.production" for s in plan),
                              "steps": len(plan), "namesUnconnectedDependency": "hollywood_zero.production" in need}
    m = c2.memory.create("launch date", "The Founder said the launch is in spring.", "FOUNDER_STATEMENT", "COMPANY")
    out["ops"]["memory_core"] = {"ok": m.get("memory_type") == "FOUNDER_STATEMENT"}
    try:
        c2.memory.create("launch date", "The launch is in spring.", "FACT", "COMPANY")
        out["refusals"]["founderSpeechNotStoredAsFact"] = False
    except Exception as e:
        out["refusals"]["founderSpeechNotStoredAsFact"] = type(e).__name__
    try:
        c2.memory.promote_to_fact(m["memory_id"], actor="CAPTAIN")
        out["refusals"]["onlyFounderPromotesToFact"] = False
    except Exception as e:
        out["refusals"]["onlyFounderPromotesToFact"] = type(e).__name__
    f = c2.memory.promote_to_fact(m["memory_id"], actor="EBRAHIM", verification_reference="capability probe")
    out["ops"]["founder_promotion"] = {"ok": f.get("memory_type") == "FACT"}
finally:
    shutil.rmtree(root, ignore_errors=True)
print("EMPIRE_PROBE_JSON=" + json.dumps(out, sort_keys=True))
'''


def probe_captain(bundle, pin, workdir=None, timeout=300, now=None):
    """Captain Mind's own behaviours: identity survives a restart, the audit chain detects tampering, plans name the
    systems they need even when unconnected, and memory keeps Founder authority (no silent FACT, no promotion by Captain)."""
    rec, out = run_pinned("CAPTAIN_MIND", bundle, pin, CAPTAIN_CHILD, workdir, timeout, now)
    rec["kind"] = "CAPABILITY_PROBE"
    rec["fixture"] = "disposable Captain root; one synthetic Founder statement ('launch in spring')"
    if out is None:
        return rec
    ops = out["ops"]
    raised = out["refusals"]                                   # the exception NAME each refusal raised, or False
    refusals = {k: v == EXPECTED_REFUSALS.get(k) for k, v in raised.items()}
    failed = sorted(k for k, v in ops.items() if not v.get("ok")) + sorted("%s (%s)" % (k, raised[k]) for k, v in refusals.items() if not v)
    rec.update(ops=ops, refusals=refusals, raised=raised, limitations={}, discrepancies=[])
    rec["exercised"] = "%d/%d" % (sum(1 for v in ops.values() if v.get("ok")), len(ops))
    rec["state"] = "CAPABILITY_FAILURE" if failed else "EXERCISED"
    if failed:
        rec["why"] = "behaviours failed or refusals did not hold: %s" % failed
    rec["summary"] = ("Captain Mind did its job in a disposable workspace: %s behaviours held (identity survived a restart, "
                      "plans named the unconnected Hollywood Zero they need), and %d of %d refusals held (a tampered audit "
                      "trail was detected; your words were not stored as fact; only you can promote a memory to fact)."
                      % (rec["exercised"], sum(1 for v in refusals.values() if v), len(refusals)))
    return rec

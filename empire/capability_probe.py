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
FIXTURE = %s
REPORTS = %s
out = {"ops": {}, "limitations": {}}
root = tempfile.mkdtemp(prefix="empire-capability-root-")
try:
    p = P.MindPlatform(os.path.join(root, "rt"), "EMPIRE_CAPABILITY_PROBE")
    try:
        r = p.ingest(FIXTURE, "fountain", "synthetic.fountain")
        out["ops"]["ingest"] = {"ok": True, "truth": r.get("truth"), "scenes": r.get("scenes"),
                                "characters": sorted(r.get("characters_created") or [])}
    except Exception as e:
        out["ops"]["ingest"] = {"ok": False, "error": "%%s: %%s" %% (type(e).__name__, str(e)[:160])}
    for kind in REPORTS:
        try:
            rep = p.report(kind)
            out["ops"]["report." + kind] = {"ok": True, "truth": rep.get("truth") if isinstance(rep, dict) else None,
                                            "size": len(json.dumps(rep, default=str))}
        except Exception as e:
            out["ops"]["report." + kind] = {"ok": False, "error": "%%s: %%s" %% (type(e).__name__, str(e)[:160])}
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


def probe(bundle, pin, workdir=None, timeout=300, now=None):
    code = CHILD % (json.dumps(FIXTURE), json.dumps(list(REPORTS)))
    rec, out = run_pinned("MIND", bundle, pin, code, workdir, timeout, now)
    rec["kind"] = "CAPABILITY_PROBE"
    rec["fixture"] = "synthetic, non-canon Fountain screenplay (3 scenes) embedded in empire/capability_probe.py"
    if out is None:
        return rec
    ops = out["ops"]
    failed = sorted(k for k, v in ops.items() if not v.get("ok") or not v.get("truth"))
    rec.update(ops=ops, refusesUnknownFormat=out["refusesUnknownFormat"], limitations=out["limitations"])
    rec["exercised"] = "%d/%d" % (len(ops) - len(failed), len(ops))
    if ops.get("ingest", {}).get("scenes") != 3:
        failed.append("ingest.sceneCount")
    if not out["refusesUnknownFormat"]:
        failed.append("refusesUnknownFormat")
    rec["discrepancies"] = sorted("declared limitation no longer observed: %s" % k
                                  for k, v in out["limitations"].items() if not v)
    rec["state"] = "CAPABILITY_FAILURE" if failed else "EXERCISED"
    if failed:
        rec["why"] = "operations failed or answered without a truth label: %s" % failed
    return rec

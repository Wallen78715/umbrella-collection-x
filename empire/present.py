"""THE PRESENTATION CONTRACT (COLLECTION-X §029 invention, built): a human-facing sentence is presentable only if it
carries the claim it comes from and that claim's epistemic state; a sentence without a tag is refused, and a sentence
whose words claim MORE than its epistemic state allows is refused as an OVERCLAIM. This is the Captain interface rule
(§023) made mechanical: a surface may present derived knowledge, never add a fact, never strengthen one."""
import re

from . import knowledge

FORBIDDEN = {"UNVERIFIED": ("verified", "proven", "confirmed", "is connected", "works"),
             "DECLARED_NOT_PROVEN": ("verified", "proven", "confirmed", "tested"),
             "CLAIMED_BY_ANOTHER": ("verified", "proven", "confirmed"),
             "BUILDER_VERIFIED": ("independently", "proven", "reviewed"),
             "WAS_TRUE_NOW_STALE": ("is connected", "currently", "is verified", "works"),
             "SIMULATED_ONLY": ("real", "production", "proven", "works"),
             "PARTIALLY_INDEPENDENTLY_ASSURED": ("fully", "proven", "independently verified"),
             "NOT_INDEPENDENTLY_VERIFIED": ("independently", "proven", "reviewed"),
             "RECORDS_DISAGREE": ("verified", "proven", "confirmed", "is connected"),
             "UNKNOWN": ("verified", "proven", "confirmed", "works"),
             "NOT_AUTHORIZED_TO_KNOW": ("verified", "proven", "confirmed", "contains")}
TAG = re.compile(r"\[([A-Za-z0-9_.:>-]+)\s*\|\s*([A-Z_]+)\s*\|\s*([A-Z_]+)\]\s*$")


def sentence(state, claim_id, now=None):
    a = knowledge.why(state, claim_id, now)
    c = next((x for x in state.get("claims") or [] if x["id"] == claim_id), None)
    text = 'claim "%s": %s (%s).' % (c["statement"] if c else claim_id, a["epistemic"].replace("_", " ").lower(), a["freshness"].lower())
    return {"text": "%s [%s | %s | %s]" % (text, claim_id, a["epistemic"], a["freshness"]), "claim": claim_id, "epistemic": a["epistemic"], "freshness": a["freshness"]}


def compose(state, claim_ids, now=None):
    return {"sentences": [sentence(state, c, now) for c in claim_ids], "contract": "every sentence carries [claim | epistemic | freshness]; validate() enforces it"}


def validate(text):
    """Refuse any sentence without its tag, with an unknown epistemic state, or whose words outrun that state."""
    problems = []
    for i, s in enumerate([x.strip() for x in re.split(r"(?<=\])\s+", text.strip()) if x.strip()], 1):
        m = TAG.search(s)
        if not m:
            problems.append("UNTAGGED: sentence %d carries no [claim | epistemic | freshness] tag" % i)
            continue
        claim, ep, fr = m.groups()
        if ep not in knowledge.EPISTEMIC:
            problems.append("UNKNOWN_EPISTEMIC_STATE: sentence %d says %s" % (i, ep))
            continue
        body = re.sub(r'claim "[^"]*"', "", s[:m.start()]).lower()          # a quoted claim is assessed, not asserted
        body = body.replace(ep.replace("_", " ").lower(), "")               # the tag's own phrase is not an assertion either
        for word in FORBIDDEN.get(ep, ()):
            if re.search(r"\b%s\b" % re.escape(word), body):                # whole words: 'unverified' is not 'verified'
                problems.append("OVERCLAIM: sentence %d says %r but its claim %s is %s" % (i, word, claim, ep))
    return {"presentable": not problems, "problems": problems}

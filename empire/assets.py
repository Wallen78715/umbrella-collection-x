"""ASSET ESTATE CONTRACTS (§073-§076). Built before the asset estate arrives (ruling FR-T1-030); exercised on synthetic
records only. Nothing here can promote a file by its name, invent an approval, or create a right.

    §073 classify_asset      media -> CANONICAL | REFERENCE | PRODUCTION | DRAFT | SUPERSEDED | UNKNOWN_PROVENANCE
    §074 captain registry    model, rig, still, animation, voice, costume, persona: APPROVED only with a Founder decision
    §075 rights_state        CLEARED | NOT_CLEARED | UNKNOWN, surfaced from documented records, never created
    §076 check_translation   a canon name may not be altered by translation without an approved localized form
"""
ASSET_CLASSES = ("CANONICAL", "REFERENCE", "PRODUCTION", "DRAFT", "SUPERSEDED", "UNKNOWN_PROVENANCE")
CAPTAIN_ASSET_KINDS = ("model", "rig", "still", "animation", "voice", "costume", "persona")
# Founder-stated canon names (directive §000, §025-§027, §111). Matching is case-insensitive.
CANON_NAMES = ("Captain Commander", "Captain", "My Lion", "Lion Beat", "Lion Land", "Lion Paws", "Lion Empire",
               "Hollywood Zero", "CyberKidz", "HealthKidz", "WHITEBOXX", "MIND", "UMBRELLA",
               "To York", "The Last Beach", "From Earth to Space")


def _decision_valid(decision_id, decisions, rulings):
    if not isinstance(decision_id, str):
        return False
    d = decisions.get(decision_id)
    if d and d.get("status") == "CURRENT":
        return True
    r = next((x for x in rulings if x.get("id") == decision_id), None)
    return bool(r) and r.get("status") == "CURRENT"


# ------------------------------------------------------------------------------------------------ §073
def classify_asset(entry, approvals, decisions, rulings):
    """entry: an intake index entry {name, sha256, kind}. approvals: {sha256: {class, decisionId, source}}.
    The class comes ONLY from an approval that names these exact bytes and cites a CURRENT Founder decision."""
    entry = entry if isinstance(entry, dict) else {}
    approvals = approvals if isinstance(approvals, dict) else {}                                     # hardening H11
    decisions = decisions if isinstance(decisions, dict) else {}
    rec = {"sha256": entry.get("sha256"), "seenAs": entry.get("name"), "class": "UNKNOWN_PROVENANCE", "why": "no approval"}
    a = approvals.get(entry.get("sha256")) if isinstance(entry.get("sha256"), str) else None
    if not isinstance(a, dict):
        return rec
    if a is None:
        return rec
    if a.get("class") not in ASSET_CLASSES:
        rec["why"] = "approval names an unknown class %r" % a.get("class")
    elif not a.get("source"):
        rec["why"] = "approval has no source document"
    elif not _decision_valid(a.get("decisionId"), decisions, rulings):
        rec["why"] = "approval cites %r, which is not a CURRENT Founder decision" % a.get("decisionId")
    else:
        rec.update({"class": a["class"], "why": "approved by %s" % a["decisionId"], "source": a["source"]})
    return rec


# ------------------------------------------------------------------------------------------------ §074
def captain_registry(records, decisions, rulings):
    """records: [{kind, sha256, source, decisionId}]. Every kind is present in the output; unapproved -> CANON_REQUIRED."""
    out = {k: {"state": "CANON_REQUIRED", "why": "no approved asset"} for k in CAPTAIN_ASSET_KINDS}
    for r in records:
        k = r.get("kind")
        if k not in out:
            continue
        if r.get("sha256") and r.get("source") and _decision_valid(r.get("decisionId"), decisions, rulings):
            out[k] = {"state": "APPROVED", "sha256": r["sha256"], "source": r["source"], "decisionId": r["decisionId"]}
        elif out[k]["state"] != "APPROVED":
            out[k] = {"state": "CANON_REQUIRED", "why": "record lacks bytes, source or a CURRENT decision"}
    return out


def captain_canon(registry, version):
    """The canonical Captain for universe.captain_presentation exists only once persona AND model are APPROVED."""
    if registry.get("persona", {}).get("state") == "APPROVED" and registry.get("model", {}).get("state") == "APPROVED":
        return {"captainId": "captain-commander", "version": version,
                "persona": registry["persona"]["sha256"], "model": registry["model"]["sha256"]}
    return None


# ------------------------------------------------------------------------------------------------ §075
RIGHTS_FIELDS = ("owner", "license", "territories", "platforms", "start", "end", "restrictions", "source")


def rights_state(record, use):
    """record: a DOCUMENTED rights record or None; use: {territory, platform, date (YYYY-MM-DD), purpose}.
    UMBRELLA surfaces rights; it never creates them: no record, or a record without its source, is UNKNOWN."""
    if not record or not isinstance(record, dict):
        return {"state": "UNKNOWN", "why": "no rights record"}
    if not isinstance(use, dict):
        return {"state": "UNKNOWN", "why": "no intended use stated"}                                  # hardening H12
    shapes = {"territories": list, "platforms": list, "restrictions": list, "start": str, "end": str}
    if any(not isinstance(record.get(k), t) for k, t in shapes.items()):
        return {"state": "UNKNOWN", "why": "record fields are not the documented shapes"}
    missing = [f for f in RIGHTS_FIELDS if f not in record]
    if missing or not record.get("source"):
        return {"state": "UNKNOWN", "why": "record incomplete or undocumented: %s" % (missing or ["source"])}
    if record.get("createdBy") in ("AI", "MIND", "CAPTAIN_MIND", "UMBRELLA"):
        return {"state": "UNKNOWN", "why": "a right asserted by a machine is not a right"}
    reasons = []
    if use.get("territory") not in record["territories"] and "WORLD" not in record["territories"]:
        reasons.append("territory %s not licensed" % use.get("territory"))
    if use.get("platform") not in record["platforms"]:
        reasons.append("platform %s not licensed" % use.get("platform"))
    if not (record["start"] <= use.get("date", "") <= record["end"]):
        reasons.append("date %s outside %s..%s" % (use.get("date"), record["start"], record["end"]))
    if use.get("purpose") in record.get("restrictions", []):
        reasons.append("purpose %s is restricted" % use.get("purpose"))
    return {"state": "NOT_CLEARED", "why": "; ".join(reasons)} if reasons else {"state": "CLEARED", "source": record["source"]}


# ------------------------------------------------------------------------------------------------ §076
def check_translation(source_text, translated_text, lang, approved_forms=None):
    """approved_forms: {(canon_name, lang): localized_form} — each from a Founder decision. Returns violations."""
    from .universe import ContractRefused
    if not isinstance(source_text, str) or not isinstance(translated_text, str):
        raise ContractRefused("NOT_TEXT", "translations are checked as text")                        # hardening H10
    approved_forms = approved_forms if isinstance(approved_forms, dict) else {}
    violations, src, dst = [], source_text.lower(), translated_text.lower()
    for name in sorted(CANON_NAMES, key=len, reverse=True):
        n = name.lower()
        if n in src:
            src = src.replace(n, " ")                     # longer names first: 'Captain Commander' before 'Captain'
            form = approved_forms.get((name, lang))
            if n not in dst and not (form and form.lower() in dst):
                violations.append("canon name %r altered or dropped in %s translation" % (name, lang))
    return violations


def summary(inp):
    """What the estate holds today: every media entry found by intake, classified; the Captain registry; rights."""
    approvals, decisions, rulings = {}, inp["decisions"]["decisions"], inp["rulings"]["rulings"]
    media = [e for a in inp["artifacts"].values() for _, r in _walk(a.get("inspection", {}))
             for e in r.get("entries", []) if e.get("kind") == "MEDIA"]
    classified = [classify_asset(e, approvals, decisions, rulings) for e in media]
    counts = {c: sum(1 for x in classified if x["class"] == c) for c in ASSET_CLASSES}
    return {"mediaFound": len(media), "byClass": counts, "captain": captain_registry([], decisions, rulings),
            "rightsRecords": 0, "approvedLocalizedForms": 0, "canonNames": list(CANON_NAMES),
            "note": "asset estate not supplied; every media file found stays UNKNOWN_PROVENANCE until a Founder decision "
                    "names its bytes"}


def _walk(rec):
    yield "/", rec
    for sub in (rec.get("nested") or {}).values():
        yield from _walk(sub)

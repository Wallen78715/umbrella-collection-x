"""TIME MACHINE (COLLECTION-X §010). 'What did the Collection believe on date X?', 'When did this bridge become
trusted?', 'Why was this considered ready then?' -- answered ONLY from preserved history: the derived state as it was
committed, read from git objects, never from the working tree and never by rewriting today's state backwards. A date
before the preserved history is UNKNOWN, not 'the earliest state'."""
import json
import subprocess

from . import knowledge


def _git(root, *a):
    return subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)


def commit_at(root, when):
    r = _git(root, "rev-list", "-1", "--before=%s" % when, "HEAD")
    return r.stdout.strip() or None


def _load(root, commit, name):
    r = _git(root, "show", "%s:state/%s" % (commit, name))
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def _rows(o, key):
    o = o if isinstance(o, list) else (o.get(key, o) if isinstance(o, dict) else [])
    return o if isinstance(o, list) else list(o.values())


def _history_start(root):
    r = _git(root, "log", "--reverse", "--format=%cI", "HEAD")
    lines = r.stdout.split()
    return lines[0] if lines else None


def believed(root, when, system, field="connectionState"):
    c = commit_at(root, when)
    if c is None:
        return {"asOf": when, "state": "UNKNOWN", "why": "no preserved evidence that early (history starts %s)" % _history_start(root)}
    gates = _load(root, c, "gates.json")
    if gates is None:
        return {"asOf": when, "state": "UNKNOWN", "why": "the gates were not yet derived at %s" % c[:12]}
    g = next((x for x in _rows(gates, "gates") if x.get("systemId") == system), None)
    if g is None:
        return {"asOf": when, "state": "UNKNOWN", "why": "%s was not a known system at %s" % (system, c[:12])}
    return {"asOf": when, "value": g.get(field), "commit": c, "committedAt": _git(root, "log", "-1", "--format=%cI", c).stdout.strip(),
            "source": "git show %s:state/gates.json" % c[:12]}


def became(root, system, value="CONNECTED", field="connectionState"):
    """The first preserved commit at which the field held the value -- or NEVER."""
    for c in _git(root, "log", "--reverse", "--format=%H", "HEAD", "--", "state/gates.json").stdout.split():
        g = next((x for x in _rows(_load(root, c, "gates.json") or [], "gates") if x.get("systemId") == system), None)
        if g is not None and g.get(field) == value:
            return {"system": system, "value": value, "commit": c, "at": _git(root, "log", "-1", "--format=%cI", c).stdout.strip()}
    return {"system": system, "value": value, "state": "NEVER", "why": "no preserved commit shows %s %s" % (system, value)}


def why_then(root, when, claim_id, judged_at=None):
    """Why was this believed at `when`? The historical state, judged at `judged_at` (default: that same moment)."""
    import calendar
    import time
    c = commit_at(root, when)
    if c is None:
        return {"asOf": when, "state": "UNKNOWN", "why": "no preserved evidence that early"}
    st = {"capabilities": _rows(_load(root, c, "capabilities.json") or [], "capabilities"),
          "systems": {r["systemId"]: r for r in _rows(_load(root, c, "registry.json") or [], "systems")},
          "gates": {g["systemId"]: g for g in _rows(_load(root, c, "gates.json") or [], "gates")}}
    at = judged_at or when
    now = float(calendar.timegm(time.strptime(at[:19], "%Y-%m-%dT%H:%M:%S")))
    return dict(knowledge.why(st, claim_id, now), asOf=when, commit=c)

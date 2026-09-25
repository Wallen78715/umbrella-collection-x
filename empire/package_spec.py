"""EMPIRE-PACKAGE/1 — the frozen, evidence-backed package either track hands over (§062, §065, §101, §103).

The same rules bind Track 1 and Track 2: Track 1's own package must pass this validator before it is delivered.
A package is a JSON manifest delivered BESIDE a git bundle (a tree cannot contain its own commit).

`validate(manifest)` returns a list of violations; an empty list means the package is structurally admissible for
intake. Admissible is not adopted: adoption follows §063 (discover, compare, classify, test, attack, prove).
"""
import re

SPEC = "EMPIRE-PACKAGE/1"
HEX40, HEX64 = re.compile(r"^[0-9a-f]{40}$"), re.compile(r"^[0-9a-f]{64}$")
TEST_RESULTS = ("GREEN", "PARTIAL_ALL_FAILURES_ATTRIBUTED_TO_MISSING_DEPENDENCIES", "NOT_GREEN")
REVIEW_STATES = ("BUILDER_VERIFIED_ONLY", "INDEPENDENTLY_REVIEWED")
KILLED = re.compile(r"^(\d+)/(\d+) KILLED$")

FIELDS = {
    "spec": "the literal string %s" % SPEC,
    "track": "TRACK1 or TRACK2",
    "builder": "who built it (a name; never the reviewer)",
    "candidate": "{tag, branch, commit (40 hex), tree (40 hex), bundleSha256 (64 hex)}",
    "tests": "{command, result (%s), count > 0, evidence}" % " | ".join(TEST_RESULTS),
    "mutation": "{command, result 'k/n KILLED', evidence}; survivors must be listed if k < n",
    "compatibilityContract": "{name, version, document}: what the receiving side can rely on",
    "exportedApis": "non-empty list of {surface, kind}",
    "migrationNotes": "non-empty text ('NONE: first package' is allowed)",
    "limitations": "non-empty list: every candidate has limits; a package claiming none is refused",
    "externalBlockers": "list (may be empty)",
    "reviewState": "%s; INDEPENDENTLY_REVIEWED needs a reviewer who is not the builder" % " | ".join(REVIEW_STATES),
    "recovery": "{method, verifiedBy}: how to restore from the bundle alone, and the evidence that it was done",
}


def validate(m):
    v = []
    if not isinstance(m, dict):
        return ["manifest is not an object"]
    for k in FIELDS:
        if k not in m:
            v.append("missing %s (%s)" % (k, FIELDS[k]))
    if v:
        return v
    if m["spec"] != SPEC:
        v.append("spec must be %s" % SPEC)
    if m["track"] not in ("TRACK1", "TRACK2"):
        v.append("track must be TRACK1 or TRACK2")
    c = m["candidate"] if isinstance(m["candidate"], dict) else {}
    for k, rx in (("commit", HEX40), ("tree", HEX40), ("bundleSha256", HEX64)):
        if not rx.match(str(c.get(k, ""))):
            v.append("candidate.%s must be full hex, got %r" % (k, c.get(k)))
    for k in ("tag", "branch"):
        if not c.get(k):
            v.append("candidate.%s is required" % k)
    t = m["tests"] if isinstance(m["tests"], dict) else {}
    if t.get("result") not in TEST_RESULTS:
        v.append("tests.result must be one of %s" % (TEST_RESULTS,))
    if not isinstance(t.get("count"), int) or t.get("count", 0) <= 0:
        v.append("tests.count must be a positive integer (a run that ran nothing proves nothing)")
    if not t.get("evidence") or not t.get("command"):
        v.append("tests need a command and an evidence pointer")
    mu = m["mutation"] if isinstance(m["mutation"], dict) else {}
    km = KILLED.match(str(mu.get("result", "")))
    if not km or int(km.group(2)) == 0:
        v.append("mutation.result must read 'k/n KILLED' with n > 0")
    elif int(km.group(1)) < int(km.group(2)) and not mu.get("survivors"):
        v.append("mutation has survivors but does not list them")
    if not mu.get("evidence"):
        v.append("mutation needs an evidence pointer")
    cc = m["compatibilityContract"] if isinstance(m["compatibilityContract"], dict) else {}
    for k in ("name", "version", "document"):
        if not cc.get(k):
            v.append("compatibilityContract.%s is required" % k)
    apis = m["exportedApis"]
    if not isinstance(apis, list) or not apis or not all(isinstance(a, dict) and a.get("surface") and a.get("kind") for a in apis):
        v.append("exportedApis must be a non-empty list of {surface, kind}")
    if not str(m["migrationNotes"]).strip():
        v.append("migrationNotes must not be empty")
    if not isinstance(m["limitations"], list) or not m["limitations"]:
        v.append("limitations must be a non-empty list: a package claiming no limits is refused")
    if not isinstance(m["externalBlockers"], list):
        v.append("externalBlockers must be a list")
    if m["reviewState"] not in REVIEW_STATES:
        v.append("reviewState must be one of %s" % (REVIEW_STATES,))
    elif m["reviewState"] == "INDEPENDENTLY_REVIEWED" and (not m.get("reviewer") or m.get("reviewer") == m.get("builder")):
        v.append("INDEPENDENTLY_REVIEWED needs a reviewer who is not the builder (§106)")
    r = m["recovery"] if isinstance(m["recovery"], dict) else {}
    if not r.get("method") or not r.get("verifiedBy"):
        v.append("recovery needs a method and the evidence that it was verified")
    return v


def spec_markdown():
    rows = "\n".join("| `%s` | %s |" % (k, d) for k, d in FIELDS.items())
    return ("# %s: the Track-2 → Empire (and Track-1) package specification\n\n"
            "Generated from `empire/package_spec.py`; the document and the validator cannot drift apart.\n\n"
            "Deliver: the git bundle, its `.sha256`, and this JSON manifest beside it. Track 1 verifies the bundle by its "
            "bytes, restores it, checks commit and tree, re-runs the stated tests, and only then compares (§063). "
            "Nothing is merged because it passed this check.\n\n| Field | Requirement |\n|---|---|\n%s\n\n"
            "Refused outright: a package without limitations; tests that ran nothing; mutation results that hide "
            "survivors; independent review claimed by the builder.\n" % (SPEC, rows))

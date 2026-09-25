# EMPIRE-PACKAGE/1: the Track-2 → Empire (and Track-1) package specification

Generated from `empire/package_spec.py`; the document and the validator cannot drift apart.

Deliver: the git bundle, its `.sha256`, and this JSON manifest beside it. Track 1 verifies the bundle by its bytes, restores it, checks commit and tree, re-runs the stated tests, and only then compares (§063). Nothing is merged because it passed this check.

| Field | Requirement |
|---|---|
| `spec` | the literal string EMPIRE-PACKAGE/1 |
| `track` | TRACK1 or TRACK2 |
| `builder` | who built it (a name; never the reviewer) |
| `candidate` | {tag, branch, commit (40 hex), tree (40 hex), bundleSha256 (64 hex)} |
| `tests` | {command, result (GREEN | PARTIAL_ALL_FAILURES_ATTRIBUTED_TO_MISSING_DEPENDENCIES | NOT_GREEN), count > 0, evidence} |
| `mutation` | {command, result 'k/n KILLED', evidence}; survivors must be listed if k < n |
| `compatibilityContract` | {name, version, document}: what the receiving side can rely on |
| `exportedApis` | non-empty list of {surface, kind} |
| `migrationNotes` | non-empty text ('NONE: first package' is allowed) |
| `limitations` | non-empty list: every candidate has limits; a package claiming none is refused |
| `externalBlockers` | list (may be empty) |
| `reviewState` | BUILDER_VERIFIED_ONLY | INDEPENDENTLY_REVIEWED; INDEPENDENTLY_REVIEWED needs a reviewer who is not the builder |
| `recovery` | {method, verifiedBy}: how to restore from the bundle alone, and the evidence that it was done |

Refused outright: a package without limitations; tests that ran nothing; mutation results that hide survivors; independent review claimed by the builder.

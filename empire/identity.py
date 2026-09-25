"""CANONICAL MACHINE IDENTITY (§008).

Names are labels, never identity. Two candidates are the same only if system, repository, commit and tree all agree;
an artifact hash, where both sides have one, must agree too. This prevents two similarly named repositories
(e.g. two 'UMBRELLA' lines, or two MIND bundles of the same commit) from being mistaken for one another.
"""
import hashlib
import json
import re

HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SYSTEM_ID = re.compile(r"^[A-Z][A-Z0-9_]{1,40}$")


class IdentityError(ValueError):
    pass


def candidate_identity(system_id, repository_id, candidate_id, version, commit, tree, artifact_sha256=None):
    if not SYSTEM_ID.match(system_id or ""):
        raise IdentityError("system id %r is not canonical (UPPER_SNAKE)" % (system_id,))
    if not repository_id:
        raise IdentityError("repository id is required")
    for label, v in (("commit", commit), ("tree", tree)):
        if not isinstance(v, str) or not HEX40.match(v):
            raise IdentityError("%s must be a full 40-hex git id, got %r" % (label, v))
    if artifact_sha256 is not None and not HEX64.match(artifact_sha256):
        raise IdentityError("artifact sha256 must be 64 hex, got %r" % (artifact_sha256,))
    ident = {"systemId": system_id, "repositoryId": repository_id, "candidateId": candidate_id, "version": version,
             "commit": commit, "tree": tree, "artifactSha256": artifact_sha256}
    ident["identityKey"] = identity_key(ident)
    return ident


def identity_key(ident):
    core = {k: ident[k] for k in ("systemId", "repositoryId", "commit", "tree")}
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()[:24]


def same_candidate(a, b):
    """True only on full machine agreement. A shared name with different commit/tree is a DIFFERENT candidate."""
    for k in ("systemId", "repositoryId", "commit", "tree"):
        if a.get(k) != b.get(k):
            return False
    if a.get("artifactSha256") and b.get("artifactSha256") and a["artifactSha256"] != b["artifactSha256"]:
        # Same commit/tree carried by two different bundles is normal (e.g. the review bundle adds a tag); it is the
        # same CANDIDATE only when the caller does not pin an artifact. Pinned artifacts must match.
        return False
    return True

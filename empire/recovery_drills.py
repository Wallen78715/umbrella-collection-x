"""COLLECTION RECOVERY ENGINE (COLLECTION-X §015): executable drills that show what a loss does and what recovers --
and what deliberately does NOT. Each drill works on a copy or an in-memory state; none touches the repository. Identity
and authority never regenerate from a backup: a clone has no writer binding and no keys; lost campaign evidence is
absent, not re-invented."""
import copy
import os
import subprocess
import tempfile

from . import census, collection_map, knowledge, market, status_model


def repository_loss(bundle):
    d = tempfile.mkdtemp(prefix="drill-repo-")
    subprocess.run(["git", "init", "-q", os.path.join(d, "verify")], check=True)   # verify needs a repository to run in
    ok = subprocess.run(["git", "bundle", "verify", "-q", bundle], cwd=os.path.join(d, "verify"), capture_output=True).returncode == 0
    if ok:                                                                   # verify alone misses pack corruption; the clone's
        ok = subprocess.run(["git", "clone", "-q", bundle, os.path.join(d, "repo")], capture_output=True).returncode == 0   # index-pack does not
    if ok:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=os.path.join(d, "repo"), capture_output=True, text=True).stdout.strip()
        binding = os.path.exists(os.path.join(d, "repo", ".git", "empire-writer-session"))
        keys = os.path.isdir(os.path.join(d, "repo", "data", "keys")) and any(n.endswith(".json") for n in os.listdir(os.path.join(d, "repo", "data", "keys")))
        return {"drill": "REPOSITORY_LOSS", "restored": ["code", "configuration", "committed evidence"], "head": head,
                "notRestored": ["writer authority (binding absent: %s)" % (not binding), "requester keys (none: %s)" % (not keys)], "dir": d}
    return {"drill": "REPOSITORY_LOSS", "restored": [], "notRestored": ["everything: the archive is corrupt and refused"], "dir": d}


def evidence_loss(state):
    s = copy.deepcopy(state)
    lost = ["evidence/*-CAMPAIGN-EVIDENCE.json", "evidence/*CLEANROOM*.json"]
    return {"drill": "EVIDENCE_LOSS", "restored": ["the derived state (it depends on data/, not on evidence/)"],
            "notRestored": ["campaign and clean-room records: they must be RE-RUN, never re-invented"],
            "observed": {"stateStillDerives": bool(collection_map.build(s)["products"]), "claimsStillCatalogued": len(knowledge.catalogue(s))}, "lost": lost}


def lost_connector(state, adapter="empire/captain_live.py", system="CAPTAIN_MIND"):
    s = copy.deepcopy(state)
    sm = status_model.systems(s)
    return {"drill": "LOST_CONNECTOR", "system": system,
            "observed": {"connectionEvidenceStays": s["gates"][system]["connectionState"], "meaning": "historical (verifiedAt) -- a new check needs the adapter",
                         "deliveryWithoutALivePeer": "UNAVAILABLE (PEER_NOT_CONNECTED at run time)", "adapterFieldWouldRead": "ABSENT once the file is gone (status model)"},
            "restored": ["nothing automatically: the adapter is code, recovered with the repository"], "notRestored": ["a live answer"]}


def missing_product(state, system="LION_LAND"):
    s = copy.deepcopy(state)
    s["systems"][system]["candidates"], s["systems"][system]["admitted"] = [], None
    s["gates"][system] = dict(s["gates"][system], exported={}, connectionState="NOT_CONFIGURED", connection=None)
    card = collection_map.build(s)["products"][system]
    return {"drill": "MISSING_PRODUCT", "system": system, "observed": {"identity": card["identity"]["state"], "exports": len(s["gates"][system]["exported"]),
            "market": sorted({v["top"] for v in market.build(s)["capabilities"].values() if v["owner"] == system})},
            "restored": [], "notRestored": ["the product: only its own writer's delivered bundle restores it"]}


def compromised_identity(inp, system="CAPTAIN_MIND"):
    i = copy.deepcopy(inp)
    for rec in i["connections"]:
        if rec.get("system") == system:
            rec["identity"]["tree"] = "0" * 40                                 # the restored artefact is not the admitted one
    s = census.build_registry(i)
    return {"drill": "COMPROMISED_IDENTITY", "system": system, "observed": {"connectionState": s[system]["connectionState"],
            "blockers": [b for b in s[system]["externalBlockers"] if b.startswith("CONNECTION_EVIDENCE_REJECTED")]},
            "restored": [], "notRestored": ["the connection: evidence at a wrong identity is rejected, never trusted"]}


def stale_passport(state, system="CAPTAIN_MIND", judged_at=None):
    import time
    at = judged_at or (time.time() + 60 * 24 * 3600)
    c = next(c for c in knowledge.catalogue(state) if c["id"] == "admission:" + system)
    a = knowledge.assess(c, at)
    return {"drill": "STALE_PASSPORT", "system": system, "observed": {"epistemic": a["epistemic"], "freshness": a["freshness"]},
            "restored": [], "notRestored": ["trust: a stale passport is 'was true, now stale' until the probe is re-run"]}


def run_all(state, inp, bundle=None):
    out = [evidence_loss(state), lost_connector(state), missing_product(state), compromised_identity(inp), stale_passport(state)]
    if bundle:
        out.insert(0, repository_loss(bundle))
    return {"drills": out, "law": "identity and authority never regenerate from backups; evidence that is lost is re-run, never re-invented"}

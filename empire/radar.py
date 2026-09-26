"""COLLECTION RADAR (COLLECTION-X §004). Mechanical discovery of architectural gaps in the verified state. It produces
FINDINGS -- kind, subject, evidence -- and changes nothing. What it cannot detect it says it cannot detect
('undocumented assumptions' have no mechanical signature)."""
from collections import defaultdict

CANNOT_DETECT = ["undocumented assumptions (no mechanical signature)", "hidden coupling inside a product's own code (products are sovereign; only their declared contracts are read)"]


def _cycles(edges):
    graph = defaultdict(set)
    for e in edges:
        if e["type"] in ("REQUIRES", "EXTERNAL_REQUIRED"):
            graph[e["from"]].add(e["to"])
    found, state = [], {}

    def visit(node, path):
        state[node] = 1
        for nxt in graph.get(node, ()):
            if state.get(nxt) == 1:
                found.append(path[path.index(nxt):] + [nxt])
            elif state.get(nxt) is None:
                visit(nxt, path + [nxt])
        state[node] = 2
    for n in list(graph):
        if state.get(n) is None:
            visit(n, [n])
    return found


def scan(state):
    f = []
    edges = state["graph"]["edges"]
    asked = defaultdict(set)
    for e in edges:
        if e["type"] == "MAY_REQUEST":
            asked[e["to"]].add(e["from"])
    market = (state.get("market") or {}).get("capabilities") or {}
    for cid, m in sorted(market.items()):
        if m["top"] in ("ADMITTED", "AVAILABLE") and not asked.get(cid):
            f.append({"kind": "ORPHANED_CAPABILITY", "subject": cid, "evidence": "market %s; no MAY_REQUEST edge reaches it (state/graph.json)" % m["top"]})
    for e in edges:
        if e["type"] == "MAY_REQUEST" and market.get(e["to"], {}).get("top") == "BLOCKED":
            f.append({"kind": "MISSING_BRIDGE", "subject": "%s -> %s" % (e["from"], e["to"]), "evidence": "a request path to a BLOCKED capability (state/market.json)"})
    for sid, g in sorted(state["gates"].items()):
        if g.get("exported") and not g.get("schemaVersions"):
            f.append({"kind": "STALE_COMPATIBILITY_EVIDENCE", "subject": sid, "evidence": "exports capabilities but records no schema version (state/gates.json)"})
        if g.get("exported") and g.get("connectionState") == "NOT_CONFIGURED":
            f.append({"kind": "DEAD_INTERFACE", "subject": sid, "evidence": "%d exported capabilities never exercised: no connection (state/gates.json)" % len(g["exported"])})
    by_desc = defaultdict(list)
    for c in state["capabilities"]:
        if c.get("description"):
            by_desc[c["description"].strip().lower()].append((c.get("owner"), c["capabilityId"]))
    for desc, rows in by_desc.items():
        if len({o for o, _ in rows}) > 1:
            f.append({"kind": "POSSIBLE_DUPLICATION", "subject": ", ".join(sorted(i for _, i in rows)), "evidence": "identical description across owners: %r (state/capabilities.json)" % desc[:80]})
    for sid, s in sorted(state["systems"].items()):
        for c in s["candidates"]:
            if not c.get("artifactSha256"):
                f.append({"kind": "MISSING_PROVENANCE", "subject": "%s %s" % (sid, c.get("candidateId")), "evidence": "candidate without an artifact checksum (state/registry.json)"})
        if not s.get("role") or not s.get("roleSource"):
            f.append({"kind": "AUTHORITY_AMBIGUITY", "subject": sid, "evidence": "no Founder-stated role or role source (state/registry.json)"})
    for c in state["capabilities"]:
        if not c.get("authorityCeiling"):
            f.append({"kind": "AUTHORITY_AMBIGUITY", "subject": c["capabilityId"], "evidence": "no authority ceiling (state/capabilities.json)"})
    for cyc in _cycles(edges):
        f.append({"kind": "DEPENDENCY_CYCLE", "subject": " -> ".join(cyc), "evidence": "REQUIRES/EXTERNAL_REQUIRED edges form a cycle (state/graph.json)"})
    return {"findings": f, "counts": dict(sorted(((k, sum(1 for x in f if x["kind"] == k)) for k in {x["kind"] for x in f}))),
            "cannotDetect": CANNOT_DETECT, "note": "findings only; the radar changes nothing"}

"""BLAST RADIUS 2.0 (COLLECTION-X §016). Before a change: which tests become relevant, which evidence stops describing
the code, which claims and products are touched, which are not. Built from what the repository already records -- the
planted-fault registry (each fault names its file and its owning test), the claims catalogue and the connection
evidence. A path no rule covers is UNKNOWN, never 'no effect'; nothing is predicted beyond the evidence."""
import os
import re
import sys

CODE = ("empire/", "scripts/", "vendor/", "tests/")
CAMPAIGN_EVIDENCE = ("evidence/FINAL-CAMPAIGN-EVIDENCE.json", "evidence/CANDIDATE-2-CAMPAIGN-EVIDENCE.json", "evidence/CANDIDATE-3-CAMPAIGN-EVIDENCE.json",
                     "evidence/CANDIDATE-4-CAMPAIGN-EVIDENCE.json", "evidence/CLEANROOM-EVIDENCE.json", "evidence/CANDIDATE-2-CLEANROOM-EVIDENCE.json",
                     "evidence/CANDIDATE-3-CLEANROOM-EVIDENCE.json")


def _mutants(root):
    p = os.path.join(root, "scripts")
    if p not in sys.path:
        sys.path.insert(0, p)
    import mutation
    return mutation.MUTANTS


def blast(root, state, changed):
    tests, products, claims, unknown, stale = set(), set(), set(), [], []
    all_products = sorted(state["systems"])
    for path in changed:
        hit = False
        if path.startswith(CODE):
            hit = True
            tests |= {m[4] for m in _mutants(root) if m[1] == path}
            mod = os.path.splitext(os.path.basename(path))[0]
            tdir = os.path.join(root, "tests")
            for t in sorted(os.listdir(tdir)):
                if t.startswith("test_") and t.endswith(".py"):
                    with open(os.path.join(tdir, t)) as f:
                        if re.search(r"\b(empire\.%s|import %s\b|, %s\b|%s as )" % (mod, mod, mod, mod), f.read()):
                            tests.add("tests." + t[:-3])
            stale += [e for e in CAMPAIGN_EVIDENCE if os.path.exists(os.path.join(root, e))]
            products.add("ALL (derivation or transport code)")
        m = re.match(r"^data/connections/([A-Z_]+)\.json$", path)
        if m:
            hit = True
            products.add(m.group(1))
            claims.add("connection:" + m.group(1))
            tests |= {"tests.test_connections", "tests.test_census"}
        if path.startswith(("data/seed/", "data/intake/", "data/founder/", "data/slots/")):
            hit = True
            products.add("UNKNOWN (this data can change any product: rebuild the state and compare)")
            tests.add("ALL (the derived state changes)")
        if not hit:
            unknown.append(path)
    definite = sorted(p for p in products if p in all_products)
    open_ended = any(not p.startswith(tuple(all_products)) or p not in all_products for p in products if p not in all_products)
    return {"changed": list(changed), "tests": sorted(tests), "evidenceThatStopsDescribingTheCode": sorted(set(stale)),
            "claims": sorted(claims), "products": sorted(products),
            "unaffected": [] if open_ended else [p for p in all_products if p not in definite],
            "unknownPaths": unknown, "note": "derived from the planted-fault registry, the claims and the connection evidence; UNKNOWN is never 'no effect'"}

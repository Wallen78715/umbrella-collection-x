"""MISSING-ARTIFACT SLOTS (FINAL MASSIVE INTEGRATION §013). Every genuinely missing artefact has a first-class slot:
what it is, who must supply it, how it is validated, what it blocks, what still works without it and how it is
inserted. A slot's STATUS is derived here from committed evidence -- never written by hand. A development key never
fills the production-key slot; a review by the builder never fills the independent-review slot."""
import json
import os
import sys

REQUIRED = ("id", "artifact", "expectedType", "provenance", "validation", "blocks", "usableWithout", "insertion", "evidence")
BUILDERS = ("umbrella-empire-builder", "umbrella-builder", "claude")
WORDS = {"SATISFIED": "supplied and validated", "MISSING": "not supplied", "WAITING_ON_PRODUCT_WRITER": "waiting on the product's own writer",
         "FOUNDER_ACTION_PENDING": "only the Founder can supply this", "EXTERNAL_PENDING": "waiting on someone outside the programme",
         "VERIFICATION_LIMITATION": "not verified -- no execution evidence", "PRESENT_NOT_TAKEN_IN": "a copy exists but has not been through intake"}


def _read(root, rel):
    p = os.path.join(root, rel)
    if not os.path.isfile(p):
        return None
    with open(p) as f:
        return json.load(f)


def _status(slot, st, root):
    ev = slot["evidence"]
    k = ev["kind"]
    if k == "production-key":
        if not os.path.isfile(os.path.join(root, ev["path"])):
            return "FOUNDER_ACTION_PENDING"
        v = os.path.join(root, "vendor", "umbrella_track2")
        if v not in sys.path:
            sys.path.insert(0, v)
        from umbrella import founder_keys as FK
        try:
            return "SATISFIED" if FK.load(os.path.join(root, ev["path"]), mode="production")["status"] == "CONFIGURED" else "FOUNDER_ACTION_PENDING"
        except Exception:                                                       # a malformed registry never fills the slot
            return "FOUNDER_ACTION_PENDING"
    if k == "independent-review":
        r = _read(root, ev["path"])
        ok = bool(r and r.get("reviewer") and r.get("independentOfBuilder") is True and r.get("reportSha256")
                  and not any(b in str(r["reviewer"]).lower() for b in BUILDERS))
        return "SATISFIED" if ok else "EXTERNAL_PENDING"
    if k == "connection":
        s = st["systems"].get(ev["system"]) or {}
        return "SATISFIED" if s.get("connectionState") == "CONNECTED" else "MISSING"
    if k == "reproduction":
        r = st.get("reproductions", {}).get(ev["key"]) or {}
        return "SATISFIED" if r.get("result") == "GREEN" else "WAITING_ON_PRODUCT_WRITER"
    if k == "missing-queue":
        item = next((x for x in st["missingQueue"] if str(x.get("system", "")).startswith(ev["item"] + " ")), None)
        return "MISSING" if item is None or item.get("status") == "MISSING" else "SATISFIED"
    if k == "port":
        r = _read(root, ev["path"])
        return "SATISFIED" if r and r.get("artifactSha256") and r.get("identity") else "WAITING_ON_PRODUCT_WRITER"
    if k == "portability":
        oks = [(_read(root, "data/portability/%s.json" % o) or {}) for o in ev["systems"]]
        return "SATISFIED" if all(r.get("ran", 0) > 0 and r.get("result") == "GREEN" for r in oks) else "VERIFICATION_LIMITATION"
    if k == "external":
        d = os.path.join(root, ev["path"])
        return "SATISFIED" if os.path.isdir(d) and any(n.endswith(".json") for n in os.listdir(d)) else "EXTERNAL_PENDING"
    if k == "keys":
        d = os.path.join(root, ev["path"])
        return "SATISFIED" if os.path.isdir(d) and any(n.endswith(".json") for n in os.listdir(d)) else "WAITING_ON_PRODUCT_WRITER"
    if k == "canonical-line":
        d = os.path.join(root, "data", "intake", "facts")
        text = ""
        for name in (sorted(os.listdir(d)) if os.path.isdir(d) else []):
            if name.endswith(".json"):
                with open(os.path.join(d, name)) as f:                        # closed every time (the Empire's leak law)
                    text += f.read()
        return "SATISFIED" if all(a in text for a in ev["anchors"]) else "MISSING"
    return "UNKNOWN"


def derive(st, root):
    defs = _read(root, "data/slots/SLOTS.json") or {"slots": []}
    out = []
    for s in defs["slots"]:
        status = _status(s, st, root)
        out.append(dict(s, status=status, wording="%s: %s" % (s["artifact"], WORDS.get(status, "unknown"))))
    return out

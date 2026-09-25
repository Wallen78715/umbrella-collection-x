# Reusable primitives and who should own them (directive §054, §055)

Track-1 analysis, not a Founder ruling. Evidence is what was observed in the supplied artifacts; nothing is centralised
by this document.

| Primitive | Seen in | Owner | Why |
|---|---|---|---|
| Truth / epistemic labels | MIND (9 truth classes, every result labelled), Captain (per-capability LOCAL REAL / NOT CONNECTED …), Track-2 `federation/truth.py` (reported), Track 1 `empire/truth.py` | **Shared contract** | Each system keeps its native labels; the Empire needs one boundary mapping and one no-strengthening rule. Centralising the native vocabularies would erase meaning MIND and Captain rely on. |
| Authority ceiling / Founder statements | MIND (decisions need a founder statement type), Captain (`AuthorityModel`), Track 1 decision register | **Product** for its own state; **Empire** for cross-system acts | A product decides what may change inside it. Only cross-system writes need an Empire-level Founder decision record. |
| Identity guard (commit + tree + artifact) | MIND freeze tags, Umbrella `materialize.py` pins, Track 1 `identity.py` | **Shared contract** | Every consumer must refuse name-only identity the same way. |
| Passport + non-mutating health call | MIND (`MIND_BRAIN_PASSPORT.json`, `doctor()`), Captain (`status()`) | **Product** ships it; **Empire** probes it (`empire/probe_common.py`) | The product is the only authority on what it claims; the Empire only checks behaviour against the claim. |
| Hash-chained audit ledger | MIND and Captain (`captain_mind.audit.AuditLedger`, verified by both probes) | **Product** (already shared inside the MIND repository) | Ledgers hold product-private events; a central ledger would become the surveillance store §056 forbids. The Empire records only probe results. |
| Registry of systems | Track-2 `portfolio/registry.py` (reported), Track 1 `census.py` | **UMBRELLA** (one of the two, decided at convergence) | Duplicate by design across tracks; §064 says evidence decides, not either author. |
| Incident register with owning regression | MIND finding registers, Track 1 `fabric.detect_incidents` | **Each owner** for its own; **Empire** for cross-system incidents | A MIND defect is adjudicated by MIND's review, never repaired by Track 1. |
| Recovery package | MIND bundle (independent), Captain (inside MIND's bundle: **not independent**) | **Product** | §083: UMBRELLA must never be the only way to restore a product. Captain needs its own bundle (incident SOVEREIGNTY_DEPENDENCY). |
| Signed cross-product claims | Track 1 `universe.py` (simulated) | **Shared contract**; keys owned by each issuing product | The verifier belongs to the consumer, the key to the issuer, the format to the contract. No central key holder. |
| Resource hygiene in test runners | MIND (regex guard with a gap), Track 1 (FAIL-003) | **Nowhere central** | Each repository runs its own battery; the finding is shared as advice, not as code. |

# Recovery — what an archive restores, and what it deliberately does not (§023)

| class | from the archive? | proof |
|---|---|---|
| CODE | yes: the bundle rebuilds the exact commit and tree | evidence/CLEANROOM-EVIDENCE.json |
| CONFIGURATION | yes, as committed records (data/seed, data/founder, data/slots, data/keys) | the battery re-derives the state from them |
| DATA | Umbrella keeps evidence and derived state, not product data | DERIVED STATE MATCHES on every battery run |
| EVIDENCE | yes; tampering is detected (drift in ten derived files) | CLEANROOM-EVIDENCE tamper proofs |
| IDENTITY / AUTHORITY | **no, by design**: the writer-session binding does not travel; a new writer needs a Founder ruling; the production key is never in the archive; a recorded connection is historical until re-verified | the binding is absent in a clean clone |

To resume writing: the Founder designates a writer (a ruling), the writer mints a new session token and installs the
pre-commit binding (see data/integrity/INTEGRITY_EVENT-5.json), then runs the battery before any change.

# COMMANDER VAULT — roles modelled, NONE chosen (COLLECTION-X §024)

The Founder question Q-CV-ROLE is open. Implementation stays BLOCKED until it is answered. This document models the roles the
delivered artefacts (commander-vault-ui CV-01 and v1.1, in the Captain Mind V1 package) could play, so the decision can be
taken with the consequences visible.

| possible role | authority consequence | security consequence | dependencies | overlaps | risk |
|---|---|---|---|---|---|
| A. Founder's command console (a UI over Captain and the Empire) | none of its own; it presents | must never hold keys or payloads; every action is a request through the transport | Captain Mind, the Empire transport | the cockpit, the Captain interface | becomes a hidden authority if it can trigger writes |
| B. Key or secret custody ("vault") | would hold Founder authority material | the highest-value target in the Collection; conflicts with the WHITEBOXX trust-bridge design (keys on a device, not in software) | WHITEBOXX for hardware backing | SLOT-PRODUCTION-FOUNDER-KEY, WHITEBOXX | a software vault is a single point of compromise |
| C. Evidence / archive vault | none; stores | append-only, hash-chained, no payloads | the black box, the time machine | duplicates both | two memories that can disagree |
| D. HQ operations product (Lion Empire HQ) | a product like the others: own state only | its own gate and passport | admission, its own bundle | LION_EMPIRE_HQ (already a declared system) | duplicated product identity |

What stays true under every role: it enters through intake with a Founder-stated role (seed), it gets an Edge Gate, its
capabilities start DECLARED, and nothing it does is delivered as a write.

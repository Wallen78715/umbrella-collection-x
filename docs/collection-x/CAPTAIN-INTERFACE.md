# CAPTAIN MIND AS THE HUMAN-FACING SURFACE — investigation (COLLECTION-X §023)

Captain Mind may EXPLAIN. It must not acquire authority because it speaks naturally.

## The rule that makes that mechanical
Captain presents answers the Empire already derived (status model, knowledge layer, command center); it never adds a fact.
Every sentence it presents carries the claim id it comes from, and the knowledge layer's epistemic state travels with it
(BUILDER_VERIFIED, WAS_TRUE_NOW_STALE, UNVERIFIED, ...). A sentence without a claim id is not presentable.

## What the machine shows today
COMMUNICATION_ONLY on all 18 capabilities; 1 exported capability (`captain_mind.status`); the only CONNECTED system (local,
read-only, substitute bundle); the most connected requester (7 MAY_REQUEST paths). The universe module's
`captain_presentation` already limits Captain to fixed phrases.

## Attacks (tests exist or are specified)
- provenance: a presentation without a claim id is refused — specified; test when the presentation surface is built
- secret handling: Captain never sees payloads (the black box hashes them; tests/test_reveal_secret.py) — exists
- audience restriction: child-facing audiences get only claims their gate permits (CHILD_DATA rule) — exists at the gate
- stale connection evidence: Captain must present `verifiedAt` and the freshness state — the knowledge layer supplies it
- hallucinated capabilities: Captain may name only market rungs (`state/market.json`) — the passport validator refuses more
- indirect authority escalation: Captain's 7 request paths deliver READ only; the transport never delivers a WRITE (R01)

## Not built
The presentation surface itself. It becomes buildable when a Captain candidate exposes a text surface through its gate; the
rule above is the contract it must meet.

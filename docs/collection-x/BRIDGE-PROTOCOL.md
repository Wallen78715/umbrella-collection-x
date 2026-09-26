# UNIVERSAL BRIDGE PROTOCOL — what the transport actually carries (COLLECTION-X §007)

Transport stays separate from intelligence: a bridge message carries identity, purpose and evidence references; it never
invents an answer. Everything below is implemented in `empire/transport.py` and tested; a test checks that every refusal
code named here exists in the code.

## The message
`wrapper = {request, signer, signature}` — Ed25519 over the canonical request.
`request = {requester.systemId, capability, nonce, apiVersion, dataClasses, issuedAt, expiresAt, payload?, founderDecisionId?, timeoutMs?}`
- sender identity: `signer` must hold a registered key AND be `requester.systemId`
- purpose and correlation: `nonce` (unique, replay-checked across restarts); in a mission also the step's `question`
- authority: `founderDecisionId` (a WRITE needs a CURRENT decision from the committed register — and is never delivered)
- provenance: every attempt is a black-box record (`signer`, `claimedRequester`, `capability`, `nonce`, decision, reasons)
- evidence references: a presentation carries `[claim | epistemic | freshness]` tags (the presentation contract)
- freshness: signed `issuedAt`/`expiresAt` (≤ 300 s, 30 s skew); a connection older than 24 h is `CONNECTION_STALE`

## Responses
`RESULT` · `REFUSED` (with reason codes) · `UNAVAILABLE` · `UNKNOWN` · `TIMEOUT_OUTCOME_UNKNOWN` (the peer may still act) · `SHADOWED`

## Refusal codes (the transport's own)
REQUESTER_UNAUTHENTICATED, UNKNOWN_SIGNER, BAD_SIGNATURE, SIGNER_IS_NOT_THE_REQUESTER, MALFORMED_REQUEST, REQUEST_TOO_LARGE,
DATA_CLASSES_UNDECLARED, UNKNOWN_DATA_CLASS, UNSIGNED_FRESHNESS, FUTURE_REQUEST, EXPIRED_REQUEST, BAD_WINDOW, REPLAY_ACROSS_RESTARTS, NO_DURABLE_REPLAY_LOG,
CONNECTION_STALE, CONNECTION_UNEVIDENCED, SAFE_MODE, SENDER_QUARANTINED, WRITE_REQUIRES_FOUNDER_DECISION, CAPABILITY_NOT_EXPORTED,
CHILD_DATA_NOT_PERMITTED

## What a bridge may never do
invent an answer, deliver a write, strengthen an epistemic state, or count a simulation as evidence.

# WHITEBOXX TRUST BRIDGE — SPECIFICATION ONLY (COLLECTION-X §022)

Status: **SPECIFICATION ONLY.** WHITEBOXX is NOT admitted (its own gate cannot be reproduced from its bundle) and nothing here
is implemented, connected or tested against a real device. Nothing below grants WHITEBOXX authority.

## What it would provide (and what it would not)
- **Signing** of a digest the Founder is confirming — never of arbitrary payloads. Input: a canonical digest (32 bytes) of a
  Founder decision packet. Output: a signature bound to that digest and to a physical confirmation event.
- **Confirmation** — a signature exists only if a physical presence step happened on the device (button, touch, or similar).
- **Provenance** — every signature carries the device identity, a monotonic counter and the confirmation event id.
- **Key isolation** — private keys never leave the device; the Empire holds only the device's public key (a slot, like
  SLOT-PRODUCTION-FOUNDER-KEY). Losing the device means re-keying, not recovery.
- **NOT a wallet, NOT a root:** it cannot initiate anything, hold value, or sign what it did not display; it confirms
  decisions already recorded in the Founder's register (action ids), and the transport's rule that writes are never
  delivered is unchanged by any signature.

## Interface (future capability of the WHITEBOXX gate)
`whiteboxx.confirm(digest, decisionId) -> {signature, deviceId, counter, eventId} | REFUSED | UNKNOWN`
The gate exports it READ-kind (it changes nothing in the Empire); the Empire verifies the signature against the device slot,
records the confirmation in the black box, and only then treats the decision as confirmed.

## Attacks the implementation must survive before admission
replayed signature (counter), signature over a different digest, a device with an unregistered key, a confirmation without
presence, a stale device key, and an attempt to sign a payload instead of a decision digest.

## Precondition
an approved WHITEBOXX candidate whose gate reproduces from its bundle (data/intake/WHITEBOXX-REPRODUCTION-FINDING.json).

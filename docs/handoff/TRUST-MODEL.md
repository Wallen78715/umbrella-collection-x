# Trust boundaries and the tests that hold them (§018)

| boundary | rule | tests / planted faults |
|---|---|---|
| requester -> transport | an unsigned request is refused; a signer needs a registered key and must BE the stated sender; FOUNDER only via the production key | tests/test_transport.py tr05; A01, A02 |
| transport -> Edge Gate | the gate decides first; a refusal never reaches the kernel; a contract is never a delivery | tr01, tr02; T01, T02, M14 |
| gate -> kernel | the kernel's grants are compiled from the gates' READ exports only; both give the same answer | tr03; T03 |
| Founder decisions | read only from the committed register, never from a caller or a request | tr06; A03 |
| connection evidence | CONNECTED only from an answered request at the admitted identity, filed under its own system; unreadable evidence is a visible blocker | tests/test_connections.py, tests/test_attacks.py; C01-C03, A04, A05 |
| replay and concurrency | a signed request is delivered once, however many copies arrive at once | tr04, at04; the kernel's replay batteries |
| slots | a DEV key never fills the production-key slot; the builder is never its own independent reviewer; a port needs artifact bytes and identity | tests/test_slots.py; S01-S05 |
| Founder-facing words | connected is not adapter-present; decided is not complete; review-ready is not reviewed | tests/test_twins.py; W01-W04 |
| the writer | one session token minted after a fork; commits without it are refused | data/integrity/INTEGRITY_EVENT-5.json |
| data classes (H1) | every request declares its data classes; absence is refused, never read as 'no child data' | tests/test_hardening.py hd01; H01 |
| signed lifetime and replay across restarts (H2) | signed issuedAt/expiresAt; a durable, file-locked replay log; no log, no delivery; one clock per delivery | hd02, hd03, hd05; H02, H03, H06 |
| connection freshness (H3) | a connection older than 24 h or without a verified time delivers nothing until re-verified | hd04; H04, H05 |
| request shape (H4) | every signed-request field is type- and size-checked before anything reads it; malformed means refused, never a crash | tests/test_hardening2.py hx01; X01 |
| data-class vocabulary (H5) | the Edge Gate refuses any class outside the privacy classes the gates declare (a misspelling is not 'no such data') | hx02; X02 |
| request size (H6) | above 64 KiB refused before any signature work | hx03; X03 |
| replay-log growth (H7) | compacted atomically under the file lock; live keys always kept | hx04; X04 |
Out of scope and stated as such: a signer can still DECLARE data classes falsely (it is then accountable for a signed statement); only Linux was executed.

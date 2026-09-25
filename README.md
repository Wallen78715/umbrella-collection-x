# UMBRELLA EMPIRE — Track 1

Portfolio federation for Lion Brand Studios, built by the collection account under the Track-1 directive.
**Builder-tested only. Not independently reviewed. No two systems are connected.**

## Restore and verify (needs only Python 3.12 and git)

```sh
git clone umbrella-empire-track1.bundle empire && cd empire
git checkout track1-empire-01-candidate-19
python3 scripts/battery.py --strict      # expect: Ran N tests / OK, DERIVED STATE MATCHES, TRACK-1 BATTERY: GREEN
python3 scripts/mutation.py              # (run in slices of ids if a command is time-limited)
python3 scripts/sweep.py empire/edgegate.py   # systematic sweep of one module; resumable (--embedded NAME for child scripts)
python3 scripts/sweep_js.py                    # mutation sweep of the cockpit's JavaScript search (needs node)
python3 scripts/commit.py -m MSG FILES...      # commits only named or derived files (INTEGRITY_EVENT-2)
# expect: MUTATION: 103/103 KILLED
```

Re-running intake or the live MIND probe needs the original uploads:
`python3 scripts/intake_uploads.py --uploads DIR --reproduce` and `python3 scripts/probe_live.py --uploads DIR`; Track-2 suite verification: `python3 scripts/verify_track2.py --uploads DIR`.
Everything else is derived from the committed evidence in `data/`, so the repository restores without this chat.

## Layout

| Path | What it is |
|---|---|
| `data/intake/` | Machine evidence: one record per upload, reproduction results, facts read from bundles (with bundle sha, ref, path) |
| `data/seed/` | Which evidence belongs to which system; Founder-stated roles; builder observations |
| `data/founder/` | Founder ruling register (exact wording) and decision register (empty: nothing authorised) |
| `data/capabilities/` | Dated capability probes: what an admitted system DID on synthetic input (never admission evidence) |
| `data/probes/` | Dated read-only live probes of MIND and Captain Mind (a probe is a moment, not a connection) |
| `founder-kit/` | `prepare_upload.py` (checksums, verified splitting) and how to make checksum files without Python |
| `data/rehearsal/` | SIMULATED Master Archive rehearsal (R1-R3), capacity, hardening (H1-H14) and the systematic mutation sweep |
| `data/lab/` | UMBRELLA-X Lab: experiments with truth cards, serendipity, failures, opportunities |
| `empire/` | intake, identity, lock, reproduce, census, edgegate, fabric (graph/incidents/timeline), journeys, universe, state, cockpit |
| `docs/OWNERSHIP.md` | Reusable primitives and their owners (§054/§055), Track-1 analysis |
| `state/`, `docs/`, `cockpit/` | Derived. Never edited by hand; `scripts/build_state.py --check` fails on drift |

## Lineage (directive §005)

This is a fresh repository. `UMBRELLA-BUNDLE` (umbrella-universal-01 @ cadab70) is the original builder's line and is
read here as a frozen Track-2 intake only; nothing from it is copied. See `state/track2-intake.json` for the overlap
map. Ruling FR-T1-010 records why, and how to reverse it.

# How to verify the canonical candidate (no access to the builder needed)

1. `git clone umbrella-empire-canonical.bundle umbrella && cd umbrella && git checkout umbrella-canonical-integration-candidate-2`
2. Compare `git rev-parse HEAD` and `git rev-parse 'HEAD^{tree}'` with CANDIDATE-IDENTITY.json. Stop on any difference.
3. `python3 scripts/battery.py --strict` — expect `TRACK-1 BATTERY: GREEN` and `DERIVED STATE MATCHES the evidence` (436 tests).
4. `python3 scripts/mutation.py` — expect `MUTATION: 146/146 KILLED`.
5. `python3 scripts/reachability.py --json reach.json` — expect `REACHABILITY: 146/146 REACHED`.
Needs git, Python 3.12 and the Python package `cryptography`. No network. Verified on Linux only.
Where a command-time limit applies (this build ran under 300 s per command), pass mutant ids in groups: both scripts accept them.

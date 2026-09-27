# How blind is this package? Procedurally, not technically.

The candidate is a complete repository and carries its builder's records; removing them would change its identity.
**During your blind first pass, please do not open:** `evidence/`, `data/integrity/`, `data/intake/`, `docs/review/`,
the builder's list of planted faults `scripts/mutation.py`, and the commit messages (`git log`).

Phase 1 (blind): read CONTRACT.md, run `./reproduce.sh quick`, attack the claim, write your report.
Phase 2: run `./reproduce.sh full`, then ask for Package B and reconcile.

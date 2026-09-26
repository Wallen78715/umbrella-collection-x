# UMBRELLA CANONICAL INTEGRATION CANDIDATE — NEUTRAL CONTRACT FOR AN INDEPENDENT REVIEWER (PACKAGE A)

You are asked to **break** this, not to confirm it. One builder (Claude Opus 5.5) built and tested everything on one
machine. Builder testing is not independent assurance; your review would be the first.

## 1. The claim under review
> `umbrella-canonical-integration-candidate-3` derives every statement about a portfolio of sovereign systems from
> recorded evidence, lets a request travel between systems only through an Edge Gate whose contract permits it, a
> sender who can prove who it is and when it spoke, a request that declares what data it carries, and a transport that never reports a contract or an adapter as a delivery and never delivers a write; the
> Founder's decisions come only from the Founder's committed register; nothing unknown is presented as known; and the
> whole candidate can be rebuilt from its archive alone.

**Ceilings the builder already concedes:** the only local connection is a read-only one; independent review, the
Founder's production signing key and several product-side artefacts are absent, and the candidate says so itself;
performance and every test run come from one Linux machine.

## 2. What is under review
| component | identity |
|---|---|
| the candidate | tag `umbrella-canonical-integration-candidate-3`, tested code `87b7761` (see CANDIDATE-IDENTITY.json) |
| the Edge Gates, state, cockpit | `empire/` |
| the transport under the gates | `empire/transport.py`, the kernel in `vendor/umbrella_track2/` |
| status model and Founder questions | `empire/status_model.py`, `empire/journeys.py`, `empire/slots.py` |

## 3. Reproduce first
`./reproduce.sh quick` — checksums, identity, the battery three times. `./reproduce.sh full` — also the planted-fault
campaign and its reachability audit (long). The builder's numbers arrive in Package B after your first report.

## 4. What would refute the claim
A request delivered without a verifiable sender or against a gate's contract; a contract or an adapter reported as a
connection; a Founder decision taken from anywhere but the register; an answer that is stronger than its evidence; a
derived statement that does not follow from the committed evidence; a rebuild that is not the claimed commit and tree.

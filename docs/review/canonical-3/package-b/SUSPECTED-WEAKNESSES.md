# The builder's own suspected weaknesses (PACKAGE B — open only after your first report)

1. **No system holds a registered signing key yet**: requester authentication exists, but in practice only the builder's local connection check uses the transport.
2. **The Captain connection used a substitute bundle**: same commit and tree as the admitted candidate, different bytes than the anchored artefact.
3. **The writer-session binding is an unversioned git hook**: someone with shell access can remove it; collisions are loud, not impossible.
4. **Built on candidate-19, not the newer Empire line**: later Empire slices (authority protection among them) are absent and may matter.
5. **Every Foundation/Frontier tier is UNKNOWN**: the definitions live in the missing newer line.
6. **Data classes are declared by the requester**: omission is now refused, but a signer can still declare falsely; the gate cannot see content.
7. **The reachability sentinel covers only single-line dictionary entries**: other string-embedded code would stay UNREACHED.
8. **The planted faults and their owning tests share one author**: a shared blind spot survives both.
9. **The intake is still not additive**: it now fails closed on a partial upload set, but new artefacts need the complete set.
10. **Only Linux was executed**: macOS and Windows are unverified.
11. **CONNECTED is historical**: delivery now refuses a connection older than 24 h, but within that window it may already be gone.
12. **MIND authorizes no caller itself**: the safety of its write operations (reveal_secret among them) rests entirely on Umbrella's boundary having no write path.
14. **The replay log's location is the operator's choice**: a transport given no log refuses everything, and two logs mean two memories.
15. **Cross-process replay safety relies on POSIX file locks**: verified on Linux only.
13. **Hollywood Zero's census rows say ARTIFACT_MISSING** although its admitted artefact is present and passport-verified: the census cannot see the capabilities, so no connection point exists -- the census or the capability map may be wrong.

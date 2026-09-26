#!/bin/sh
# UMBRELLA CANONICAL CANDIDATE -- independent reproduction.   ./reproduce.sh quick|full [WORKDIR]
#   quick: checksums, identity (refuses a bundle that rebuilds anything else), the battery x3
#   full : also the planted-fault campaign and its reachability audit (long)
# Needs git, Python 3.12 and the Python package `cryptography`. No network.
set -e
MODE=${1:-quick}; HERE=$(cd "$(dirname "$0")" && pwd); W=${2:-$HERE/work}
TAG="umbrella-canonical-integration-candidate-1"
echo "== 1. inputs match their published checksums"
(cd "$HERE/inputs" && sha256sum -c ../SHA256SUMS)
echo "== 2. the candidate from its bundle, checked against CANDIDATE-IDENTITY.json"
rm -rf "$W"; mkdir -p "$W"
git clone -q "$HERE/inputs/umbrella-empire-canonical.bundle" "$W/repo"
cd "$W/repo"; git -c advice.detachedHead=false checkout -q "$TAG"
python3 - "$HERE/CANDIDATE-IDENTITY.json" "$(git rev-parse HEAD)" "$(git rev-parse 'HEAD^{tree}')" "$(git rev-parse HEAD~1)" <<'P'
import json, sys
d = json.load(open(sys.argv[1]))
if (d["commit"], d["tree"]) != (sys.argv[2], sys.argv[3]) or not sys.argv[4].startswith(d["testedCode"]):
    sys.exit("IDENTITY MISMATCH: this bundle does not rebuild the claimed candidate -- stop")
print("   tag -> %s tree %s, tested code %s: matches the identity file" % (sys.argv[2][:7], sys.argv[3][:7], sys.argv[4][:7]))
P
OTHER=$(git diff --name-only HEAD~1 HEAD | grep -v '^evidence/' || true)
[ -z "$OTHER" ] || { echo "the commit on top of the tested code changes more than evidence: $OTHER"; exit 1; }
echo "== 3. the battery in strict mode, three times"
for i in 1 2 3; do python3 scripts/battery.py --strict | tail -1; done
if [ "$MODE" = "full" ]; then
  echo "== 4. the planted-fault campaign"; python3 scripts/mutation.py | tail -1
  echo "== 5. reachability of every planted fault"; python3 scripts/reachability.py | tail -1
fi
echo "== done: keep your results; the builder's arrive in Package B after your first report"

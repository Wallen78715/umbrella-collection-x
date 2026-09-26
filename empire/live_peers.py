"""REAL SYSTEMS AS KERNEL PEERS (§006-§008), through the Empire's OWN read-only adapters. Each call restores the system
from a bundle at the ADMITTED pin (commit AND tree) in a disposable root and runs the adapter's read-only probe; the
answer is the adapter's judged record, never a paraphrase. A bundle whose bytes differ from the anchored artifact but
whose commit and tree match is a SUBSTITUTE and is labelled so on every answer."""
import hashlib
import os
import sys

_V = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor", "umbrella_track2")
if _V not in sys.path:
    sys.path.insert(0, _V)
from umbrella.core.peers import reply  # noqa: E402

from . import captain_live  # noqa: E402


def artifact_label(bundle, anchored_sha):
    with open(bundle, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    return ("ANCHORED %s" % sha[:16]) if sha == anchored_sha else ("SUBSTITUTE %s (same commit+tree; anchored %s not present)" % (sha[:16], (anchored_sha or "?")[:16]))


class CaptainStatusPeer:
    def __init__(self, bundle, pin, anchored_sha, timeout=300):
        self.bundle, self.pin, self.timeout = bundle, dict(pin), timeout
        self.artifact = artifact_label(bundle, anchored_sha)
        self.identity = {"systemId": "CAPTAIN_MIND", "role": "COMMUNICATOR", "displayName": "Captain Mind",
                         "artifact": "captain-mind@%s" % pin["commit"][:7], "adapter": "empire.captain_live",
                         "label": "REAL SYSTEM (read-only; restored per call) -- " + self.artifact, "maxSensitivity": "INTERNAL"}
        self.capabilities = {"captain_mind.status": self._status}
        self.last = None

    def _status(self, env, kernel):
        rec = captain_live.probe(self.bundle, self.pin, timeout=self.timeout)
        rec = rec[0] if isinstance(rec, tuple) else rec
        self.last = rec
        if rec.get("state") != "VERIFIED":
            return reply(env, "UNAVAILABLE", reason="CAPTAIN_PROBE_%s: %s" % (rec.get("state"), str(rec.get("why"))[:160]), degraded=True)
        out = reply(env, "RESULT", result={"probe": "VERIFIED", "laws": rec.get("laws"), "artifact": self.artifact},
                    truth="MODEL_OUTPUT")
        out["provenance"] = ["CAPTAIN_MIND via empire.captain_live (%s)" % self.artifact]
        return out

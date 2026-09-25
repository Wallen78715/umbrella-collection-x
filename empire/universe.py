"""SHARED-UNIVERSE CONTRACTS (§024-§030, §036). Maturity: X1_CONTRACT, exercised at X2_SIMULATED.

No Lion Beat, Lion Land, Lion Paws or Captain asset artifact has been supplied, so every product used in tests here
is a SIMULATED stand-in and every key is a test key. What is real is the contract: what may cross between products,
and what is refused.

    SHARED UNIVERSE != SHARED DATABASE   claims carry only whitelisted fields; raw progress never crosses.
    SHARED IDENTITY != SHARED PERMISSION a player is known to each product by a product-scoped pseudonym.
"""
import hashlib
import hmac
import json
import re

TRILOGY_WORLDS = ("TO_YORK", "THE_LAST_BEACH", "FROM_EARTH_TO_SPACE")
ACTIONS = ("STEP", "REACH", "TURN", "STOMP", "JUMP", "HOLD", "POINT", "PUSH", "PULL", "BOOST", "BRAKE", "ASCEND",
           "DESCEND", "ZERO_G_PUSH", "ZERO_G_ROTATE")
PAWS_PROTOCOL = "0.1"
CLAIM_FIELDS = {"claimVersion", "issuer", "subject", "world", "achievement", "nonce", "issuedAt"}
MYLION_ID = re.compile(r"^mylion:[0-9a-f]{32}$")
CAPTAIN_MARKS = ("captain", "commander")


class ContractRefused(Exception):
    def __init__(self, code, detail=""):
        super().__init__("%s: %s" % (code, detail))
        self.code = code


# ------------------------------------------------------------------------------------------------ identity
def product_pseudonym(product, person_secret):
    """The same human gets unrelated ids in different products; linking needs an explicit pairing grant."""
    return hashlib.sha256(("%s|%s" % (product, person_secret)).encode()).hexdigest()[:20]


def my_lion(lion_id, owner, origin, appearance, cosmetics=(), version=1, approved_cosmetics=None):
    if not MYLION_ID.match(lion_id or ""):
        raise ContractRefused("MYLION_ID_INVALID", lion_id)
    name = str(appearance.get("name", "")).lower()
    if any(m in name for m in CAPTAIN_MARKS) or appearance.get("isCaptain"):
        raise ContractRefused("CAPTAIN_COUNTERFEIT", "a My Lion may not present itself as Captain")
    unapproved = [c for c in cosmetics if approved_cosmetics is None or c not in approved_cosmetics]
    if unapproved:
        # With no approved catalog supplied, NO cosmetic is approved: CANON_REQUIRED, not silently allowed.
        raise ContractRefused("COSMETIC_NOT_APPROVED" if approved_cosmetics is not None else "CANON_REQUIRED",
                              ", ".join(unapproved))
    return {"id": lion_id, "owner": owner, "originatingProduct": origin, "appearance": dict(appearance),
            "cosmetics": list(cosmetics), "version": version, "portable": True}


def evolve_my_lion(lion, **changes):
    if "id" in changes or "originatingProduct" in changes or "owner" in changes:
        raise ContractRefused("MYLION_IMMUTABLE_FIELD", ",".join(changes))
    new = dict(lion, **changes)
    new["version"] = lion["version"] + 1
    return new


def captain_presentation(product, ref, canonical=None):
    """Any product showing Captain must reference the canonical Captain record by id AND version."""
    if canonical is None:
        raise ContractRefused("CANON_REQUIRED", "no canonical Captain asset registry has been supplied")
    if ref.get("captainId") != canonical["captainId"] or ref.get("version") != canonical["version"]:
        raise ContractRefused("CAPTAIN_COUNTERFEIT", "%s shows a Captain that is not the canonical one" % product)
    return {"product": product, "captainId": ref["captainId"], "version": ref["version"]}


# ------------------------------------------------------------------------------------------------ progression claims
def _mac(key, body):
    return hmac.new(key, json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()


def issue_claim(issuer, key, subject, world, achievement, nonce, issued_at):
    if world not in TRILOGY_WORLDS:
        raise ContractRefused("UNKNOWN_WORLD", world)
    body = {"claimVersion": 1, "issuer": issuer, "subject": subject, "world": world, "achievement": achievement,
            "nonce": nonce, "issuedAt": issued_at}
    return dict(body, mac=_mac(key, body))


class ClaimVerifier:
    """A consuming product's side. It trusts named issuers for named achievements only, and nothing else."""

    def __init__(self, consumer, issuer_keys, policy, pairings):
        self.consumer, self.keys, self.policy, self.pairings = consumer, issuer_keys, policy, pairings
        self.seen = set()

    def verify(self, claim):
        if not isinstance(claim, dict) or not all(isinstance(claim.get(k), (str, int)) and not isinstance(claim.get(k), bool)
                                                  for k in CLAIM_FIELDS | {"mac"}):
            raise ContractRefused("MALFORMED_CLAIM", "a claim is an object of text/number fields")      # hardening H8
        extra = set(claim) - CLAIM_FIELDS - {"mac"}
        if extra:
            raise ContractRefused("SHARED_DATABASE_FORBIDDEN", "claim carries non-contract fields %s" % sorted(extra))
        body = {k: claim.get(k) for k in CLAIM_FIELDS}
        key = self.keys.get(claim.get("issuer"))
        if key is None:
            raise ContractRefused("UNKNOWN_ISSUER", str(claim.get("issuer")))
        if not hmac.compare_digest(_mac(key, body), str(claim.get("mac", ""))):
            raise ContractRefused("FORGED_CLAIM", "mac does not verify")
        if claim["world"] not in TRILOGY_WORLDS:
            raise ContractRefused("UNKNOWN_WORLD", claim["world"])
        if (claim["issuer"], claim["nonce"]) in self.seen:
            raise ContractRefused("REPLAY", claim["nonce"])
        if claim["achievement"] not in self.policy.get(claim["issuer"], {}):
            raise ContractRefused("NOT_ACCEPTED_BY_POLICY", claim["achievement"])
        local = self.pairings.get((claim["issuer"], claim["subject"]))
        if local is None:
            raise ContractRefused("NO_PAIRING", "the player has not linked these products")
        self.seen.add((claim["issuer"], claim["nonce"]))
        return {"consumer": self.consumer, "localPlayer": local, "unlock": self.policy[claim["issuer"]][claim["achievement"]],
                "state": "VERIFIED_CLAIM", "from": claim["issuer"]}


# ------------------------------------------------------------------------------------------------ Paws actions
def paws_event(device_id, action, protocol=PAWS_PROTOCOL, calibrated=True, safety="OK", intensity=None):
    if protocol != PAWS_PROTOCOL:
        raise ContractRefused("PROTOCOL_MISMATCH", protocol)
    if action not in ACTIONS:
        raise ContractRefused("UNKNOWN_ACTION", action)
    if safety != "OK":
        raise ContractRefused("DEVICE_UNSAFE", safety)
    return {"device": device_id, "action": action, "protocol": protocol, "calibrated": calibrated,
            "intensity": intensity, "sensing": "SIMULATED"}


def interpret(game_map, event):
    """Each game maps actions its own way; an action a game does not use is IGNORED, never an error, and an
    uncalibrated device never produces a scored move."""
    if not event["calibrated"]:
        return {"result": "NOT_SCORED", "why": "device not calibrated"}
    move = game_map.get(event["action"])
    return {"result": "IGNORED"} if move is None else {"result": "MOVE", "move": move, "sensing": event["sensing"]}

"""SIMULATED products and TEST keys only: no Lion Beat, Lion Land, Paws or Captain asset artifact exists in Track 1."""
import unittest

from empire.universe import (ContractRefused, issue_claim, ClaimVerifier, product_pseudonym, my_lion, evolve_my_lion,
                             captain_presentation, paws_event, interpret, ACTIONS, TRILOGY_WORLDS)

LAND_KEY, EVIL_KEY = b"SIMULATED-lion-land-test-key", b"attacker"
LAND = "LION_LAND(sim)"
PLAYER_LAND = product_pseudonym("LION_LAND", "person-1")
PLAYER_BEAT = product_pseudonym("LION_BEAT", "person-1")
POLICY = {LAND: {"found_the_last_beach_lighthouse": "mission:beach-night-dance"}}


def verifier(pairings=None):
    return ClaimVerifier("LION_BEAT(sim)", {LAND: LAND_KEY}, POLICY,
                         {(LAND, PLAYER_LAND): PLAYER_BEAT} if pairings is None else pairings)


def claim(**kw):
    a = dict(issuer=LAND, key=LAND_KEY, subject=PLAYER_LAND, world="THE_LAST_BEACH",
             achievement="found_the_last_beach_lighthouse", nonce="n-1", issued_at="2026-09-25T10:00:00Z")
    a.update(kw)
    return issue_claim(a["issuer"], a["key"], a["subject"], a["world"], a["achievement"], a["nonce"], a["issued_at"])


class ProgressionTests(unittest.TestCase):
    def refused(self, code, fn, *a):
        with self.assertRaises(ContractRefused) as cm:
            fn(*a)
        self.assertEqual(cm.exception.code, code)

    def test_cross_game_unlock_journey(self):
        out = verifier().verify(claim())
        self.assertEqual((out["unlock"], out["localPlayer"], out["state"]),
                         ("mission:beach-night-dance", PLAYER_BEAT, "VERIFIED_CLAIM"))

    def test_same_person_has_unrelated_ids_per_product(self):
        self.assertNotEqual(PLAYER_LAND, PLAYER_BEAT)

    def test_forged_claim(self):
        self.refused("FORGED_CLAIM", verifier().verify, claim(key=EVIL_KEY))
        c = claim()
        c["achievement"] = "something_bigger"
        self.refused("FORGED_CLAIM", verifier().verify, c)

    def test_replay(self):
        v = verifier()
        v.verify(claim())
        self.refused("REPLAY", v.verify, claim())

    def test_unknown_issuer(self):
        self.refused("UNKNOWN_ISSUER", verifier().verify, claim(issuer="COUNTERFEIT_LAND"))

    def test_raw_progress_never_crosses(self):
        c = claim()
        c["progressDb"] = {"xp": 9000, "inventory": ["everything"]}
        self.refused("SHARED_DATABASE_FORBIDDEN", verifier().verify, c)

    def test_unpaired_player(self):
        self.refused("NO_PAIRING", verifier(pairings={}).verify, claim())

    def test_policy_limits_what_is_accepted(self):
        self.refused("NOT_ACCEPTED_BY_POLICY", verifier().verify, claim(achievement="beat_the_whole_game"))

    def test_unknown_world(self):
        with self.assertRaises(ContractRefused):
            claim(world="NARNIA")
        self.assertEqual(TRILOGY_WORLDS, ("TO_YORK", "THE_LAST_BEACH", "FROM_EARTH_TO_SPACE"))

    def test_well_shaped_claims_with_wrong_field_types_are_malformed(self):
        for field, value in (("nonce", ["n"]), ("claimVersion", True), ("issuedAt", None), ("mac", {"x": 1}),
                             ("subject", 1.5)):
            c = claim()
            c[field] = value
            self.refused("MALFORMED_CLAIM", verifier().verify, c)

    def test_disconnect_reconnect_leaves_no_residue(self):
        v = verifier()
        v.verify(claim(nonce="a"))
        # disconnect: the consumer drops the pairing; the next claim is refused
        v.pairings = {}
        self.refused("NO_PAIRING", v.verify, claim(nonce="b"))
        # reconnect with a fresh verifier: only contract state exists, nothing carried from the old session
        v2 = verifier()
        self.assertEqual(v2.verify(claim(nonce="b"))["unlock"], "mission:beach-night-dance")


class IdentityContractTests(unittest.TestCase):
    LION = "mylion:" + "ab" * 16

    def test_my_lion_cannot_be_captain(self):
        for app in ({"name": "Captain Roar"}, {"name": "commander"}, {"name": "Leo", "isCaptain": True}):
            with self.assertRaises(ContractRefused) as cm:
                my_lion(self.LION, "p", "LION_BEAT", app)
            self.assertEqual(cm.exception.code, "CAPTAIN_COUNTERFEIT")

    def test_immutable_fields_and_versioning(self):
        lion = my_lion(self.LION, "p", "LION_BEAT", {"name": "Leo", "mane": "gold"})
        new = evolve_my_lion(lion, appearance={"name": "Leo", "mane": "red"})
        self.assertEqual((new["version"], new["id"]), (2, lion["id"]))
        for field in ("id", "owner", "originatingProduct"):
            with self.assertRaises(ContractRefused):
                evolve_my_lion(lion, **{field: "x"})

    def test_cosmetics_need_canon(self):
        with self.assertRaises(ContractRefused) as cm:
            my_lion(self.LION, "p", "LION_BEAT", {"name": "Leo"}, cosmetics=["crown"])
        self.assertEqual(cm.exception.code, "CANON_REQUIRED")
        with self.assertRaises(ContractRefused) as cm:
            my_lion(self.LION, "p", "LION_BEAT", {"name": "Leo"}, cosmetics=["crown"], approved_cosmetics={"hat"})
        self.assertEqual(cm.exception.code, "COSMETIC_NOT_APPROVED")
        self.assertEqual(my_lion(self.LION, "p", "X", {"name": "Leo"}, ["hat"], approved_cosmetics={"hat"})["cosmetics"], ["hat"])

    def test_invalid_lion_id(self):
        with self.assertRaises(ContractRefused):
            my_lion("lion-1", "p", "LION_BEAT", {"name": "Leo"})

    def test_captain_requires_canon_and_exact_version(self):
        with self.assertRaises(ContractRefused) as cm:
            captain_presentation("LION_BEAT", {"captainId": "captain", "version": 1})
        self.assertEqual(cm.exception.code, "CANON_REQUIRED")
        canon = {"captainId": "captain", "version": 3}
        self.assertEqual(captain_presentation("LION_BEAT", {"captainId": "captain", "version": 3}, canon)["version"], 3)
        with self.assertRaises(ContractRefused):
            captain_presentation("LION_BEAT", {"captainId": "captain", "version": 2}, canon)


class PawsTests(unittest.TestCase):
    def test_paws_actions_interpreted_per_game(self):
        beat = {"STOMP": "beat-hit", "JUMP": "big-jump"}
        land = {"STOMP": "open-door", "ZERO_G_PUSH": "float"}
        ev = paws_event("paws-sim-1", "STOMP")
        self.assertEqual(ev["sensing"], "SIMULATED")
        self.assertEqual((interpret(beat, ev)["move"], interpret(land, ev)["move"]), ("beat-hit", "open-door"))
        self.assertEqual(interpret(beat, paws_event("d", "ZERO_G_PUSH"))["result"], "IGNORED")
        self.assertEqual(interpret(beat, paws_event("d", "JUMP", calibrated=False))["result"], "NOT_SCORED")
        self.assertEqual(len(ACTIONS), 15)

    def test_paws_refusals(self):
        for kw, code in (({"action": "FLY"}, "UNKNOWN_ACTION"), ({"action": "JUMP", "protocol": "9.9"}, "PROTOCOL_MISMATCH"),
                         ({"action": "JUMP", "safety": "OVERHEAT"}, "DEVICE_UNSAFE")):
            with self.assertRaises(ContractRefused) as cm:
                paws_event("d", **kw)
            self.assertEqual(cm.exception.code, code)


if __name__ == "__main__":
    unittest.main()

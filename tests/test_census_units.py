"""Census branches the real estate never exercises (found by the systematic sweep, FR-T1-033)."""
import copy
import unittest

from empire import census as C

INP = C.load_inputs()


def fresh():
    return copy.deepcopy(INP)


class CaptainSelfCensusTests(unittest.TestCase):
    def caps(self, inp):
        return {c["capabilityId"]: c for c in C.build_capabilities(inp, C.build_registry(inp))
                if c["capabilityId"].startswith("captain_mind.self.")}

    def test_no_verified_probe_means_no_self_census(self):
        inp = fresh()
        for p in inp["probes"]:
            if p["system"] == "CAPTAIN_MIND":
                p["state"] = "CONTRACT_VIOLATION"
        self.assertEqual(self.caps(inp), {})

    def test_verified_probe_without_green_battery_is_only_reported(self):
        inp = fresh()
        inp["repro"]["captain-mind@3018537"]["result"] = "NOT_GREEN"
        c = self.caps(inp)["captain_mind.self.planning"]
        self.assertEqual((c["state"], c["truthState"], c["maturity"]), ("REPORTED", "REPORTED", "UNKNOWN"))
        green = self.caps(fresh())["captain_mind.self.planning"]
        self.assertEqual((green["state"], green["truthState"], green["maturity"]), ("IMPLEMENTED", "MODEL_OUTPUT", "BUILDER_TESTED"))

    def test_other_systems_probes_are_ignored_and_the_newest_wins(self):
        inp = fresh()
        cap = next(p for p in inp["probes"] if p["system"] == "CAPTAIN_MIND")
        fake = dict(copy.deepcopy(cap), system="MIND", capabilities={"bogus": {"state": "LOCAL REAL", "evidence": None, "note": ""}})
        newer = dict(copy.deepcopy(cap), at="2099-01-01T00:00:00Z",
                     capabilities={"planning": {"state": "NOT BUILT", "evidence": None, "note": ""}})
        inp["probes"] += [fake, newer]
        c = self.caps(inp)
        self.assertNotIn("captain_mind.self.bogus", c)
        self.assertEqual(c["captain_mind.self.planning"]["state"], "NOT_IMPLEMENTED")
        self.assertIn("Captain's own evidence note: none", c["captain_mind.self.planning"]["evidence"][1])


class RegistryBranchTests(unittest.TestCase):
    def test_a_reproduction_counts_only_at_the_candidates_own_commit_and_tree(self):
        inp = fresh()
        base = C.build_registry(inp)["LION_LAND"]["candidates"][0]["reproduced"]
        self.assertEqual(base, "GREEN")
        inp["repro"]["lion-land-169a581"]["commit"] = "0" * 40                  # a run somewhere else
        self.assertEqual(C.build_registry(inp)["LION_LAND"]["candidates"][0]["reproduced"], "REPRODUCED_AT_OTHER_COMMIT")
        self.assertNotEqual(C.build_registry(inp)["LION_LAND"].get("admitted"), base)   # and it never admits
        inp = fresh()
        inp["repro"]["lion-land-169a581"]["tree"] = "0" * 40                    # same commit, other tree
        self.assertEqual(C.build_registry(inp)["LION_LAND"]["candidates"][0]["reproduced"], "REPRODUCED_AT_OTHER_COMMIT")

    def test_a_portable_verification_carrier_counts_only_when_every_field_proves_it(self):
        # FR-T1-039: WHAT is verified (the frozen product) is separate from WHAT verifies it (the carrier)
        from empire.census import _reproduced
        frozen_c, frozen_t, car_c, car_t = "f" * 40, "e" * 40, "c" * 40, "d" * 40
        good = {"commit": car_c, "tree": car_t, "result": "GREEN", "carrier": {
            "frozenProductCommit": frozen_c, "frozenProductTree": frozen_t, "verificationCarrierCommit": car_c,
            "verificationCarrierTree": car_t, "canonicalProductManifest": {"p.js": "1" * 64}, "byteIdentity": True,
            "sourceStability": True, "verifierResult": "GREEN", "recoveryVerify": True}}
        self.assertEqual(_reproduced(good, frozen_c, frozen_t), "PORTABLE_VERIFICATION_CARRIER")
        self.assertEqual(_reproduced(dict(good, carrier=None), frozen_c, frozen_t), "REPRODUCED_AT_OTHER_COMMIT")
        for field, bad in (("frozenProductCommit", "0" * 40), ("frozenProductTree", "0" * 40),
                           ("verificationCarrierCommit", "0" * 40), ("verificationCarrierTree", "0" * 40),
                           ("canonicalProductManifest", {}), ("byteIdentity", False), ("sourceStability", False),
                           ("verifierResult", "NOT_GREEN"), ("recoveryVerify", False)):
            r = dict(good, carrier=dict(good["carrier"], **{field: bad}))
            self.assertEqual(_reproduced(r, frozen_c, frozen_t), "REPRODUCED_AT_OTHER_COMMIT", field)
        self.assertEqual(_reproduced(dict(good, result="NOT_GREEN"), frozen_c, frozen_t), "REPRODUCED_AT_OTHER_COMMIT")
        self.assertEqual(_reproduced(good, "9" * 40, frozen_t), "REPRODUCED_AT_OTHER_COMMIT")   # another candidate

    def test_technology_readiness_needs_a_green_battery(self):
        inp = fresh()
        for r in inp["repro"].values():
            r["result"] = "NOT_GREEN"
        self.assertEqual(C.build_registry(inp)["MIND"]["readiness"]["TECHNOLOGY"], "NOT_ASSESSED")

    def test_missing_systems_carry_the_missing_blocker(self):
        s = C.build_registry(fresh())["LION_PAWS"]
        self.assertTrue(any(b.startswith("ARTIFACT_MISSING") for b in s["externalBlockers"]))

    def test_pending_checksum_is_a_named_blocker(self):
        blockers = [b for b in C.build_registry(fresh())["MIND"]["externalBlockers"] if b.startswith("CHECKSUM_PENDING_VERIFICATION")]
        self.assertEqual(len(blockers), 1)
        self.assertIn("6f1a07532165", blockers[0])                 # V3.1's bundle, not the anchored review bundle
        self.assertNotIn("94c8ab6f1a73", blockers[0])

    def test_record_key_prefers_the_recorded_name(self):
        self.assertEqual(C.record_key({"recordName": "E.zip::10/P.zip", "artifact": "P.zip"}, "E.zip__10_P.zip-ab12.json"),
                         "E.zip::10/P.zip")
        self.assertEqual(C.record_key({"artifact": "old.zip"}, "old.zip.json"), "old.zip")
        self.assertEqual(C.record_key({}, "legacy.zip.json"), "legacy.zip")

    def test_empty_tag_message_and_missing_capability_lists_do_not_crash(self):
        self.assertEqual(C._tag_lines(None), {})
        inp = fresh()
        inp["facts"]["UMBRELLA@universal-01"]["manifests"]["WHITEBOXX_MANIFEST"]["capabilities"] = None
        caps = C.build_capabilities(inp, C.build_registry(inp))
        self.assertFalse([c for c in caps if c["owner"] == "WHITEBOXX" and c["capabilityId"].startswith("whiteboxx.")])

    def test_ingest_input_names_the_screenplay_formats(self):
        caps = {c["capabilityId"]: c for c in C.build_capabilities(INP, C.build_registry(INP))}
        self.assertIn(".fdx", caps["mind.ingest"]["input"])
        self.assertEqual(caps["mind.anchor"]["input"], "operator/Founder-authorised request")

    def test_without_lineage_the_current_label_orders_first(self):
        cands = [{"commit": "a", "label": "reviewed", "candidateId": "r"}, {"commit": "b", "label": "current", "candidateId": "c"}]
        self.assertEqual([c["candidateId"] for c in C.by_lineage(cands, [])], ["c", "r"])

    def test_probes_attach_only_to_their_system_commit_and_tree(self):
        inp = fresh()
        mind = next(p for p in inp["probes"] if p["system"] == "MIND" and p["candidateLabel"] == "reviewed")
        inp["probes"] = [dict(copy.deepcopy(mind), system="CAPTAIN_MIND"),
                         dict(copy.deepcopy(mind), pin=dict(mind["pin"], tree="0" * 40))]
        reg = C.build_registry(inp)
        self.assertFalse(any(c.get("lastProbe") for c in reg["MIND"]["candidates"]))

    def test_identity_needs_commit_and_tree_and_a_green_pin(self):
        inp = fresh()
        for a in inp["artifacts"].values():
            for c in a.get("identityConfirmed", []):
                c["tree"] = "0" * 40
        reviewed = next(c for c in C.build_registry(inp)["MIND"]["candidates"] if c["label"] == "reviewed")
        self.assertEqual(reviewed["identityState"], "OBSERVED")
        inp = fresh()
        inp["repro"]["captain-mind@3018537"]["result"] = "NOT_GREEN"
        self.assertEqual(C.build_registry(inp)["CAPTAIN_MIND"]["candidates"][0]["identityState"], "OBSERVED")


class HashStateTests(unittest.TestCase):
    def inp(self, sidecar, external, dup_first=False):
        bundle = {"kind": "GIT_BUNDLE", "sha256": "b" * 64}
        art = {"inspection": {"kind": "ZIP", "sha256": "z" * 64, "nested": {"x.bundle": bundle},
                              "sidecars": [{"claimed": "b" * 64, "ok": True}] if sidecar else
                                          [{"claimed": "c" * 64, "ok": True}]},
               "classification": {"class": "VERIFIED"}}
        arts, idx = {}, {}
        if dup_first:                  # inserted FIRST, so only the ranking can put the canonical copy ahead of it
            arts["a-dup"] = {"inspection": copy.deepcopy(art["inspection"]), "classification": {"class": "DUPLICATE"}}
            arts["a-dup"]["inspection"]["sidecars"] = []
            idx["a-dup"] = {"externalAnchors": []}
        arts["pkg"] = art
        idx["pkg"] = {"externalAnchors": ["x"] if external else []}
        return {"artifacts": arts, "index": idx}

    def test_each_anchor_combination(self):
        f = C._bundle_hash_state
        self.assertEqual(f(self.inp(True, True), "b" * 64)["anchor"], "SIDECAR_AND_EXTERNAL_VERIFIED")
        self.assertEqual(f(self.inp(True, False), "b" * 64)["anchor"], "SIDECAR_VERIFIED")
        self.assertEqual(f(self.inp(False, True), "b" * 64)["anchor"], "CONTAINER_ANCHORED")    # FR-T1-038
        own = self.inp(False, False)
        own["anchorClaims"] = {"b" * 64}                                                # a checksum naming the bundle
        self.assertEqual(f(own, "b" * 64)["anchor"], "EXTERNAL_VERIFIED")
        self.assertEqual(f(self.inp(False, False), "b" * 64)["anchor"], "CHECKSUM_PENDING_VERIFICATION")

    def test_canonical_copies_are_consulted_before_duplicates(self):
        r = C._bundle_hash_state(self.inp(True, True, dup_first=True), "b" * 64)
        self.assertEqual((r["artifact"], r["anchor"]), ("pkg", "SIDECAR_AND_EXTERNAL_VERIFIED"))


class TruthTableTests(unittest.TestCase):
    def test_rows_carry_alternatives_pins_and_missing_material(self):
        rows = {r["system"]: r for r in C.truth_table(INP, C.build_registry(INP))}
        m = rows["MIND"]
        self.assertEqual(m["currentCandidate"], "mind-v31-closure-candidate-2")
        self.assertIn("mind-d54de94-review-candidate", m["historicalAlternatives"])
        self.assertTrue(any(a.startswith("Track-2 pin mind-realfilm-repair-01-candidate") for a in m["historicalAlternatives"]))
        self.assertTrue(rows["LION_PAWS"]["missingMaterial"])
        self.assertTrue(any("not supplied" in b for b in rows["UMBRELLA_TRACK2"]["missingMaterial"]))
        self.assertEqual(rows["LION_PAWS"]["currentCandidate"], "ARTIFACT_MISSING")
        self.assertEqual(rows["LION_BEAT"]["currentCandidate"], "lion-beat-candidate-18")


if __name__ == "__main__":
    unittest.main()

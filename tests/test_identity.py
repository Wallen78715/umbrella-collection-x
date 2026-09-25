"""§008 canonical machine identity: names are labels, never identity."""
import unittest

from empire.identity import candidate_identity, same_candidate, IdentityError

C40, T40, S64 = "a" * 40, "b" * 40, "c" * 64


class IdentityTests(unittest.TestCase):
    def test_valid_identity_has_a_stable_key(self):
        a = candidate_identity("MIND", "mind", "c1", "v1", C40, T40, S64)
        b = candidate_identity("MIND", "mind", "other-label", "v9", C40, T40, None)
        self.assertEqual(a["identityKey"], b["identityKey"])            # labels and versions are not identity
        self.assertIsNone(b["artifactSha256"])

    def test_malformed_identities_are_refused(self):
        for args in (("mind", "mind", "c", "v", C40, T40, None),        # system id must be UPPER_SNAKE
                     ("MIND", "", "c", "v", C40, T40, None),
                     ("MIND", "mind", "c", "v", "abc", T40, None),
                     ("MIND", "mind", "c", "v", C40, "B" * 40, None),
                     ("MIND", "mind", "c", "v", C40, T40, "d" * 63),
                     ("MIND", "mind", "c", "v", C40, T40, "not-a-hash")):
            with self.assertRaises(IdentityError, msg=args):
                candidate_identity(*args)

    def test_same_candidate_needs_full_machine_agreement(self):
        a = candidate_identity("MIND", "mind", "c1", "v1", C40, T40, S64)
        self.assertTrue(same_candidate(a, dict(a, candidateId="renamed")))
        for k, v in (("systemId", "MIND2"), ("repositoryId", "mind-fork"), ("commit", "e" * 40), ("tree", "f" * 40)):
            self.assertFalse(same_candidate(a, dict(a, **{k: v})), k)

    def test_pinned_artifacts_must_match_but_an_unpinned_side_does_not_decide(self):
        a = candidate_identity("MIND", "mind", "c1", "v1", C40, T40, S64)
        self.assertFalse(same_candidate(a, dict(a, artifactSha256="d" * 64)))
        self.assertTrue(same_candidate(a, dict(a, artifactSha256=None)))
        self.assertTrue(same_candidate(dict(a, artifactSha256=None), a))


if __name__ == "__main__":
    unittest.main()

"""Every answer shape the cockpit can render reads as a sentence, never as an empty line (sweep, FR-T1-033)."""
import unittest

from empire.cockpit import _answer_text
from empire.query import ask
from empire.state import build_state

S = build_state()


class AnswerTextTests(unittest.TestCase):
    def test_every_standard_question_renders_text(self):
        for q in ("Where is Captain used?", "Which products depend on MIND?", "Which projects need external assets?",
                  "What still lacks independent assurance?", "Which systems share My Lion?", "Should we raise prices?"):
            self.assertTrue(_answer_text(ask(S, q)).strip(), q)

    def test_counts_render_per_system(self):
        self.assertEqual(_answer_text({"systems": {"LION_BEAT": 10, "HEALTHKIDZ": 6}}), "HEALTHKIDZ (6), LION_BEAT (10).")

    def test_lists_notes_and_unknowns(self):
        self.assertEqual(_answer_text({"systems": ["A", "B"], "note": "stated only"}), "A, B. stated only")
        self.assertEqual(_answer_text({"systems": ["A"]}), "A.")
        self.assertEqual(_answer_text({"state": "UNKNOWN", "answer": "not answerable"}), "not answerable")
        self.assertEqual(_answer_text({}), "No answer from machine state.")


if __name__ == "__main__":
    unittest.main()

"""COLLECTION-X §010: answers come from preserved commits only -- never from the working tree, never by rewriting
today backwards; before the history begins the answer is UNKNOWN. The battery builds its own small repository with
exact commit dates, so it proves the mechanism anywhere (the mutation harness copies no .git)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from empire import time_machine as TM  # noqa: E402


def gates(state_):
    return [{"systemId": "CAPTAIN_MIND", "connectionState": state_, "connection": {"at": "2026-09-26T12:39:34Z"} if state_ == "CONNECTED" else None},
            {"systemId": "MIND", "connectionState": "NOT_CONFIGURED"}]


class TimeMachine(unittest.TestCase):
    def setUp(self):
        self.r = tempfile.mkdtemp(prefix="tm-")
        self.addCleanup(shutil.rmtree, self.r, True)
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        subprocess.run(["git", "init", "-q"], cwd=self.r, check=True)
        os.makedirs(os.path.join(self.r, "state"))
        for when, st in (("2026-09-25T12:00:00Z", "NOT_CONFIGURED"), ("2026-09-26T12:48:01Z", "CONNECTED")):
            for name, obj in (("gates.json", gates(st)), ("registry.json", [{"systemId": "CAPTAIN_MIND", "candidates": [], "admitted": None},
                                                                            {"systemId": "MIND", "candidates": [], "admitted": None}]),
                              ("capabilities.json", [])):
                with open(os.path.join(self.r, "state", name), "w") as f:
                    json.dump(obj, f)
            subprocess.run(["git", "add", "-A"], cwd=self.r, check=True)
            subprocess.run(["git", "commit", "-q", "-m", st], cwd=self.r, check=True, env=dict(env, GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when))
        with open(os.path.join(self.r, "state", "gates.json"), "w") as f:
            json.dump(gates("FORGED_TODAY"), f)                              # the working tree says something else

    def test_tm01_the_answer_is_what_was_committed_then(self):
        self.assertEqual(TM.believed(self.r, "2026-09-26T10:00:00Z", "CAPTAIN_MIND")["value"], "NOT_CONFIGURED")
        self.assertEqual(TM.believed(self.r, "2026-09-26T13:00:00Z", "CAPTAIN_MIND")["value"], "CONNECTED")
        self.assertNotIn("FORGED", json.dumps(TM.believed(self.r, "2026-09-27T00:00:00Z", "CAPTAIN_MIND")))   # never the working tree

    def test_tm02_before_the_history_begins_the_answer_is_unknown(self):
        r = TM.believed(self.r, "2026-09-01T00:00:00Z", "CAPTAIN_MIND")
        self.assertEqual(r["state"], "UNKNOWN")
        self.assertNotIn("value", r)

    def test_tm03_when_a_bridge_became_trusted_and_one_that_never_did(self):
        b = TM.became(self.r, "CAPTAIN_MIND")
        self.assertEqual(b["at"][:19], "2026-09-26T12:48:01")
        self.assertEqual(TM.became(self.r, "MIND")["state"], "NEVER")

    def test_tm04_why_it_was_believed_then_and_how_that_has_aged(self):
        then = TM.why_then(self.r, "2026-09-26T13:00:00Z", "connection:CAPTAIN_MIND")
        self.assertEqual((then["epistemic"], then["freshness"]), ("BUILDER_VERIFIED", "CURRENT"))
        later = TM.why_then(self.r, "2026-09-26T13:00:00Z", "connection:CAPTAIN_MIND", judged_at="2026-09-28T13:00:00Z")
        self.assertEqual((later["epistemic"], later["freshness"]), ("WAS_TRUE_NOW_STALE", "STALE"))


if __name__ == "__main__":
    unittest.main()

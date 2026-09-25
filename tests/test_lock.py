import json
import os
import shutil
import socket
import subprocess
import tempfile
import unittest

from empire.lock import WriterLock, LockHeld, SourceGuard, SourceMoved, LOCK_NAME
from empire.reproduce import reproduce, parse_unittest
from tests.helpers import make_repo, make_bundle, sh

PASSING = {"tests/__init__.py": "", "tests/test_a.py": "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.assertTrue(True)\n"}
FAILING = {"tests/__init__.py": "", "tests/test_a.py": "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.fail('no')\n"}
CMD = "python3 -m unittest discover -s tests"


class LockTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        make_repo(self.d)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_second_writer_is_refused(self):
        a = WriterLock(self.d, "A")
        a.acquire()
        with self.assertRaises(LockHeld):
            WriterLock(self.d, "B").acquire()
        self.assertTrue(a.release())

    def test_stale_lock_is_broken_and_recorded(self):
        p = subprocess.Popen(["true"])
        p.wait()
        with open(os.path.join(self.d, LOCK_NAME), "w") as f:
            json.dump({"holder": "old", "pid": p.pid, "host": socket.gethostname()}, f)
        lk = WriterLock(self.d, "new")
        lk.acquire()
        self.assertEqual(lk.broken_stale["holder"], "old")
        lk.release()

    def test_corrupt_or_foreign_host_lock_is_never_broken(self):
        with open(os.path.join(self.d, LOCK_NAME), "w") as f:
            f.write("{not json")
        with self.assertRaises(LockHeld):
            WriterLock(self.d, "x").acquire()
        with open(os.path.join(self.d, LOCK_NAME), "w") as f:
            json.dump({"holder": "far", "pid": 1, "host": "another-host"}, f)
        with self.assertRaises(LockHeld):
            WriterLock(self.d, "x").acquire()

    def test_foreign_lock_is_none_without_a_live_holder(self):
        from empire.lock import foreign_lock
        self.assertIsNone(foreign_lock(self.d))                                  # no lock at all
        p = subprocess.Popen(["true"])
        p.wait()
        with open(os.path.join(self.d, LOCK_NAME), "w") as f:
            json.dump({"holder": "gone", "pid": p.pid, "host": socket.gethostname()}, f)
        self.assertIsNone(foreign_lock(self.d))                                  # a stale lock is not a writer
        a = WriterLock(self.d, "A")
        os.remove(os.path.join(self.d, LOCK_NAME))
        a.acquire()
        try:
            self.assertIsNone(foreign_lock(self.d))                              # our own lock is not foreign
        finally:
            a.release()

    def test_lock_records_the_head_it_was_taken_at(self):
        a = WriterLock(self.d, "A")
        info = a.acquire()
        try:
            self.assertEqual(info["head"], sh(self.d, "git", "rev-parse", "HEAD"))
            self.assertEqual(a.read()["head"], info["head"])
        finally:
            a.release()

    def test_release_only_by_holder(self):
        a = WriterLock(self.d, "A")
        a.acquire()
        self.assertFalse(WriterLock(self.d, "B").release())
        self.assertTrue(os.path.exists(a.path))
        a.release()

    def test_guard_detects_new_file_and_new_commit(self):
        with self.assertRaises(SourceMoved):
            with SourceGuard(self.d):
                open(os.path.join(self.d, "new.txt"), "w").close()
        os.remove(os.path.join(self.d, "new.txt"))
        with self.assertRaises(SourceMoved):
            with SourceGuard(self.d):
                sh(self.d, "git", "commit", "-q", "--allow-empty", "-m", "moved")

    def test_guard_refuses_dirty_start(self):
        open(os.path.join(self.d, "dirty.txt"), "w").close()
        with self.assertRaises(SourceMoved):
            with SourceGuard(self.d):
                pass


class WriterWiringTests(unittest.TestCase):
    """FAIL-006 / INTEGRITY_EVENT: the lock must be held by the scripts that write, not merely exist."""
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_writing_scripts_refuse_while_another_writer_holds_the_lock(self):
        import sys
        lk = WriterLock(self.ROOT, "someone-else")
        lk.acquire()
        try:
            p = subprocess.run([sys.executable, "scripts/build_state.py"], cwd=self.ROOT, capture_output=True, text=True)
            self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
            self.assertIn("REFUSED", p.stderr)
            b = subprocess.run([sys.executable, "scripts/battery.py"], cwd=self.ROOT, capture_output=True, text=True)
            self.assertIn("BATTERY VOID", b.stdout)
            c = subprocess.run([sys.executable, "scripts/build_state.py", "--check"], cwd=self.ROOT, capture_output=True, text=True)
            self.assertEqual(c.returncode, 0, c.stdout)                 # reading is never blocked
        finally:
            lk.release()

    def test_every_writing_script_takes_the_lock(self):
        for name in ("build_state.py", "intake_uploads.py", "probe_live.py", "verify_track2.py"):
            with open(os.path.join(self.ROOT, "scripts", name), encoding="utf-8") as f:
                self.assertIn("hold_writer(ROOT", f.read(), name)


class ReproduceTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _b(self, files, name):
        ids = make_repo(os.path.join(self.d, name), files, tag="t")
        return make_bundle(os.path.join(self.d, name), os.path.join(self.d, name + ".bundle")), ids

    def test_green_needs_markers(self):
        b, ids = self._b(PASSING, "ok")
        r = reproduce(b, "t", ids["commit"], ids["tree"], CMD, self.d)
        self.assertEqual((r["result"], r["ran"], r["sourceUnchanged"]), ("GREEN", 1, True))

    def test_failing_suite_is_not_green(self):
        b, ids = self._b(FAILING, "bad")
        self.assertEqual(reproduce(b, "t", ids["commit"], ids["tree"], CMD, self.d)["result"], "NOT_GREEN")

    def test_exit_zero_without_markers_is_not_green(self):
        b, ids = self._b(PASSING, "quiet")
        self.assertEqual(reproduce(b, "t", ids["commit"], ids["tree"], "true", self.d)["result"], "NOT_GREEN")

    def test_identity_mismatch_refused_before_running(self):
        b, ids = self._b(PASSING, "idm")
        r = reproduce(b, "t", ids["commit"], "0" * 40, CMD, self.d)
        self.assertEqual(r["result"], "REFUSED_IDENTITY_MISMATCH")

    def test_run_that_moves_source_is_void(self):
        b, ids = self._b(PASSING, "mv")
        r = reproduce(b, "t", ids["commit"], ids["tree"], CMD + " && touch leaked.txt", self.d)
        self.assertEqual(r["result"], "VOID_SOURCE_MOVED")

    def test_parse(self):
        self.assertEqual(parse_unittest("Ran 3 tests in 0.1s\n\nOK\n")["ran"], 3)
        self.assertFalse(parse_unittest("Ran 3 tests in 0.1s\n\nFAILED (failures=1)\n")["ok"])


if __name__ == "__main__":
    unittest.main()

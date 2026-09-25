"""H16: evidence and state are written all-or-nothing (FR-T1-036)."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from empire.atomic import write_json, write_text


class AtomicWriteTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, "evidence.json")
        write_json(self.p, {"v": 1})

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def read(self):
        with open(self.p, encoding="utf-8") as f:
            return json.load(f)

    def test_a_successful_write_replaces_the_content(self):
        write_json(self.p, {"v": 2})
        self.assertEqual(self.read(), {"v": 2})
        self.assertEqual(os.listdir(self.d), ["evidence.json"])

    def test_a_serialisation_failure_never_touches_the_file(self):
        with self.assertRaises(TypeError):
            write_json(self.p, {"v": object()})
        self.assertEqual(self.read(), {"v": 1})
        self.assertEqual(os.listdir(self.d), ["evidence.json"])

    def test_a_crash_before_the_rename_leaves_the_old_file_and_no_debris(self):
        with mock.patch("empire.atomic.os.replace", side_effect=OSError("disk vanished")):
            with self.assertRaises(OSError):
                write_json(self.p, {"v": 3})
        self.assertEqual(self.read(), {"v": 1})
        self.assertEqual(os.listdir(self.d), ["evidence.json"])

    def test_a_crash_during_the_write_leaves_the_old_file(self):
        real = os.fsync
        with mock.patch("empire.atomic.os.fsync", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                write_text(self.p, '{"v": "half')
        self.assertEqual(self.read(), {"v": 1})
        self.assertEqual(os.listdir(self.d), ["evidence.json"])
        self.assertTrue(callable(real))

    def test_the_temporary_file_lives_beside_its_target(self):
        # a rename is only atomic within one directory (one filesystem): the temp file must be next to the target
        seen = []
        real_fsync = os.fsync

        def spy(fd):
            seen.extend(n for n in os.listdir(self.d) if n.endswith(".partial"))
            return real_fsync(fd)
        with mock.patch("empire.atomic.os.fsync", side_effect=spy):
            write_json(self.p, {"v": 4})
        self.assertEqual(len(seen), 1)
        self.assertEqual(self.read(), {"v": 4})

    def test_a_bare_file_name_is_written_in_the_current_directory(self):
        cwd = os.getcwd()
        os.chdir(self.d)
        try:
            write_json("bare.json", {"ok": True})
            with open(os.path.join(self.d, "bare.json")) as f:
                self.assertEqual(json.load(f), {"ok": True})
        finally:
            os.chdir(cwd)

    def test_stray_temporary_files_are_never_read_as_facts(self):
        from empire import census
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        stray = os.path.join(root, "data", "intake", "facts", ".tmp-crash.partial")
        with open(stray, "w") as f:
            f.write('{"trunc')
        try:
            inp = census.load_inputs()
            self.assertFalse([k for k in inp["facts"] if "tmp" in k])
        finally:
            os.remove(stray)


if __name__ == "__main__":
    unittest.main()

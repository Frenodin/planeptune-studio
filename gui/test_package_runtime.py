"""Failure injection for the local Studio packaging step, with no executable inputs."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import package_runtime as r


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.target = self.root / "EditorRuntime"
        self.path = self.root / "input"
        self.path.write_bytes(b"old")
        check = patch.object(r, "check_runtime")
        self.check = check.start()
        self.addCleanup(check.stop)
        self.assertEqual(self.install(), "built")
        self.path.write_bytes(b"new")

    def install(self):
        return r.install(self.target, {"data":self.path}, "3.12.16", "2.3.5")

    def test_same_version_source_change(self):
        self.assertEqual(self.install(), "built")
        self.assertEqual((self.target/"data").read_bytes(), b"new")
        self.assertEqual(self.install(), "reused")

    def test_extra_preserved(self):
        note = self.target/"note"
        note.write_bytes(b"user")
        with self.assertRaisesRegex(ValueError, "Unmanaged"):
            self.install()
        self.assertEqual(note.read_bytes(), b"user")

    def test_preflight_failure(self):
        self.check.side_effect = ValueError()
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual((self.target/"data").read_bytes(), b"old")

    def fail_swap(self, source, dest):
        if source.parent.name.startswith(".svs-python-"):
            raise PermissionError()
        source.rename(dest)

    def test_recover_previous(self):
        with patch.object(r, "rename_runtime", self.fail_swap), self.assertRaises(PermissionError):
            self.install()
        self.assertEqual((self.target/"data").read_bytes(), b"old")
        self.assertEqual(list(self.root.glob(".svs-*")), [])

    def test_double_failure_preserves_backup(self):
        def fail(source,dest):
            if dest == self.target:
                raise PermissionError()
            source.rename(dest)
        with patch.object(r, "rename_runtime", fail), self.assertRaisesRegex(RuntimeError, "preserved"):
            self.install()
        backup, = self.root.glob(".svs-previous-*/runtime")
        self.assertEqual((backup/"data").read_bytes(), b"old")
        self.assertTrue((backup/r.MARKER).is_file())

    def test_transient_lock(self):
        with patch.object(Path, "rename", side_effect=[PermissionError(), None]) as rename, patch.object(r.time, "sleep"):
            r.rename_runtime(self.path, self.target)
        self.assertEqual(rename.call_count, 2)


if __name__ == "__main__":
    unittest.main()

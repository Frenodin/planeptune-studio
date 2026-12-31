"""Synthetic tests. No game, SDK download, compiler or installation is required."""
from hashlib import sha256
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package_installer as package
import stage_runtime as runtime


class PublicBuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.base = self.root / "previous"
        self.dest = self.root / "build/Studio"
        self.dll = self.root / "StudioHeroes.dll"
        self.dll.write_bytes(b"current")
        self.base.mkdir()
        entries = {runtime.HEROES: b"old", package.WORKER: b"worker", "library": b"stock"}
        for name, data in entries.items():
            (self.base / name).parent.mkdir(exist_ok=True)
            (self.base / name).write_bytes(data)
        index = "".join(f"{sha256(data).hexdigest()}  {name}\n" for name, data in entries.items()).encode()
        (self.base / package.INDEX).write_bytes(index)
        self.enterContext(patch.multiple(runtime, ROOT=self.root, IMPORT_MODULES=(),
                                         HOTFIX_SUMS=sha256(index).hexdigest(),
                                         HEROES_SHA256=sha256(b"current").hexdigest()))
        self.enterContext(patch.object(package, "ROOT", self.root))

    def test_adapter_replaces_baseline_in_both_modes(self):
        for installer in (False, True):
            files = runtime.stage(self.base, self.dest, self.dll, installer=installer)
            self.assertEqual(files[runtime.HEROES], b"current")
            self.assertEqual((self.dest / runtime.HEROES).read_bytes(), b"current")
            self.assertEqual((self.base / runtime.HEROES).read_bytes(), b"old")
            self.assertEqual(package.WORKER in files, installer)

    def test_old_missing_or_tampered_adapter_stops_before_writing(self):
        self.dll.write_bytes(b"current+")
        for path in (self.base / runtime.HEROES, self.root / "missing", self.dll):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "1.17.1"):
                runtime.stage(self.base, self.dest, path)
            self.assertFalse(self.dest.exists())

    def test_changed_dependency_and_inventory_are_rejected(self):
        (self.base / "library").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Unexpected runtime"):
            runtime.stage(self.base, self.dest, self.dll)
        (self.base / package.INDEX).write_bytes(b"new")
        with self.assertRaisesRegex(ValueError, "version folder"):
            runtime.stage(self.base, self.dest, self.dll)
        self.assertFalse(self.dest.exists())

    def test_refuses_linked_destination(self):
        target = self.dest / runtime.HEROES
        target.parent.mkdir(parents=True)
        target.write_bytes(b"old")
        real_stat = Path.stat

        # Exercise the two-link case on filesystems that forbid creating hard links.
        def stat(path, **kwargs):
            info = real_stat(path, **kwargs)
            if path != target:
                return info
            values = list(info)
            values[3] = 2
            return os.stat_result(values)

        with patch.object(Path, "stat", stat), self.assertRaisesRegex(ValueError, "Linked output"):
            runtime.stage(self.base, self.dest, self.dll)
        self.assertEqual(target.read_bytes(), b"old")

    def test_unlisted_modules_and_extra_output(self):
        (self.root / "editor").mkdir()
        (self.root / "editor/new.py").write_bytes(b"")
        (self.root / "editor/test_new.py").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "new.py"):
            package.check_inventory([])
        module = "  Tools/ModManager/editor/new.py"
        package.check_inventory([module])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            package.check_inventory([module, module.upper()])
        self.dest.mkdir(parents=True)
        for name in (runtime.COMPILED - {package.WORKER}) | {"extra.svsmod"}:
            (self.dest / name).write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "fresh desktop"):
            package.desktop_files(self.dest)

    def test_installer_preflight_needs_clean_current_sources(self):
        opts = SimpleNamespace(base=self.base, dest=self.dest, heroes=self.dll, check=True)
        metadata = self.root / "StudioVersion.cs"
        metadata.write_text("0.1 Beta.1 0.1.0.1")
        with self.assertRaisesRegex(ValueError, "obsolete"):
            package.build(opts)
        metadata.write_text(package.VERSION + " " + package.FILE_VERSION)
        package.build(opts)
        self.assertFalse(self.dest.exists())
        self.dest.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "clean"):
            package.build(opts)

    def test_metadata_and_instructions(self):
        data = (package.VERSION + " " + package.FILE_VERSION).encode("utf-16le")
        package.verify_version(data, "valid")
        with self.assertRaisesRegex(ValueError, "obsolete"):
            package.verify_version(data + b"0.1 Beta.1", "stale")
        updated = package.update_docs(b"0.1 Beta.1\nPlaneptune Studio Setup 0.1 Beta.exe")
        self.assertIn(package.SETUP.encode(), updated)
        self.assertEqual(updated.splitlines(), [package.VERSION.encode(), package.SETUP.encode()])

    def test_repeatable_indexed_zip(self):
        first, second = self.root / "one.zip", self.root / "two.zip"
        files = {"b": b"two", "a": b"one"}
        prefix = "Planeptune Studio/"
        digest, size = package.make_zip(first, files, prefix)
        package.make_zip(second, dict(reversed(files.items())), prefix)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with zipfile.ZipFile(first) as z:
            index = z.read(prefix + package.INDEX)
            self.assertEqual(sha256(index).hexdigest(), digest)
            self.assertEqual(sum(f.file_size for f in z.infolist()), size)
            for line in index.decode().splitlines():
                expected, name = line.split("  ", 1)
                self.assertEqual(sha256(z.read(prefix + name)).hexdigest(), expected)
        with self.assertRaisesRegex(ValueError, "inventory"):
            package.make_zip(self.root / "invalid", {package.INDEX: b""})


if __name__ == "__main__":
    unittest.main()

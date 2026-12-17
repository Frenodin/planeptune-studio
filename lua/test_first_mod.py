"""Run with SVS_TEST_BIN pointing to a built Studio folder on Windows."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import lua_package as kit


class FirstModTests(unittest.TestCase):
    def setUp(self):
        self.bin = Path(os.environ.get("SVS_TEST_BIN", Path(__file__).resolve().parents[1]/"gui"/"bin"))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)/"Первый мод"

    def test_literal_and_repeat(self):
        text = 'Привет, "Нептун"\\"); print("hello") --'.ljust(80, "я")
        first = kit.first_mod(self.bin, self.out, text)
        self.assertEqual(first["preview"], text)
        archive = Path(first["file"])
        self.assertEqual(kit.read_package(self.bin, archive)["source"],
                         Path(first["source"]).read_text("utf8"))
        before = archive.read_bytes()
        occupied = self.out/"local.welcome2"
        occupied.write_bytes(b"keep")
        again = kit.first_mod(self.bin, self.out, "  Hi!  ")
        self.assertEqual(again["id"], "local.welcome3")
        self.assertEqual(again["preview"], "Hi!")
        self.assertEqual(occupied.read_bytes(), b"keep")
        self.assertEqual(archive.read_bytes(), before)

    def test_invalid_input_writes_nothing(self):
        for text in [None, 42, "", "   ", "a\nb", "a\tb", "a\0b", "а"*81]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                kit.first_mod(self.bin, self.out, text)
        self.assertFalse(self.out.exists())

    def test_failed_validation_and_retry(self):
        with patch.object(kit, "read_package", side_effect=ValueError("test failure")):
            with self.assertRaisesRegex(ValueError, "test failure"):
                kit.first_mod(self.bin, self.out, "Oops")
        self.assertEqual(list(self.out.iterdir()), [])
        result = kit.first_mod(self.bin, self.out, "OK")
        self.assertEqual(result["id"], "local.welcome")
        self.assertTrue(Path(result["file"]).is_file())


if __name__ == "__main__":
    unittest.main()

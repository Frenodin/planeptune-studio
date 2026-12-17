import tempfile
import unittest
from pathlib import Path
import incremental
from editor import stored_zip


class Incremental(unittest.TestCase):
    def test_reference(self):
        for entries in [[("manifest.json",b"")],[("a",b"123"),("русский/путь",bytes(range(256))*5000)]]:
            self.assertEqual(stored_zip(entries),b"".join(incremental.segments(entries)))

    def test_repair(self):
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"check.svsmod"
            entries=[("a",b"abc")]
            def publish():return incremental.publish(path,incremental.segments(entries))
            self.assertTrue(publish())
            self.assertFalse(publish())
            path.write_bytes(path.read_bytes()[:-1]+b"1")
            self.assertTrue(publish())
            self.assertEqual(path.read_bytes(),stored_zip(entries))

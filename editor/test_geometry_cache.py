"""Isolated checks. No installed game, catalog, or user's scene cache is touched."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import map_detail


class GeometryCache(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        replacement = patch.object(map_detail, "MOD", self.root)
        replacement.start()
        self.addCleanup(replacement.stop)
        self.source = self.root / "source.bin"
        self.copy = self.root / "loaded.bin"
        self.source.write_bytes(bytes(range(256)))
        self.report = {"count": 20, "names": ["пол", "floor"]}

    def test_roundtrip(self):
        map_detail.geometry_cache("first", self.source, self.report)
        self.assertIsNone(map_detail.geometry_cache("changed", self.copy))
        self.assertFalse(self.copy.exists())
        self.assertEqual(self.report, map_detail.geometry_cache("first", self.copy))
        self.assertEqual(self.source.read_bytes(), self.copy.read_bytes())
        self.copy.write_bytes(b"existing")
        self.assertIsNone(map_detail.geometry_cache("first", self.copy))
        self.assertEqual(b"existing", self.copy.read_bytes())

    def test_corruption(self):
        map_detail.geometry_cache("scene", self.source, self.report)
        cached, = self.root.rglob("*.svsgeom")
        cached.write_bytes(cached.read_bytes()[:-1])
        self.assertIsNone(map_detail.geometry_cache("scene", self.copy))
        self.assertFalse(self.copy.exists())
        map_detail.geometry_cache("scene", self.source, self.report)
        self.assertEqual(self.report, map_detail.geometry_cache("scene", self.copy))

    @patch.object(map_detail, "CACHE_LIMIT", 500)
    def test_eviction(self):
        map_detail.geometry_cache("old", self.source, self.report)
        cached, = self.root.rglob("*.svsgeom")
        os.utime(cached, (1, 1))
        map_detail.geometry_cache("new", self.source, self.report)
        self.assertFalse(cached.exists())
        self.assertEqual(self.report, map_detail.geometry_cache("new", self.copy))


if __name__ == "__main__":
    unittest.main()


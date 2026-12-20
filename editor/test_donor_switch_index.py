"""Synthetic directory tests, with no compressed game files."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

import donor_switch_index as cache


class DirectoryCache(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        self.index=home/"cache"/"svs.idx"
        path=home/"source"
        path.write_bytes(b"fixture"*12000)
        self.src=SimpleNamespace(path=path,pos=128,blocks=[(0,20,0,0),(24,44,3,7)],
                                 keys=[0,24,52],files={"a":(0,8),"dir/b":(8,44)})
        self.raw=(struct.pack("<Q",52)+b"".join(struct.pack("<QQII",*item) for item in self.src.blocks)
                  +json.dumps(list(self.src.files.items()),separators=(",",":")).encode())
        for mock in (patch.object(cache,"location",return_value=self.index),
                     patch.multiple(cache,ROWS=2,LENGTH=len(self.raw),DIRECTORY_SHA256=sha256(self.raw).hexdigest())):
            mock.start()
            self.addCleanup(mock.stop)

    def test_round_trip_and_changed_source(self):
        self.assertFalse(cache.load(self.src))
        cache.save(self.src)
        copy=SimpleNamespace(path=self.src.path,pos=self.src.pos)
        self.assertTrue(cache.load(copy))
        self.assertEqual(copy,self.src)
        self.src.path.write_bytes(b"changed"*12000)
        self.assertFalse(cache.load(self.src))
        self.assertEqual(list(self.index.parent.iterdir()),[self.index])

    def test_unrecognised_layout_does_not_replace_cache(self):
        cache.save(self.src)
        old=self.index.read_bytes()
        self.src.files["a"]=(1,8)
        cache.save(self.src)
        self.assertEqual(old,self.index.read_bytes())

    def test_corrupt_mismatched_trailing_or_oversized_data(self):
        self.index.parent.mkdir()
        h=cache.identity(self.src.path,self.src.pos)
        data=zlib.compress(self.raw)
        empty=SimpleNamespace(path=self.src.path,pos=self.src.pos)
        for body in (b"?",data[:-1],data+b"x",zlib.compress(b"x"*len(self.raw)),
                     zlib.compress(self.raw*300),b"x"*(cache.MAX_FILE+1)):
            self.index.write_bytes(h+body)
            self.assertFalse(cache.load(empty))
            self.assertFalse(hasattr(empty,"files"))

    def test_read_only_cache_is_optional(self):
        self.index.parent.write_bytes(b"not a directory")
        cache.save(self.src)
        self.assertFalse(cache.load(self.src))


if __name__=="__main__":
    unittest.main()

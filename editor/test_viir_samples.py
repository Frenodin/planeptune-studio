"""Synthetic fixtures only. The installed game is not required."""
import base64
import struct
from types import SimpleNamespace
import unittest

from gx_effect_data import archive_rows
from viir_samples import data_rows, describe, vectors


def frames():
    return (struct.pack("<4I",0,1,254,2)
            +struct.pack("<I6iI",0,0,0,292,-1400,1836,-1392,0xcdcd0000)
            +struct.pack("<I6iI",70,0,0,3818,-947,1836,-1392,0xcdcd0000))


def directory(kind, address, fmt, data):
    return SimpleNamespace(game=21, resolve=lambda *args:(51,0,None),
        table=lambda i:("arc",[(16,100,kind,address,fmt)]),
        name=lambda i,j:"resource."+kind,read=lambda *args:data)


class ViirSamples(unittest.TestCase):
    def test_sparse_indices_are_not_frame_times(self):
        s = directory("key",0xe2493aa0,0x121783d5,frames())
        rows = archive_rows(s,51,0,"key")
        self.assertEqual([(x["offset"],x["key"]) for x in rows],[(0,"KEY"),(16,"0"),(48,"70")])
        graph = describe(s,"arc","resource.key",0)
        self.assertEqual((graph["sampleIndices"],graph["step"],graph["frames"]),([0,70],0,2))
        self.assertEqual(len(graph["channels"]),6)
        self.assertEqual(struct.unpack("<4f",base64.b64decode(graph["channels"][3]["keys"])),(0,-1400,70,-947))
        with self.assertRaises(ValueError): describe(s,"arc","resource.key",0,"other")

    def test_bad_index_count_or_truncated_end(self):
        raw = frames()
        for bad in (raw[:-1],raw+b"x",raw[:48]+bytes(4)+raw[52:],
                    raw[:12]+struct.pack("<I",99)+raw[16:],raw[:-4]+bytes(4)):
            with self.assertRaises(ValueError): vectors(bad)

    def test_olf_display_is_lossless_and_bounded(self):
        payload = bytes(range(240))*20
        s = directory("olf",0x11ce7bb0,0x42ee97bd,payload)
        rows = archive_rows(s,51,0,"olf")
        self.assertEqual(len(rows),301)
        self.assertEqual([x["offset"] for x in rows[1:]],list(range(0,4800,16)))
        self.assertEqual(b"".join(bytes.fromhex(r["text"].split("·")[1]) for r in rows[1:]),payload)
        with self.assertRaises(ValueError): list(data_rows(payload[:-1],"OLF"))

    def test_unrelated_records_stay_catalogue_only(self):
        s = directory("key",7,0x121783d5,frames())
        s.read = lambda *a:self.fail("Unexpected data read")
        self.assertEqual(archive_rows(s,51,0,"key")[0]["kind"],"GDAT")
        with self.assertRaises(ValueError): describe(s,"arc","resource.key",0)


if __name__=="__main__":
    unittest.main()

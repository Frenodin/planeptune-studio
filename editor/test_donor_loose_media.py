from pathlib import Path
from struct import pack, pack_into
import tempfile
from types import SimpleNamespace
import unittest

from donor_loose_media import _video, _xgs, data_rows


class ExternalMediaTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_video_uses_signature_and_frame_index(self):
        p = self.root/"intro.usm"
        data = pack("<4s11I",b"KB2j",60,2,4,2,1024,768,30,1,16,0,0)
        data += pack("<3I",61,64,68)+bytes(8)
        p.write_bytes(data)
        rows = list(_video(p))
        self.assertEqual(rows[1]["offset"],60)
        self.assertIn("keyFrames = [0]",rows[1]["fields"])
        for bad in [data[:-1], data[:52]+pack("<I",60)+data[56:], data[:56]+pack("<I",70)+data[60:]]:
            p.write_bytes(bad)
            with self.assertRaises(ValueError):
                list(_video(p))

    def test_external_file_cannot_be_substituted(self):
        name="demo.usm"
        src=SimpleNamespace(game=12,root=self.root,count=17,loose=lambda:[name])
        (self.root/name).write_bytes(b"other")
        for a,k,i in [(name,name,18),(name,"../demo.usm",17),("demo.xwb",name,17)]:
            with self.assertRaises(ValueError):
                list(data_rows(src,a,k,i))

    def test_global_settings(self):
        # One category, one variable, one control point, no DSP presets.
        hdr = b"XGSF"+pack("<HH",46,42)+bytes(11)
        hdr += pack("<7H11I",1,1,1,1,1,0,0,77,87,114,116,124,126,122,132,100,0xffffffff,0xffffffff)
        cat = pack("<BHHBhBB",255,0,0,0,-1,180,2)
        var = pack("<Bfff",9,1,0,2)
        curve = pack("<HBHffB",0,1,0,1,0,0)
        labels = pack("<HIH",0,122,0xffff)+b"A\0"+pack("<HIH",0,132,0xffff)+b"B\0"
        raw=hdr+cat+var+curve+labels
        rows=list(_xgs(raw))
        self.assertEqual([r["text"] for r in rows],["XACT","A","B","B"])
        for offset in (33,49,100,116,128):
            bad=bytearray(raw)
            pack_into("<I",bad,offset,0xfffffffe)
            with self.assertRaises(ValueError):
                list(_xgs(bad))

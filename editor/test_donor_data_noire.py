"""Synthetic STSC programs, database tables, grids and sprite metadata."""
from struct import pack, pack_into
from types import SimpleNamespace
import unittest

from donor_noire_data import noire_rows


_HEADER = pack("<4sIIH",b"STSC",14,4,0)


class NoireDataTests(unittest.TestCase):
    def setUp(self):
        self.source = SimpleNamespace(_structured_paths={},_structured_catalog=[])

    def decode(self, raw, name="Script/Main/demo.bin"):
        return list(noire_rows(raw,100,name,self.source))

    def test_speaker_and_text_share_an_instruction_pool(self):
        data = _HEADER+pack("<BIBIIBB",0x4F,30,0x50,0,35,0,1)+b"Name\0Word\0"
        actor,line,end = self.decode(data)
        self.assertIn("Name",actor["text"])
        self.assertIn("Name",line["text"])
        self.assertIn("Word",line["text"])
        self.assertEqual((line["kind"],line["offset"]),("dialogue",119))
        self.assertIn("OP 01",end["text"])
        with self.assertRaises(ValueError):
            self.decode(data[:-1])
        with self.assertRaises(ValueError):
            self.decode(data+b"lost\0")

    def test_branches_must_point_at_instruction_boundaries(self):
        raw = _HEADER+pack("<BI",0x1A,19)+b"\x1B"
        call,_ = self.decode(raw)
        self.assertEqual(call["kind"],"CALL")
        with self.assertRaises(ValueError):
            self.decode(_HEADER+pack("<BI",6,16)+b"\1")
        cond = _HEADER+pack("<BHIBIHHB",0x1D,1,30,128,1,0,0,1)
        self.assertIn("IF",self.decode(cond)[0]["text"])
        with self.assertRaises(ValueError):
            self.decode(cond[:-3]+b"\x02\0\1")

    def test_database_and_model_link(self):
        name = "Model/Character/demo.pck/demo.mdl#0"
        self.source._structured_catalog = [(0,name)]
        header = _HEADER+pack("<BBII",0x20,5,28,116)+b"\x01\0\0\0"
        data = header+pack("<IIH",116,121,41)+bytes(78)+b"Demo\0Character/demo\0"
        line, = self.decode(data,"Script/databaseA.bin")
        self.assertEqual((line["offset"],line["text"],line["key"],line["link"]),(128,"Demo","41",name))
        with self.assertRaises(ValueError):
            self.decode(data[:28]+pack("<I",117)+data[32:],"Script/databaseA.bin")

    def test_level_layout_and_wrong_width(self):
        header = _HEADER+pack("<BBII",0x20,70,28,76)+b"\x01\0\0\0"
        raw = header+pack("<IIHH",0,4,72,31)+bytes(32)+pack("<I",0x701)
        line, = self.decode(raw,"Script/databaseB.bin")
        self.assertEqual(line["key"],"7")
        self.assertIn("HP 72",line["text"])
        with self.assertRaises(ValueError):
            self.decode(raw[:-1],"Script/databaseB.bin")

    def test_stage_sections_and_invalid_name(self):
        data = bytearray(_HEADER)
        data += pack("<BII",0x22,160,160)+pack("<BII",0x21,44,156)+pack("<BII",0x23,160,160)
        data += b"\1\0\0"+pack("<IH",156,3)+bytes(106)+b"NPC\0"
        line = self.decode(data,"Script/Battle/Stage/example.bin")[-1]
        self.assertEqual((line["kind"],line["key"],line["text"]),("enemy","3","NPC"))
        pack_into("<I",data,44,157)
        with self.assertRaises(ValueError):
            self.decode(data,"Script/Battle/Stage/example.bin")

    def test_sprite_companion_clip_and_grid_link(self):
        name = "Test.pck/img.tex#0"
        self.source._structured_paths = {"test.pck":[name],"model/map/main/map01_02_gridbase.bin":["Model/Map/Main/map01_02_GridBase.bin"]}
        data = pack("<4s6HI5H",b"SPTX",0,10,7,32,16,16,1,0,2,0,0,10)
        strip, = self.decode(data,"Test.pck/img.bin#1")
        self.assertEqual(strip["link"],name)
        self.assertIn("10 × 5",strip["text"])
        with self.assertRaises(ValueError):
            self.decode(data[:-2]+pack("<H",11),"Test.pck/img.bin#1")
        tile, = self.decode(bytes(4),"MapData/MapGrid_01_02.bin")
        self.assertIn("GridBase",tile["link"])

    def test_layer_boundaries_and_screen_size(self):
        layer,face = self.decode(b"\xFE\x07x.tga\0\xFD\x01y.tga\0","hero.pck/layername.bin#1")
        self.assertEqual((layer["key"],face["text"]),("7","y.tga"))
        screen, = self.decode(b"64,64,0,-1","hero.pck/screen.txt#2")
        self.assertIn("-1",screen["fields"])
        with self.assertRaises(ValueError):
            self.decode(b"64,64,0,nan","hero.pck/screen.txt#2")

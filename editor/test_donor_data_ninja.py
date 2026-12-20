"""Synthetic Ninja Wars fixtures. No game files required."""
from struct import pack, pack_into
from types import SimpleNamespace
import unittest

from donor_ninja_data import TextTable, catalog, ninja_rows, scenario
from donor_ninja_tables import _flow, _connections, _items
from donor_ninja_ui import cat_rows, placements


def ttb():
    raw = bytearray(176)
    pack_into("<4s9I",raw,0,b"TTB0",176,1,2,1,3,176,192,200,240)
    pack_into("<II",raw,48,0,20)
    raw += pack("<6I",21,3,1,0,991,0)
    raw += pack("<4s4I4s4I",b"jaJP",0,4,0,0,b"enUS",4,5,0,0)
    return bytes(raw)+"仮\0Test\0".encode("utf-8")


class NinjaDataTests(unittest.TestCase):
    def test_text_languages_and_missing_terminator(self):
        raw = ttb()
        table = TextTable(raw)
        line, = table.records()
        self.assertIn("jaJP   仮",line["text"])
        self.assertIn("enUS   Test",line["text"])
        self.assertEqual((line["key"],line["offset"]),("991",192))
        self.assertFalse(table.labels(0))
        with self.assertRaises(ValueError):
            TextTable(raw[:-1]+b"x")
        with self.assertRaises(ValueError):
            TextTable(raw[:196]+pack("<I",9)+raw[200:])

    def test_items_have_direct_string_references(self):
        source = SimpleNamespace(_ninja_text=TextTable(ttb()))
        raw = bytearray(98)
        pack_into("<IH",raw,0,1,17)
        pack_into("<I",raw,26,991)
        raw[42:46] = b"demo"
        line, = _items(bytes(raw),source,False)
        self.assertEqual((line["key"],line["kind"]),("17","item"))
        self.assertIn("demo",line["text"])
        self.assertIn("enUS   Test",line["fields"])
        with self.assertRaises(ValueError):
            list(_items(bytes(raw[:-1]),source,False))

    def test_two_instruction_dialects_and_invalid_index(self):
        for name,opcode in (("x.tsc",32),("main0000.tsc",31)):
            raw = bytearray(96)
            pack_into("<4s7I",raw,0,b"a001",1,0,1,80,32,64,64)
            pack_into("<3I",raw,64,opcode,22,0)
            pack_into("<I",raw,80,96)
            raw += b"line_17\0"
            line, = scenario(raw,name)
            self.assertEqual((line["key"],line["offset"]),("line_17",64))
            pack_into("<I",raw,72,3)
            with self.assertRaises(ValueError):
                list(scenario(raw,name))

    def test_real_links_require_unique_targets(self):
        source = SimpleNamespace(_structured_paths={"a":["A"],"mdl/tmd/b.tmd2":["mdl/tmd/B.tmd2"]})
        data = pack("<5I1s4I",1,1,3,0,1,b"a",22,1,0,3)
        file,group = catalog(data,source)
        self.assertEqual(file["link"],"A")
        self.assertIn("a",group["fields"])
        conn = pack("<4I116s",1,17,1,0,b"b")
        item, = _connections(conn,source,False)
        self.assertEqual(item["link"],"mdl/tmd/B.tmd2")
        with self.assertRaises(ValueError):
            list(_connections(conn[:-1],source,False))

    def test_ui_and_flow_extent(self):
        line, = cat_rows(b'[{"FontSet":[]}]',34,"x_fnt.cat/5#2")
        self.assertEqual(line["offset"],35)
        menu, = cat_rows(pack("<I",1)+bytes(164),40,"menu_script.cat/5#1")
        self.assertIn("OP 0",menu["text"])
        empty, = placements(pack("<4I",1,0,0,0),12)
        self.assertEqual(empty["offset"],12)
        flow = pack("<3I4s3I",1,16,20,b"x",7,1,0)
        head,op,tail = _flow(flow)
        self.assertIn('"x"',head["fields"])
        self.assertEqual((op["offset"],tail["offset"]),(16,20))
        with self.assertRaises(ValueError):
            list(_flow(flow[:-1]))

    def test_font_uses_packed_utf8(self):
        key = int.from_bytes("平".encode("utf-8"),"big")
        raw = pack("<6HIhhHH4fI2I",1,0x8000,32,52,48,1,key,-1,0,40,44,0,0,1,1,0,0,8)
        line, = ninja_rows(raw,0,"Font/en/binary_00.bin",None)
        self.assertIn("平",line["text"])
        self.assertEqual(line["key"],"U+5E73")
        with self.assertRaises(ValueError):
            list(ninja_rows(raw[:-1],0,"Font/en/binary_00.bin",None))

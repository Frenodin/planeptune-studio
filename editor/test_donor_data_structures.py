"""Synthetic fixtures only. No game installation, executables or assets are needed."""
import unittest
from struct import pack, pack_into
from types import SimpleNamespace
from unittest.mock import patch

from donor_cl3 import directory
from donor_data import commands, decode, stars_data
from donor_gbin import Gbin


def gbin(row, columns, strings=(), order="<", head=False, pointer=4):
    code = (b"GST" if head else b"GBN")+(b"L" if order == "<" else b"B")
    start = 64 if head else 0
    schema = start+len(row)
    labels = b"".join(text+b"\0" for text in strings)
    desc = b"".join(pack(order+"HH", *col) for col in columns)
    header = bytearray(64)
    header[:4] = code
    pack_into(order+"8I", header, 20, start, 1, len(row), len(columns), schema, len(strings),
              schema+len(desc) if strings else 0, pointer)
    data = bytes(row)+desc+labels
    return bytes(header)+data if head else data+bytes(header)


def script(order="<", payload=None, global_data=None, name=None):
    data = bytearray(80)
    data[:6] = b"STCM2"+(b"L" if order == "<" else b"B")
    data += b"GLOBAL_DATA\0"
    if global_data is not None:
        data += pack(order+"4I", 0, 1, 1, len(global_data))+global_data
    data += b"CODE_START_\0"
    pos = len(data)
    if payload is None:
        data += pack(order+"4I", 0, 1, 0, 16)
    else:
        body = payload+b"\0"*(4-len(payload)%4)
        data += pack(order+"7I", 0, 1551, 1, 44+len(body), pos+28, 0x40000000, 0x40000000)
        data += pack(order+"4I", 0, len(body)//4, 1, len(body))+body
    data += b"EXPORT_DATA\0"
    pack_into(order+"2I", data, 32, len(data), int(name is not None))
    if name:
        data += pack(order+"I32sI", 1, name, 92)
    return bytes(data)


def cl3(order, files, legacy=False, links=()):
    base = 192 if legacy else 256
    header = bytearray(base)
    code = b"CL3L" if order == "<" else b"CL3B"
    pack_into(order+"4s4I", header, 0, code, 0, 1 if legacy else 3, 1 if legacy else 2, 64)
    header[64:79] = b"FILE_COLLECTION"
    data = bytearray(560*len(files))
    for i, (name, payload) in enumerate(files):
        pack_into(order+"512s5I", data, 560*i, name, 0, len(data), len(payload),
                  len(links) if i else 0, 0 if i else len(links))
        data += payload
    pack_into(order+"3I", header, 96, len(files), len(data), base)
    if not legacy:
        header[144:153] = b"FILE_LINK"
        pack_into(order+"3I", header, 176, len(links), len(links)*32, base+len(data))
    return bytes(header+data)+b"".join(pack(order+"8I",0,t,i,0,0,0,0,0) for i,t in enumerate(links))


class TableTests(unittest.TestCase):
    def test_string_key_and_64_bit_fields(self):
        for order in ("<", ">"):
            data = gbin(pack(order+"QIQ", 0, 320, 4), [(5,0), (0,8), (5,12)],
                        (b"key", "한국어".encode()), order, head=True, pointer=8)
            row, = decode(data, "test.gstr", 12)
            self.assertEqual(row["text"], "key\n한국어")
            data = gbin(pack(order+"Q", 2**40+9), [(6,0)], order=order)
            row, = decode(data, "test.gbin", 4)
            self.assertIn(str(2**40+9), row["fields"])
        data = gbin(pack("<QI4xQ", 0, 320, 4), [(5,0), (0,8), (5,16)],
                    (b"key", b"body"), head=True, pointer=8)
        row, = decode(data, "test.gstr", 12)
        self.assertEqual((row["kind"], row["key"]), ("GSTR", "320"))

    def test_data_beyond_previous_string_and_raw_limits(self):
        long = b"long "*1200+b"end"
        raw = b"\x7f"*80+b"\x31"
        db = gbin(pack("<I",0)+raw, [(5,0),(7,4)], (long,))
        row, = decode(db, "a.gbin", 2)
        self.assertEqual(row["text"], long.decode())
        self.assertIn(raw.hex(" "), row["fields"])
        db = gbin(b"X"*32+b"Y", [(1,0)])
        self.assertEqual(next(decode(db,"a.gbin",1))["text"], "X"*32+"Y")

    def test_checked_string_pool(self):
        data = gbin(pack("<II", 0, 4), [(5,0), (5,4)], (b"one", b"two"))
        for offset, value in ((4, 1), (4, 20), (4, 0), (len(data)-24, 1)):
            bad = bytearray(data)
            pack_into("<I", bad, offset, value)
            with self.assertRaises(ValueError):
                Gbin(bad)
        bad = bytearray(data)
        bad[-65] = 65
        with self.assertRaises(ValueError):
            Gbin(bad)
        data = gbin(pack("<Q", (1<<32)+4), [(5,0)], (b"bad",), pointer=8)
        with self.assertRaises(ValueError):
            Gbin(data)

    def test_portrait_has_expression_and_a_real_texture(self):
        data = gbin(pack("<8H2f6H",12,0,0,4,0,0,0,0,0,0,*([0]*6)),
                    [(2,i) for i in range(0,16,2)]+[(3,16),(3,20)]+[(2,i) for i in range(24,36,2)])
        path = "event/mp/0121/tex_all.tid"
        row, = decode(data,"database/stmotionportrait.gbin",2,paths={path})
        self.assertEqual((row["key"],row["kind"],row["link"]),("12","portrait",path))
        self.assertIn("#4",row["text"])
        self.assertEqual(row["fields"].count("   T"),16)
        row, = decode(data,"database/stmotionportrait.gbin",2,paths=set())
        self.assertFalse(row["link"])

    def test_quest_companions_are_scoped_and_optional(self):
        data = bytearray(204)
        pack_into("<7I", data, 0, 42,0,1,77,2,88,3)
        pack_into("<2I", data, 52, 77,1)
        quest = gbin(data, [(0 if off!=4 else 5, off) for off in range(0,76,4)], (b"Quest",))
        item = gbin(pack("<III280x",0,77,0), [(0,0),(0,4),(5,8)], (b"Item",))
        known = {"database/stitem.gbin":item}
        row, = decode(quest,"database/stquest01.gbin",2,related=known.__getitem__)
        self.assertEqual((row["key"],row["kind"],row["link"]),("42","quest","database/stitem.gbin"))
        self.assertEqual(row["text"].count("Item"),2)
        self.assertIn("#88   × 3",row["fields"])
        row, = decode(quest,"database/stquest01.gbin",2,related=lambda _: b"bad")
        self.assertNotIn("Item",row["text"])

    def test_virtual_stars_index_matches_prefix_archive_and_member(self):
        raw = gbin(pack("<I",3), [(0,0)])
        source = SimpleNamespace(table=lambda i: ("archive", [(0,1,"gbin",1,2,3)]),
                                 labels={}, game=12, read=lambda *args: raw)
        name = "001/00000002-00000003.gbin#0"
        with patch("pathlib.Path.glob", return_value=[]):
            from pathlib import Path
            source.root = Path(".")
            row, = stars_data(source, "archive", name, 0)
            self.assertIn("T0   3",row["fields"])
            for archive, key, index in (("bad",name,0), ("archive",name,1), ("archive",name.replace("02","04"),0)):
                with self.assertRaises(ValueError):
                    stars_data(source, archive, key, index)


class ScriptTests(unittest.TestCase):
    def test_version_two_source_reference_and_optional_symbol_pool(self):
        data = bytearray(script())
        data[120:120] = pack("<4I",0,1,77,16)
        pack_into("<3I",data,32,len(data),0,2)
        pack_into("<I",data,116,32)
        row, = commands(data)
        self.assertIn("#0   #1",row["fields"])
        start = len(data)+136
        pack_into("<I",data,60,start)
        data += b"ID_TEXT\0"+pack("<I124xII", 2, start+8, start+13)+b"Open\0Source\0"
        row, = commands(data)
        self.assertEqual(row["text"], "Open")
        self.assertIn("Source",row["fields"])
        pack_into("<I",data,124,3)
        with self.assertRaises(ValueError):
            list(commands(data))

    def test_reverse_appended_acb_requires_name_and_own_size(self):
        payload = bytearray(cl3("<",[(b"a.acb",b""),(b"b.acb",b"")]))
        start = len(payload)
        for i in range(2):
            pack_into("<II",payload,256+i*560+516,start-256+20+i*4,24)
        payload += b"@UTF"+pack(">I",16)+b"a\0"+bytes(14)
        payload += b"@UTF"+pack(">I",16)+b"b\0"+bytes(14)
        first, second = decode(payload,"skill/12345/main.cl3",17)
        self.assertEqual(first["offset"],start)
        self.assertIn("@UTF",first["fields"])
        self.assertEqual(second["offset"],start+24)
        with self.assertRaises(ValueError):
            list(decode(payload,"skill/12345/main.cl3",2))
        payload[start+8] = 90
        with self.assertRaises(ValueError):
            list(decode(payload,"skill/12345/main.cl3",17))

    def test_variable_length_values_and_both_endians(self):
        for order in ("<", ">"):
            for text in (b"X", b"short", b"this text needs more than five words", b"y"*6000):
                data = script(order, text)
                row, = commands(data)
                self.assertEqual(row["text"], text.decode())
                self.assertEqual(row["key"],"1551")
                self.assertIn(text.decode(),row["fields"])
        bad = bytearray(script(payload=b"Title"))
        for pos, value in ((120,110),(120,0),(144,0xfffffff0),(104,2)):
            copy = bytearray(bad)
            pack_into("<I", copy, pos, value)
            with self.assertRaises(ValueError):
                list(commands(copy))

    def test_embedded_dialogue_and_speaker_id(self):
        g = gbin(pack("<9I",321,4,0,0,3,7,0,0,0),[(0,i) for i in range(0,32,4)]+[(5,32)],(b"Hello",))
        code = b"IDS_EVT_TITLE_NAME_SUB_7"
        names = gbin(pack("<3I",0,7107,len(code)+1),[(5,0),(0,4),(5,8)],(code,b"Speaker"),head=True)
        data = script(global_data=g)
        op, msg = decode(data, "event/script/0123/main.dat", 2, related=lambda path:names)
        self.assertEqual((op["kind"],msg["kind"],msg["key"]), ("OP","dialogue","321"))
        self.assertEqual(msg["text"], "Speaker\nHello")
        self.assertEqual(msg["link"], "database/strevent.gstr")
        self.assertEqual(msg["offset"],108)
        self.assertEqual(msg["fields"].count("   T"),9)
        op, msg = decode(data, "event/script/0123/main.dat", 2)
        self.assertEqual(msg["text"], "Hello")

    def test_big_endian_legacy_dat_and_export_bounds(self):
        data = script(">",global_data=b"00000042:Here;\r\n00000045:There;\r\n",name=b"TEXT_MENU")
        code, first, last = decode(data,"text/en/main.dat",14)
        self.assertEqual((first["key"],last["key"]),("42","45"))
        self.assertEqual(last["text"], "There")
        payload = cl3(">",[(b"TestScript.DAT",data)],legacy=True)
        self.assertEqual(len(list(decode(payload,"testscript.cl3",14))),3)
        bad = bytearray(data)
        pack_into(">I",bad,len(bad)-4,len(bad))
        with self.assertRaises(ValueError):
            list(commands(bad))

    def test_linked_collection_and_directory_validation(self):
        files = [(b"a.CWD", b"CWDL"),(b"b.tid", b"TID!")]
        data = cl3("<",files,links=(1,))
        a,b = decode(data,"effects/main.cl3",2)
        self.assertIn("#1   b.tid",a["fields"])
        self.assertEqual(b["offset"],256+1120+4)
        for pos, value in ((len(data)-28,2),(256+516,0),(256+560+516,1120),(256+520,len(data)),
                           (176,50),(180,1),(184,256),(256+528,0)):
            copy = bytearray(data)
            pack_into("<I", copy, pos, value)
            with self.assertRaises(ValueError):
                directory(copy,2)

    def test_duplicate_main_and_numbered_edition(self):
        data = script()
        initial = cl3("<", [(b"main.DAT",data),(b"Main.dat",data)])
        with self.assertRaises(ValueError):
            list(decode(initial,"skill/00123/main.cl3",2))
        prefix = cl3("<", [(b"00123main.DAT",data)])
        row, = decode(prefix,"skill/00123/main.cl3",4)
        self.assertEqual(row["kind"], "OP")
        with self.assertRaises(ValueError):
            list(decode(prefix,"skill/00124/main.cl3",4))

    def test_viir_entry_without_separator_is_local_to_this_edition(self):
        data = script()
        for prefix in (b"1234", b"00123"):
            archive = cl3("<", [(prefix+b"main.DAT",data)])
            row, = decode(archive,"053/scene.cl3#1",21)
            self.assertEqual(row["kind"], "OP")
            with self.assertRaises(ValueError):
                list(decode(archive,"053/scene.cl3#1",12))
        for prefix in (b"123", b"123456", b"123x"):
            with self.assertRaises(ValueError):
                list(decode(cl3("<", [(prefix+b"main.DAT",data)]),"053/scene.cl3#1",21))
        multi = cl3("<", [(b"1234main.DAT",data),(b"00123_main.DAT",data)])
        with self.assertRaises(ValueError):
            list(decode(multi,"053/scene.cl3#1",21))

    def test_ps3_data_table_keeps_identity_and_width(self):
        raw = pack(">58I", 77,77,*range(56))
        data = script(">",global_data=raw,name=b"GD_ROOT_CHARA")
        op, row = decode(data,"list/main.dat",14)
        self.assertEqual(row["kind"],"GD_ROOT_CHARA")
        self.assertEqual(row["key"],"77")
        self.assertIn("+228   55",row["fields"])
        with self.assertRaises(ValueError):
            list(decode(script(">",global_data=raw[:-4],name=b"GD_ROOT_CHARA"), "list/main.dat",14))

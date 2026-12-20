"""Synthetic ICU locale, Unicode, trie and directory checks for the 4GO reader."""
import struct
from types import SimpleNamespace
import unittest

from donor_icu_names import _algorithm,_expand,_lengths
from donor_icu_resources import Bundle,_zone_rows,icu_rows
from donor_icu_tables import nested,tables
from donor_icu_trie import break_trie,runs,trie2


def header(tag=b"ResB"):
    return struct.pack("<H2sHH",32,b"\xda\x27",20,0)+b"\0\0\2\0"+tag+bytes((2,0,0,0))+bytes(12)


def trie(width):
    block = 520 if width==2 else 0
    data = struct.pack("<I6H",0x54726932,width==4,2080,9,0,0,32)
    return data+struct.pack("<H",block)*2080+struct.pack("<36"+("H" if width==2 else "I"),
                                                          *([3]*32+[5]*4))


def pool(checksum=7):
    return header()+struct.pack("<9I",0x20000000,8,10,10,10,0,2,10,checksum)+b"One\0"


def locale():
    index = struct.pack("<9I",0x50000004,8,9,13,13,1,4,13,7)
    return header()+index+struct.pack("<6H",0,65,0,0,1,0)+struct.pack("<H",1)+b"\0\0"


class UICUTests(unittest.TestCase):
    def test_pooled_table_and_compact_strings(self):
        raw = locale()
        src = SimpleNamespace(rows={"i/pool.res":(0,)},read=lambda _:pool())
        items = list(icu_rows(src,"i/test.res",raw))
        self.assertEqual(items[1]["link"],"i/pool.res")
        self.assertEqual((items[-1]["key"],items[-1]["fields"]),("One",'"A"'))
        self.assertEqual(next(Bundle(pool()).pool_rows())["text"],"One")
        with self.assertRaises(ValueError):
            Bundle(raw).attach(Bundle(pool(6)))
        with self.assertRaises(ValueError):
            list(icu_rows(SimpleNamespace(rows={}),"i/test.res",raw))

    def test_bad_resource_bounds_and_cycles(self):
        with self.assertRaises(ValueError):
            Bundle(pool()[:-1])
        bundle = Bundle(pool())
        with self.assertRaises(ValueError):
            list(bundle.items(bundle.root,(),(bundle.root,)))
        with self.assertRaises(ValueError):
            list(bundle.items(0x6000000f))
        with self.assertRaises(ValueError):
            bundle._key(1)

    def test_timezone_mixed_widths(self):
        base = ("Zones","0")
        directory = {("Names","0"):"Zone",(*base,"transPre32"):(-1,0),
                     (*base,"trans"):(0,),(*base,"transPost32"):(1,0),
                     (*base,"typeOffsets"):(3600,0,3600,3600)}
        args = directory,(*base,"typeMap"),5
        row, = _zone_rows(*args,b"\0\1\0")
        self.assertIn("1970-01-01T00:00:00Z",row["fields"])
        self.assertIn("DST +3600",row["fields"])
        for bad in (b"\0\1",b"\0\2\0"):
            with self.assertRaises(ValueError):
                list(_zone_rows(*args,bad))

    def test_trie2_both_widths_and_corrupt_index(self):
        for width in (2,4):
            raw = bytearray(trie(width))
            self.assertEqual(list(runs(trie2(raw))),[(0,65535,3),(65536,0x10ffff,5)])
            struct.pack_into("<H",raw,16,65535)
            with self.assertRaises(ValueError):
                trie2(raw)

    def test_break_trie_and_missing_transitions(self):
        data = struct.pack("<4I",0x54726965,0x225,2080,32)+struct.pack("<H",520)*2080+b"\0\0"*32
        self.assertEqual(list(runs(break_trie(data))),[(0,0x10ffff,0)])
        with self.assertRaises(ValueError):
            break_trie(data[:-2])
        with self.assertRaises(ValueError):
            list(tables("Brk ",bytes(128),0))

    def test_name_dictionary_and_algorithmic_composition(self):
        dictionary = [0xffff]*512
        dictionary[1] = 0xfffe
        dictionary[258] = "Example"
        self.assertEqual(_expand(b"\1\2!",dictionary),"Example!")
        with self.assertRaises(ValueError):
            _expand(b"\1",dictionary)
        self.assertEqual(_lengths(bytes(16),0,16),(16,[0]*32))
        raw = struct.pack("<IIBBH2H",32,35,1,2,27,2,2)+b"Ex\0A\0B\0C\0D\0"
        _,_,_,items = _algorithm(raw,0,0)
        self.assertIn("U+0023   ExBD",list(items)[-1]["fields"])
        with self.assertRaises(ValueError):
            _algorithm(raw[:-1],0,0)

    def test_collation_settings_and_unknown_binary(self):
        raw = header(b"UCol")+struct.pack("<II",2,123)
        row, = nested(raw,80,"test/%%CollationBin")
        self.assertEqual(row["offset"],112)
        self.assertIn("123",row["fields"])
        with self.assertRaises(ValueError):
            list(nested(raw,80,"test/Other"))
        with self.assertRaises(ValueError):
            list(tables("Nrm2",bytes(64),0))


if __name__=="__main__":
    unittest.main()

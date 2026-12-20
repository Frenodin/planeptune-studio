"""Synthetic VII PAC and facial event records. No game installation required."""
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))

from donor_cl3 import entry_point
from donor_data import indexed_data
from donor_data_vii import events, itom, tables
from donor_embedded_media import BASE, child, token
from rebirth import ARC_BASE, CPK_BASE, Install


class ViiDataTests(unittest.TestCase):
    def install(self, cpk=False):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root/"Steam_appid.txt").write_text("282900" if cpk else "460120", "ascii")
        base = root/("data/GAME200000.pac" if cpk else "CONTENTS/GAME00000.pac")
        base.parent.mkdir()
        (root/"DLC").mkdir()
        dlc = root/"DLC"/"One00000.pac"
        base.write_bytes(bytes(320))
        dlc.write_bytes(bytes(640))
        def index(source, paths):
            for path in paths:
                if path == base:
                    yield path,b"0\tmodel/same.ism2\t4\t4\t308\n"
                elif cpk:
                    yield path,(b"0\tdl01.cpk\t10\t128\t596\n1\tmodel/same.ism2\t4\t4\t606\n"
                                b"131072\tdl01.cpk/model/same.ism2\t4\t4\t104\n"
                                b"131073\tdl01.cpk/skill/main.cl3\t4\t18\t112\n")
                else:
                    yield path,(b"0\tcontents.arc\t10\t128\t596\n1\tmain.inf\t4\t4\t606\n"
                                b"65538\tmodel/same.ism2\t4\t4\t104\n65539\tmodel/new.ism2\t4\t4\t112\n")
        with patch.object(Install, "index_archives", index):
            return Install(base, root)

    def test_explicit_dlc_member_keeps_base_and_physical_count(self):
        source = self.install()
        archive = "DLC/One00000.pac"
        self.assertEqual(source.tables[archive]["entries"], 2)
        self.assertEqual(source.choose("model/same.ism2").index, 0)
        self.assertEqual(source.choose("model/same.ism2", archive).index, ARC_BASE+2)
        with self.assertRaises(ValueError):
            source.choose("model/new.ism2")
        with patch.object(source, "read", side_effect=AssertionError):
            rows = list(indexed_data(source, archive, "contents.arc", 0))
            self.assertEqual([(r["key"], r["offset"]) for r in rows], [("65538",104), ("65539",112)])
            with self.assertRaises(ValueError):
                indexed_data(source, archive, "contents.arc", 1)

    def test_explicit_cpk_namespace_and_compressed_size(self):
        source = self.install(cpk=True)
        archive = "DLC/One00000.pac"
        self.assertEqual(source.tables[archive]["entries"], 2)
        self.assertEqual(source.choose("model/same.ism2").index,0)
        self.assertEqual(source.choose("model/same.ism2",archive).index,1)
        self.assertEqual(source.choose("dl01.cpk/model/same.ism2",archive).index,CPK_BASE)
        with patch.object(source,"read",side_effect=AssertionError):
            rows = list(indexed_data(source,archive,"dl01.cpk",0))
            self.assertEqual([r["key"] for r in rows],["131072","131073"])
            self.assertIn("4 → 18 B",rows[1]["fields"])
            with self.assertRaises(ValueError):
                indexed_data(source,archive,"dl01.cpk",1)
        entry = child(archive,rows[1]["text"],CPK_BASE+1, 5, "a.acb", 9)
        self.assertEqual(entry.index,BASE+(CPK_BASE+1)*1024+5)
        with self.assertRaises(ValueError):
            child(archive,"skill/main.cl3",CPK_BASE+1,5,"a.acb",9)

    def test_cpk_placeholder_is_not_an_archive(self):
        parent = SimpleNamespace(index=0,dlc=True,size=5)
        source = SimpleNamespace(game=3,choose=lambda *args:parent,read=lambda _: b"dummy")
        row, = indexed_data(source,"DLC/One.pac","dl01.cpk",0)
        self.assertEqual(row["text"],"dummy")
        source.read = lambda _: b"other"
        with self.assertRaises(ValueError):
            indexed_data(source,"DLC/One.pac","dl01.cpk",0)

    def test_old_sound_ids_and_separate_arc_range(self):
        self.assertEqual(token(17, 7), BASE + 17*1024+7)
        row = child("DLC/One.pac","skill/1/main.cl3",65541,14,"sound.acb",88)
        self.assertEqual(row.index,603984910)
        for archive, index in (("CONTENTS/Game.pac",65541), ("DLC/One.pac",65536), ("DLC/One.pac",131072)):
            with self.assertRaises(ValueError):
                child(archive, "asset.cl3", index, 14, "x.acb", 88)

    def test_scripts_use_only_the_two_verified_skill_aliases(self):
        files = [SimpleNamespace(name="00001_main.DAT")]
        for n in ("41012", "45107"):
            self.assertEqual(entry_point(files, f"skill/{n}/main.cl3", 4), 0)
        for path, game in (("skill/41012/main.cl3", 5), ("skill/41013/main.cl3", 4),
                           ("event/41012/main.cl3", 4)):
            with self.assertRaises(ValueError):
                entry_point(files, path, game)
        with self.assertRaises(ValueError):
            entry_point(files*2,"skill/41012/main.cl3",4)

    def test_database_manifest_scoped_to_its_own_name(self):
        raw = b'#database_en012.cl3\r\n\t{\r\n\t"database_en012/dbItem.gbin"\r\n\t}'
        path = "system/database_en012.txt"
        row, = tables(raw, path)
        self.assertEqual(row["text"], "database_en012/dbItem.gbin")
        self.assertEqual(raw[row["offset"]:][:8], b"database")
        with self.assertRaises(ValueError):
            list(tables(raw, path.replace("012","013")))
        with self.assertRaises(ValueError):
            list(tables(raw.replace(b"dbItem",b"../dbItem"), path))
        self.assertIsNone(tables(raw, "other.txt"))

    def test_sd_h_byte_order_and_packed_boundaries(self):
        for order in ("<", ">"):
            header = b"SD_H1.00" + struct.pack(order+"5I",2, 7,28, 5,44)
            raw = header+struct.pack(order+"IHHffIHH16s16s",1,22,23,1.,2.,1,1,2,b"L",b"R")
            rows = list(events(raw))
            self.assertEqual([(r["key"],r["offset"]) for r in rows],[("7.0",32),("5.0",48)])
            self.assertIn("L", rows[1]["text"])
            for bad in (raw[:-1],raw+b"\0",raw[:32]+struct.pack(order+"HHf",22,23,float("inf"))+raw[40:]):
                with self.assertRaises(ValueError):
                    list(events(bad))

    def test_itom_skips_padding_and_stops_before_surface_data(self):
        raw = bytearray(128 + 20*260 + 4)
        struct.pack_into("<4s12xI28xI",raw,0,b"ITOM",39,13424)
        for i in range(20):
            struct.pack_into("<Iff",raw,128+260*i,1,.25,.5)
        rows = list(itom(raw))
        self.assertEqual(len(rows),20)
        self.assertEqual(rows[-1]["offset"],132+19*260)
        self.assertIn("0.25",rows[-1]["text"])
        struct.pack_into("<I",raw,128,33)
        with self.assertRaises(ValueError):
            list(itom(raw))
        with self.assertRaises(ValueError):
            list(itom(raw[:-8]))


if __name__ == "__main__":
    unittest.main()

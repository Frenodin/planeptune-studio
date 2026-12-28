"""Marker tables, paired motion IDs and unusual CL3 layouts."""
import math
import os
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from donor_data import decode, read
from donor_scope import data_rows, supported
from motion_channels import read as tracks
from test_donor_cl3_children import collection, source, triangle
from test_motion_channels import fixture


def sdh(*groups, order="<", version=b"1.00"):
    body = bytearray()
    headers = bytearray()
    for tag, count, data in groups:
        pos = 12+8*len(groups)+len(body)
        headers += struct.pack(order+"II", tag, pos)
        body += struct.pack(order+"I", count)+data
    return bytes(b"SD_H"+version+struct.pack(order+"I", len(groups))+headers+body)


def console(entries, game=15):
    paths = {name: (idx+90, idx+30, 0, len(raw), len(raw)) for idx, (name, raw) in enumerate(entries.items())}
    return SimpleNamespace(game=game, archives={"game": Path("GAME.CPK")},
                           table=lambda _: paths, read=lambda _, path: entries[path])


class Scope(unittest.TestCase):
    def test_nested_motion_is_opened_by_directory_index(self):
        for order, language in ((">", "ru"), ("<", "en")):
            table = sdh((9, 1, struct.pack(order+"HHII", 20, 0, 5, 1)),
                        (5, 1, struct.pack(order+"HH16s16s", 3, 8, b"WA00_LOW", b"WA00_TOP")),
                        (7, 1, struct.pack(order+"HHff", 5, 2, 1.0, 2.0)), order=order)
            sub = collection(("m001.ism2", fixture(order), []), ("s001.bin", table, []),
                             ("m001.ism2", fixture(order, fps=60), []), ("s001.bin", table, []))
            raw = collection(("child.cl3", sub, []))
            path = "skill/item.cl3"
            with patch.dict(os.environ, {"SVS_EDITOR_LANG": language}), \
                    patch("rebirth_build.open_donor", return_value=source(raw)):
                rows = read("", "", 4, "test.pac", path, 54)
                self.assertEqual([r["key"] for r in rows if r["kind"] == "SCOPE_DATA"], ["0.1", "0.3"])
                clip, effect, names, mark = read("", "", 4, "test.pac", path+"@data/0.3.bin", 54)
                self.assertEqual((clip["mediaIndex"], clip["mediaArchive"], clip["link"]),
                                 (54, "test.pac", path+"@model/0.2.ism2"))
                result = tracks("", "", 4, "test.pac", clip["link"], 54, clip["key"])
                self.assertAlmostEqual(result["step"], 1/60)
                self.assertEqual(effect["text"], "20   0   5   1")
                self.assertEqual(names["kind"], "SCOPE_NAMES")
                self.assertEqual(names["text"], "3 … 8   ·   WA00_LOW → WA00_TOP")
                self.assertEqual((mark["key"], mark["offset"]), ("7.0", len(table)-12))
                self.assertIn("Marker 5" if language == "en" else "Метка 5", mark["text"])
                self.assertIn("Code 2" if language == "en" else "Код 2", mark["text"])

    def test_parallel_weapon_lists_and_invalid_names(self):
        table = sdh((1, 1, bytes(4)))
        for count in (2, 4, 14):
            clips = [(f"{100+i}.ism2", fixture(">"), []) for i in range(count)]
            markers = [(f"{100+i}.bin", table, []) for i in range(count)]
            raw = collection(*clips, *markers)
            rows = list(decode(raw, "skill/item.cl3", 4))
            self.assertTrue(all(x["kind"] == "SCOPE_DATA" for x in rows[count:]))
            path = f"skill/item.cl3@data/{2*count-1}.bin"
            first, _ = data_rows(source(raw), "test.pac", path, 54)
            self.assertEqual(first["link"], f"skill/item.cl3@model/{count-1}.ism2")
            broken = collection(*clips, ("800.bin", table, []), *markers[1:])
            with self.assertRaises(ValueError):
                list(data_rows(source(broken), "test.pac", path, 54))

    def test_unrelated_or_wrong_member_never_opens(self):
        for motion, name, table in ((triangle(), "s001.bin", sdh()),
                                    (fixture(">"), "s002.bin", sdh()),
                                    (fixture(">"), "s001.bin", bytes(652)),
                                    (fixture(">"), "s001.bin", b"SD_H2.00"+bytes(4))):
            raw = collection(("m001.ism2", motion, []), (name, table, []))
            self.assertEqual(list(decode(raw, "skill/item.cl3", 4))[-1]["kind"], "CL3")
            for suffix in ("1", "01", "0", "2", "1.0", "../1"):
                with self.assertRaises(ValueError):
                    list(data_rows(source(raw), "test.pac", "skill/item.cl3@data/"+suffix+".bin", 54))

    def test_original_mk2_slot_ids_and_numbered_sibling(self):
        base = "MODEL/CHARA/005/"
        path = base+"SCOPE/001.bin"
        motion = base+"MOTION/001.ism2"
        for size in (396, 428, 652):
            raw = bytearray(size)
            if size == 652:
                struct.pack_into(">HHffHHff", raw, 412, 32, 148, 2, 2, 65535, 0, -1, -1)
            s = console({path: raw, motion: fixture(">")})
            with patch.dict(os.environ, {"SVS_EDITOR_LANG": "en"}):
                result = list(data_rows(s, "GAME.CPK", path+"#90", 30))
            clip = result[0]
            self.assertEqual((clip["mediaIndex"], clip["link"], clip["key"]), (31, motion+"#91", "motion.ism2"))
            self.assertEqual(result[1]["key"], "0.0")
            self.assertEqual(len(result), {396: 27, 428: 35, 652: 51}[size])
            if size == 652:
                entry = next(r for r in result if r["key"] == "412.0")
                self.assertIn("Code 32", entry["text"])
                self.assertIn("Marker 148", entry["text"])
                self.assertEqual(next(r for r in result if r["key"] == "412.1")["kind"], "SCOPE_SLOT")
            with self.assertRaises(ValueError):
                list(data_rows(s, "GAME.CPK", path+"#30", 90))
            alone = console({path: raw, motion.replace("005", "006"): fixture(">")})
            info = next(data_rows(alone, "GAME.CPK", path+"#90", 30))
            self.assertEqual(info["kind"], "SCOPE_INFO")
            self.assertNotIn("link", info)

    def test_matching_archive_and_byte_identity(self):
        path = "MODEL/CHARA/171/SCOPE/001.bin"
        target = "MODEL/CHARA/171/MOTION/001.cl3"
        table = sdh((3, 1, bytes(4)))
        for same in (True, False):
            raw = collection(("001.ism2", fixture("<"), []),
                             ("001.bin", table if same else table[:-1]+b"\1", []))
            s = console({path: table, target: raw}, game=17)
            info = next(data_rows(s, "GAME.CPK", path+"#90", 30))
            self.assertEqual(info.get("link"), target+"#91@model/0.ism2" if same else None)
        pac = "model/chara/171/scope/001.bin"
        record = SimpleNamespace(archive="dlc.pac", name=pac, index=70, size=len(table))
        other = SimpleNamespace(archive="base.pac", name="model/chara/171/motion/001.cl3", index=54)
        donor = SimpleNamespace(game=1, entries={other.name: [other]}, choose=lambda *_: record, read=lambda _: table)
        self.assertNotIn("link", next(data_rows(donor, "dlc.pac", pac, 70)))

    def test_loose_vii_is_never_guessed(self):
        path = "model/chara/011/motion/s001.bin"
        table = sdh((10, 1, b"\x08\0"))
        ref = SimpleNamespace(archive="game.pac", name=path, index=2, size=len(table))
        s = SimpleNamespace(game=4, entries={path: [ref]}, choose=lambda *_: ref, read=lambda _: table)
        info, marker = data_rows(s, "game.pac", path, 2)
        self.assertNotIn("link", info)
        self.assertEqual(marker["text"], "8")
        self.assertFalse(supported(3, path))
        self.assertFalse(supported(12, "model.cl3@data/1.bin"))

    def test_empty_legacy_table_and_trailing_bytes(self):
        def open_table(table):
            raw = collection(("001.ism2", fixture(">"), []), ("001.bin", table, []))
            return list(data_rows(source(raw), "test.pac", "skill/item.cl3@data/1.bin", 54))
        self.assertEqual(len(open_table(sdh())), 1)
        self.assertEqual(len(open_table(bytes(652))), 51)
        ff = b"\xff"*4
        for data in (sdh((1, 1, bytes(40)), order=">"), sdh((2, 1, bytes(24))),
                     sdh((9, 1, bytes(24)), version=ff), sdh((1, 1, bytes(96)), version=ff),
                     sdh((1, 2, bytes(8)+struct.pack("<4I", 6, 68, 2, 76)+bytes(44)), version=ff)):
            rows = open_table(data)
            self.assertEqual(rows[-1]["kind"], "SCOPE_EXTRA")
            self.assertEqual(rows[-1]["offset"], rows[-2]["offset"]+struct.calcsize(rows[-2]["fields"].split("\n")[0].split()[-1]))
        for bad in (sdh()+b"x", sdh((1, 1, bytes(3))), sdh((1, 2, bytes(40))),
                    sdh((1, 1, bytes(39)+b"x")), sdh((3, 1, bytes(4)), (3, 1, bytes(4))),
                    sdh((2, 1, struct.pack("<HHf", 0, 0, math.nan))),
                    sdh((1, 1, bytes(64)), version=ff), sdh((8, 1, bytes(4))),
                    sdh((1, 1, bytes(4)))[:16]+b"\xff"*4+bytes(8)):
            with self.assertRaises(ValueError):
                open_table(bad)


if __name__ == "__main__":
    unittest.main()

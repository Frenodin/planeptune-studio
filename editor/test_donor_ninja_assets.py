"""Synthetic Ninja Wars package, shader, texture and CAT fixtures."""
import unittest
from struct import pack, pack_into
from types import SimpleNamespace

import donor_ninja_assets as assets
import donor_ninja_binary as binary
import donor_ninja_physics as physics
import donor_ninja_motion_data as motion
import donor_ninja_shader as shader


def package(tag, items):
    header = pack("<32sI", tag, len(items))
    directory = bytearray()
    payload = bytearray()
    for title, part in items:
        directory += pack("<64sII", title, 36 + len(items)*72 + len(payload), len(part))
        payload += part
    return header + directory + payload


def dxbc(pieces):
    start = 32 + 4*len(pieces)
    offsets = bytearray()
    body = bytearray()
    for title, data in pieces:
        offsets += pack("<I", start+len(body))
        body += pack("<4sI", title, len(data)) + data
    return pack("<4s16x3I", b"DXBC", 1, start+len(body), len(pieces)) + offsets + body


class Tests(unittest.TestCase):
    def test_ttex_bgra(self):
        raw = pack("<4s12I", b"TTEX", 256, 1, 20, 0, 87, 2, 1, 8, 1, 1, 8, 0) + bytes(range(8))
        im, _ = assets.pixels(raw)
        self.assertEqual(im.getpixel((1, 0)), (6, 5, 4, 7))
        with self.assertRaises(ValueError):
            assets.pixels(raw[:-1])

    def test_gnf_rectangular_morton(self):
        raw = bytearray(256 + 128*8)
        pack_into("<4s11I", raw, 0, b"GNF ", 248, 0x80102, len(raw), 0, 35 << 20,
                  63 | 31 << 14, 13 << 20, 63 << 13, 0, 0, len(raw)-256)
        for j in (1, 2, 7, 64):
            pack_into("<H", raw, 256+j*8, 0xF800)
        im, _ = assets.pixels(raw)
        self.assertEqual(im.size, (64, 32))
        self.assertEqual({(x, y) for x in range(16) for y in range(8)
                          if im.getpixel((4*x, 4*y))[0]}, {(1, 0), (0, 1), (3, 1), (8, 0)})
        pack_into("<I", raw, 28, 12 << 20)
        with self.assertRaises(ValueError):
            assets.pixels(raw)

    def test_header_only(self):
        raw = bytearray(284)
        pack_into("<7I", raw, 0, 1, 1, 0, 256, 256, 6, 1)
        pack_into("<7I", raw, 256, 0, 1, 6, 256, 0, 256, 0)
        self.assertEqual(assets.data_rows(raw, 0, "test.cat", None)[0]["kind"], "CAT")
        raw[-1] = 1
        with self.assertRaises(ValueError):
            assets.data_rows(raw, 0, "test.cat", None)

    def test_tmo_aux_only(self):
        raw = bytearray(84)
        pack_into("<4s", raw, 0, b"tmo1")
        pack_into("<10I", raw, 20, 64, 68, 80, 1, 1, 64, 0, 0, 0, 0)
        pack_into("<HHIIIHH", raw, 64, 3, 0, 7, 0, 1, 2, 55)
        rows = list(motion._tmo(raw, 900, "held"))
        self.assertEqual([x["kind"] for x in rows], ["TMO1", "TMO_EVENT"])
        self.assertIn("[[2,55]]", rows[1]["fields"])
        self.assertEqual(rows[1]["offset"], 968)
        pack_into("<I", raw, 76, 2)
        with self.assertRaises(ValueError):
            list(motion._tmo(raw, 900, "held"))

    def test_nested_directory(self):
        inner = package(b"actadj_orig", [(b"e", b"_cso_3_-12\r\nxyz"),
                                         (b"m", b'_csv0,t\n1,"A,B"\n')])
        raw = package(b"actadj_pkg", [(b"actor", inner)])
        rows = list(motion.data_rows(raw, 0, "a.tadjpkg",
                                     SimpleNamespace(_structured_paths={"a.tactpkg": ["a.tactpkg"]})))
        self.assertEqual([r["kind"] for r in rows], ["PACKAGE", "PKG_ENTRY", "PACKAGE",
                                                   "PKG_CSO", "PKG_ENTRY", "PKG_CSV", "PKG_CSV"])
        self.assertEqual(rows[0]["link"], "a.tactpkg")
        self.assertIn("id = -12", rows[3]["fields"])
        self.assertIn("A,B", rows[-1]["fields"])
        with self.assertRaises(ValueError):
            list(motion.data_rows(raw[:-1], 0, "a.tadjpkg", None))

    def test_reflection_and_program(self):
        rdef = bytearray(144)
        pack_into("<7I4s", rdef, 0, 1, 32, 0, 32, 0, 0, 112, b"RD11")
        pack_into("<6I", rdef, 32, 117, 1, 56, 16, 0, 0)
        pack_into("<10I", rdef, 56, 123, 0, 16, 0, 96, 0, 0, 0, 0, 0)
        pack_into("<6HI", rdef, 96, 1, 3, 1, 4, 0, 0, 0)
        rdef[112:] = b"test\0color\0tint\0"
        sign = pack("<8I", 1, 8, 32, 0, 1, 3, 1, 0x707) + b"POS\0"
        shader_raw = dxbc([(b"RDEF", rdef), (b"ISGN", sign),
                           (b"SHEX", pack("<3I", 0x10050, 3, 1 << 24 | 62))])
        raw = pack("<4s4I12x4s4I12x", b"TSHD", 1, 1, 32, 64, b"TEST", 0, 0, 64,
                   len(shader_raw)) + shader_raw
        rows = list(shader.data_rows(raw, 40, "test"))
        self.assertEqual([r["kind"] for r in rows], ["TSHD", "DXBC", "RDEF", "CBUFFER", "UNIFORM",
                                                     "DXBC", "ISGN", "DXBC", "SHEX"])
        self.assertIn("color.tint", rows[4]["text"])
        self.assertIn("POS0", rows[6]["text"])
        self.assertIn("VS 5.0", rows[-1]["text"])
        with self.assertRaises(ValueError):
            list(shader.data_rows(raw[:-1], 40, "test"))
        with self.assertRaises(ValueError):
            list(shader.data_rows(dxbc([(b"SHEX", pack("<3I", 0x50, 3, 0))]), 40, "empty"))

    def test_tutorial_uses_source_image_number_and_language(self):
        labels = {100: ["jaJP   A"], 200: ["enUS   B", "jaJP   C"], 300: ["jaJP   D", "enUS   E"]}
        table = SimpleNamespace(labels=lambda key: labels.get(key, ()))
        path = "ui/en/swap/intro.cat"
        src = SimpleNamespace(_ninja_text=table,
                              _structured_paths={path: [path+"/6#1", path+"/6#3"]})
        raw = pack("<I32s6I", 123, b"ui/swap/intro.cat", 0, 1, 100, 2, 200, 300)
        out = list(binary.data_rows(raw, 80, "binary/Tutorial/tutorial.cat/0#1", src))
        self.assertEqual(len(out), 5)
        self.assertEqual(out[1]["link"], path+"/6#3")
        self.assertIn('text = "E"', out[1]["fields"])
        self.assertIn('title = "C"', out[3]["fields"])
        self.assertNotIn("link", out[3])

    def test_skill_typed_commands_and_tail(self):
        raw = pack("<4I32sffI", 1, 42, 18, 0, b"PlayDemo", 1, 12, 3)
        raw += pack("<2If3I2I32s", 1, 9, 0.125, 2, 10, 1, 3, 11, b"guess")
        target = "mot/demo/jp/guess.tdemopkg"
        src = SimpleNamespace(_structured_paths={target: [target]})
        out = list(binary.data_rows(raw+b"tail", 100, "binary/Game/SkillData.cat/0#12", src))
        self.assertEqual([x["kind"] for x in out], ["SKILL", "SKILL_CMD", "SKILL_DEMO", "UNUSED"])
        self.assertIn("0.125", out[1]["fields"])
        self.assertEqual(out[2]["link"], target)
        self.assertEqual(out[3]["offset"], 100+len(raw))
        with self.assertRaises(ValueError):
            list(binary.data_rows(raw[:-1], 0, "binary/Game/SkillData.cat/0#12", src))

    def test_adv_offsets_and_inactive_tail(self):
        title = b"sample"
        target = "binary/Adv/tsc/sample.tsc"
        raw = pack("<I12x4I24s24sI48x", 1, 0, 1, 52, 0, title, title, 13)
        src = SimpleNamespace(_structured_paths={target.lower(): [target]})
        out = list(binary.data_rows(raw+b"past", 7, "binary/Adv/AdvParam.cat/0#0", src))
        self.assertEqual(out[1]["offset"], 39)
        self.assertEqual(out[1]["link"], target)
        self.assertIn("[13]", out[1]["fields"])
        self.assertNotIn("link", out[2])
        self.assertEqual(out[3]["kind"], "UNUSED")
        with self.assertRaises(ValueError):
            list(binary._adv_scripts(raw[:24]+pack("<I", 55)+raw[28:]))

    def test_physics_global_chain_indices(self):
        name = "binary/Physics/cate/sample.cat/0#0"
        raw = bytearray(1884+36+16)
        pack_into("<9I", raw, 0, 100, 0, 3, 1, 2, 1884, 1920, 1, 2)
        pack_into("<8H", raw, 1920, 0, 0, 1, 1, 1, 0, 1, 1)
        out = list(physics.data_rows(raw, 27, name, None))
        self.assertEqual([v["kind"] for v in out[-4:]], ["PHYS_JOINT"]*3+["PHYS_EDGE"])
        self.assertEqual(out[-1]["offset"], 1947)
        self.assertIn("0.0 → 1.1", out[-1]["text"])
        pack_into("<H", raw, 1926, 2)
        with self.assertRaises(ValueError):
            list(physics.data_rows(raw, 27, name, None))

    def test_real_volume_and_empty_table(self):
        name = "binary/Physics/cate/sample.cat/0#1"
        raw = pack("<IhHII7fI", 1, -1, 0, 7, 11, 12, 1, 2, 3, 4, 5, 6, 9)
        row, = physics.data_rows(raw, 19, name, None)
        self.assertEqual(row["offset"], 23)
        self.assertIn("radius = 12.0", row["fields"])
        self.assertIn("[4.0,5.0,6.0]", row["fields"])
        empty, = physics.data_rows(pack("<I", 0), 19, name, None)
        self.assertEqual(empty["text"], "0")


if __name__ == "__main__":
    unittest.main()

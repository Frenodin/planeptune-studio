"""Synthetic PS3 COLLADA, input-event and Maya fixtures."""
from pathlib import Path
from struct import pack, pack_into
from types import SimpleNamespace
import unittest
import zlib

import numpy as np
import donor_legacy_pssg as pssg
import donor_pssg_channels as tracks
import donor_ps3_assets as tables
import donor_ps3_dae as dae


def mhf():
    raw = bytearray(192)
    pack_into(">4s4s6I", raw, 0, b"MHF\0", b"1.00", 1 << 24, 0, len(raw), 0, 0, 0)
    pack_into(">4sII4s4I", raw, 32, b"MHF\0", 0, 32, b"1.00", 160, 1, 0, 0)
    pack_into(">4I", raw, 64, 0, 35 << 8, 80, 1)
    pack_into(">4s7I", raw, 80, b"MHFD", 0, 32, 112, 1, 0, 0, 0)
    pack_into(">IIfI64s", raw, 112, 0, 35, 7.5, 0x01000020, b"slot")
    return raw


class Input(unittest.TestCase):
    def test_paired_event(self):
        actual, = tables._mhf(mhf())
        expected, = tables._timing_text(b'35,"slot",7.5,0x01000020;\r\n')
        self.assertEqual(actual, (112, 35, 7.5, 0x01000020, "slot", 0))
        self.assertEqual(actual[1:5], expected[1:5])

    def test_mismatched_motion_position_and_extent(self):
        for offset in (16, 68, 72, 76, 80, 96, 112, 116):
            raw = mhf()
            raw[offset+3] ^= 1
            with self.assertRaises(ValueError):
                list(tables._mhf(raw))
        with self.assertRaises(ValueError):
            list(tables._timing_text(b'3,"x",nan,0xFF;'))

    def test_differing_text_keeps_its_own_frame(self):
        folder = "Unit/1/"
        table = {folder+"input.txt":(1, 11), folder+"input.mhf":(2, 22)}
        source = SimpleNamespace(table=lambda _:table, read=lambda *_:mhf())
        head, event = tables._events(source, "obj", folder+"input.txt", b'5,"",4.0,0x01;')
        self.assertIn("pairedEventsEqual = false", head["fields"])
        self.assertEqual(head["link"], folder+"input.mhf#2")
        self.assertEqual(event["kind"], "MHF_MARK")
        self.assertIn("frame = 4.0", event["fields"])
        self.assertNotIn("link", event)

    def test_swatches(self):
        key = "a.mb.swatches"
        img = b"MayaIcons\0\0\0\2Swatches" + pack(">I3H2s", 1, 2, 2, 1, b"R ") + b"x1" + bytes(range(8))
        source = SimpleNamespace(game=14, archives={"object":Path("object.cpk")},
                                 table=lambda _:{key:(7, 31, 0, len(img), len(img))}, read=lambda *_:img)
        info = {}
        im = tables.image(source, "object.cpk", key+"#7", 31, info=info)
        self.assertEqual((im.size, im.getpixel((1, 0))), ((2, 1), (4, 5, 6, 7)))
        self.assertEqual(info["layers"], 1)
        with self.assertRaises(ValueError):
            list(tables._swatches(img[:-1]))
        with self.assertRaises(ValueError):
            tables.image(source, "object.cpk", key+"#7", 7)
        with self.assertRaises(ValueError):
            tables.image(source, "object.cpk", key+"#7", 31, layer=1)

    def test_indexed_pssg_variants(self):
        path = "3D/Unit/0410/model.PSSG.gz"
        plain = b"PSSG\x00\x00\x00\x00"
        buf = zlib.compress(plain, wbits=31)
        src = SimpleNamespace(read=lambda *_:buf)
        self.assertTrue(tracks.candidate(path+"#144"))
        self.assertTrue(tracks.candidate("3D/Unit/0024/model"))
        self.assertFalse(tracks.candidate("3D/Unit/0025/model"))
        self.assertEqual(pssg.payload(src, "obj_chara", path), plain)
        buf += b"\0"
        with self.assertRaises(ValueError):
            pssg.payload(src, "obj_chara", path)


class Collada(unittest.TestCase):
    def test_dtd_entities_external_and_instructions_disabled(self):
        cases = [
            b'<!DOCTYPE COLLADA SYSTEM "example.dtd"><COLLADA/>',
            b'<!DOCTYPE COLLADA [<!ENTITY x "data">]><COLLADA>&x;</COLLADA>',
            b'<!DOCTYPE COLLADA [<!ENTITY x SYSTEM "example">]><COLLADA>&x;</COLLADA>',
            b'<?connect attr="x"?><COLLADA/>',
            b'<COLLADA>'+b'<x>'*49+b'</x>'*49+b'</COLLADA>',
            b'<COLLADA>'+b'<x/>'*10000+b'</COLLADA>',
            b'<COLLADA value="'+b'x'*4097+b'"/>',
            b'<COLLADA/>\0'
        ]
        for raw in cases:
            with self.assertRaises(ValueError):
                dae._document(raw)

    def test_offsets_and_builtin_entities(self):
        doc, positions = dae._document(b'<COLLADA><source>UV &amp; normal</source></COLLADA>')
        node = doc.find("source")
        self.assertEqual(positions[node], 9)
        self.assertEqual(node.text, "UV & normal")

    def test_corner_indices_and_uv_seam(self):
        raw = b"""<COLLADA><triangles count="2">
          <input semantic="VERTEX" offset="0" source="#xyz"/>
          <input semantic="NORMAL" offset="1" source="#n"/>
          <input semantic="TEXCOORD" offset="2" source="#uv"/>
          <p>0 0 0  1 0 1  2 0 2  0 0 3  2 0 2  1 0 1</p>
        </triangles></COLLADA>"""
        root, _ = dae._document(raw)
        arrays = dict(xyz=np.eye(3), n=np.array([[0, 1, 0]]), uv=np.array([[0,0], [1,0], [0,1], [1,1]]))
        tri = root.find("triangles")
        view, _ = dae._indices(tri, arrays)
        self.assertEqual(view["vertices"].shape, (4, 3))
        faces = view["parts"]["main"]
        a, b = faces[:, 0]
        self.assertTrue(np.array_equal(view["vertices"][a], view["vertices"][b]))
        self.assertFalse(np.array_equal(view["uv"][a], view["uv"][b]))
        tri.find("p").text = tri.find("p").text.replace("0 0 3", "0 0 4")
        with self.assertRaises(ValueError):
            dae._indices(tri, arrays)
        tri.find("input").set("source", "external.dae#xyz")
        with self.assertRaises(ValueError):
            dae._indices(tri, arrays)


if __name__ == "__main__":
    unittest.main()

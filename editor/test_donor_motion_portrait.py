"""Small synthetic MotionPortrait examples, no game files required."""
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from donor_data_vii import itom
from donor_motion_portrait import Portrait, image, supported


def example(version=39, order="<", *, empty=False, extended=False):
    data = bytearray(9600)

    def put(code, at, *values):
        struct.pack_into(order + code, data, at, *values)

    def word(at, value):
        put("I", at, value)

    start, count, stride = (48, 18, 80) if version == 19 else (128, 20, 96)
    data[:4] = b"MOTI" if order == ">" else b"ITOM"
    word(16, version)
    if version != 19:
        word(48, 13416 if version == 37 else 13424)
    for i in range(count):
        put("Iff", start + 260*i, 1, .2, .5)
    put("4f", start + 260*count, .4, .6, .6, .6)
    word(6400, 1)
    data[6416] = 1
    pos = 6416 + stride
    word(pos, 10)
    for i in range(10):
        p = pos + 16 + 64*i
        put("H", p, i)
        uv = (0, 0, 1, 1) if not i else (-1, -1, -1, -1)
        put("12f", p+4, 0, 0, 1, 1, *uv, 0, 0, 1, 1)
    end = pos + 16 + 640 + {19:304, 37:384, 39:416}[version]
    if extended:
        word(end - 64, 1)
        end += 256
    if version != 19:
        word(end - 48, 32)
        word(end - 32, 16)
    word(end, 1)
    at = end + 16
    for j, v in enumerate([0, 0, 1, 1, 4, 0, 4]):
        word(at+16*j, v)
    put("8f", at+112, 0, 0, 1, 0, 1, 1, 0, 1)
    if not empty:
        put("I12x4H", at+160, 4, 0, 1, 2, 3)
        put("I12x6H", at+192, 6, 0, 1, 2, 2, 3, 0)
    return data


class PortraitTests(unittest.TestCase):
    def test_scope_and_slots(self):
        for g in (1, 2, 3, 4, 5, 11, 14, 16, 17):
            self.assertTrue(supported(g, "event/face.MPB#8"))
        self.assertTrue(supported(21, "054/file.itom#123"))
        self.assertTrue(supported(8, "adv/g00/g00_00.cat/9#0"))
        self.assertFalse(supported(8, "adv/g00/g00_00.cat/9#1"))
        self.assertFalse(supported(9, "adv/lipsync_mp.cat/9#0"))
        self.assertFalse(supported(10, "adv/g00/g00_00.cat/9#0"))

    def test_read_sizes_grids_and_faces(self):
        for version, order in ((19, ">"), (37, "<"), (37, ">"), (39, "<")):
            with self.subTest(version=version, order=order):
                data = example(version, order, extended=version == 37)
                p = Portrait(data)
                self.assertEqual(p.ids, list(range(10)))
                self.assertEqual(p.canvas(Image.new("RGBA", (32, 16))), (32, 16))
                mesh, = p.meshes()
                self.assertEqual(mesh["active"].tolist(), [0, 1, 2, 3])
                self.assertEqual(mesh["faces"].tolist(), [[0, 1, 2], [2, 3, 0]])
                rows = list(itom(data))
                self.assertEqual(rows[-1]["kind"], "MP_FACES")
                self.assertEqual(rows[-1]["offset"], mesh["offsets"][-1])

    def test_empty_mesh_and_bad_indices(self):
        mesh, = Portrait(example(empty=True)).meshes()
        self.assertEqual(len(mesh["faces"]), 0)
        data = example()
        mesh, = Portrait(data).meshes()
        data[mesh["offsets"][-1]] = 4
        with self.assertRaises(ValueError):
            list(Portrait(data).meshes())
        with self.assertRaises(ValueError):
            list(Portrait(example()[:7000]).meshes())

    def test_atlas_origin_and_cached_source(self):
        for game, expected in ((8, (3, 4, 7, 255)), (11, (30, 40, 70, 255)),
                               (14, (70, 40, 30, 255)), (21, (7, 4, 3, 255))):
            atlas = Image.new("RGBA", (32, 16), (3, 4, 7, 255))
            atlas.putpixel((0, 15), (30, 40, 70, 255))
            source = SimpleNamespace(game=game)
            info = {}
            with patch("donor_motion_portrait._records", return_value=(example(), atlas)) as read:
                for layer in (0, 1, 2):
                    im = image(source, "test", "face", 42, info=info, layer=layer)
                    self.assertEqual(im.getpixel((0, 0)), expected)
                    self.assertEqual(info["layers"], 3)
                self.assertEqual(read.call_count, 1)
                with self.assertRaises(ValueError):
                    image(source, "test", "face", 42, layer=3)
                with self.assertRaises(ValueError):
                    image(source, "test", "face", 42, level=1)


if __name__ == "__main__":
    unittest.main()

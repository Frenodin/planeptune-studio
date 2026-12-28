"""Original GXT test surfaces. No game installation or artwork required."""
from struct import pack, pack_into
import unittest

from vita_gxt import UnsupportedGXT, decode, probe


def gxt(*images):
    base = 32 + 32 * len(images)
    directory = bytearray()
    data = bytearray()
    for w, h, codec, payload, *options in images:
        layout, mips = options or (0x60000000, 1)
        directory.extend(pack("<6IHHB3x", base + len(data), len(payload), 0xffffffff,
                              0, layout, codec, w, h, mips))
        data.extend(payload)
    return pack("<4s7I", b"GXT\0", 0x10000003, len(images), base, len(data), 0, 0, 0) + directory + data


def solid(rgb565):
    return pack("<HHI", rgb565, 0, 0)


def indexed(images, indices, p4, p8):
    raw = bytearray(gxt(*images))
    raw.extend(b"".join(p4 + p8))
    pack_into("<3I", raw, 16, len(raw) - 32 - 32 * len(images), len(p4), len(p8))
    for i, index in enumerate(indices):
        pack_into("<I", raw, 40 + i * 32, index)
    return raw


class GxtTests(unittest.TestCase):
    def test_packed_channels(self):
        for fmt, pixel, expect in (
            (0x02000000, 0x4321, (17, 34, 51, 68)),
            (0x02001000, 0x4321, (51, 34, 17, 68)),
            (0x02002000, 0x4321, (68, 51, 34, 17)),
            (0x02003000, 0x4321, (34, 51, 68, 17)),
            (0x02004000, 0x0321, (17, 34, 51, 255)),
            (0x04000000, 0x801f, (255, 0, 0, 255)),
            (0x04001000, 0x03e0, (0, 255, 0, 0)),
            (0x04002000, 0xf801, (255, 0, 0, 255)),
            (0x04003000, 0x003e, (255, 0, 0, 0)),
            (0x04006000, 0xf800, (255, 0, 0, 255)),
            (0x07002000, 0x3412, (18, 18, 18, 52)),
            (0x07003000, 0x3412, (52, 52, 52, 18)),
        ):
            with self.subTest(tag=hex(fmt)):
                data = bytes(16) + pack("<H", pixel) + bytes(14)
                raw = gxt((1, 2, fmt, data))
                self.assertEqual(decode(raw).getpixel((0, 1)), expect)
        self.assertEqual(decode(gxt((1, 1, 0x0C007000, b"\1\2\3\4"))).getpixel((0, 0)),
                         (2, 3, 4, 255))

    def test_two_palette_banks(self):
        pal = bytes(v for i in range(256) for v in (i, 25, 45, 255-i))
        raw = indexed([(3, 2, 0x94000000, b"\x21\xf3\x54\xf6"),
                       (2, 1, 0x95001000, b"\xfc\xff")],
                      [1, 0], [bytes(64), pal[:64]], [pal])
        self.assertEqual(probe(raw)["palette"], 1)
        self.assertEqual(decode(raw).getchannel("R").tobytes(), bytes(range(1, 7)))
        self.assertEqual(decode(raw).getpixel((2, 1)), (6, 25, 45, 249))
        meta = {}
        image = decode(raw, layer=1, info=meta)
        self.assertEqual(meta["palette"], 0)
        self.assertEqual(image.getpixel((0, 0)), (45, 25, 252, 3))
        self.assertEqual(image.getpixel((1, 0)), (45, 25, 255, 0))

    def test_p4_swizzled_levels(self):
        pal = bytes(v for i in range(16) for v in (i, 25, 45, 0))
        data = b"\x10\x32\x54\x76\x98\xfa"
        raw = indexed([(4, 2, 0x94004000, data, 0, 3)], [0], [pal], [])
        self.assertEqual(decode(raw).getchannel("R").tobytes(), bytes((0, 2, 4, 6, 1, 3, 5, 7)))
        self.assertEqual(decode(raw, 1).getchannel("R").tobytes(), bytes((8, 9)))
        self.assertEqual(decode(raw, 2).getpixel((0, 0)), (10, 25, 45, 255))

    def test_invalid_palettes(self):
        raw = indexed([(2, 1, 0x94000000, b"\x00")], [0], [bytes(64)], [])
        for offset, value in ((40, 1), (40, 0xffffffff), (20, 0), (20, 2), (24, 0xffffffff), (36, 2)):
            bad = raw.copy()
            pack_into("<I", bad, offset, value)
            with self.subTest(offset=offset, value=value), self.assertRaises(ValueError):
                probe(bad)

    def test_linear_swizzles(self):
        for swizzle, rgba in enumerate(((1, 2, 3, 4), (3, 2, 1, 4), (4, 3, 2, 1), (2, 3, 4, 1))):
            with self.subTest(swizzle=swizzle):
                raw = gxt((3, 2, 0x0C000000 | swizzle << 12, bytes([1, 2, 3, 4]) * 6))
                self.assertEqual(decode(raw).getpixel((2, 1)), rgba)

    def test_linear_pitch_and_masks(self):
        padded = bytes([7, 8, 9] + [0] * 5 + [11, 12, 13] + [0] * 5)
        for tag, expected in ((0x5000, (12, 12, 12, 255)), (0x7000, (255, 255, 255, 12))):
            img = decode(gxt((3, 2, tag, padded)))
            self.assertEqual(img.size, (3, 2))
            self.assertEqual(img.getpixel((1, 1)), expected)

    def test_rgb(self):
        for tag, px in ((0x05000000, b"\x1f\0"), (0x05001000, b"\0\xf8"),
                        (0x98000000, b"\xff\0\0"), (0x98001000, b"\0\0\xff")):
            img = decode(gxt((3, 2, tag, px * 6)))
            self.assertEqual(img.getpixel((2, 1)), (255, 0, 0, 255))

    def test_bc_levels_and_selection(self):
        red = solid(0xf800)
        green = solid(0x07e0)
        blue = solid(0x001f)
        raw = gxt((8, 4, 0x85000000, red + green + blue + green + red, 0, 4),
                  (4, 4, 0x86000000, b"\x77" * 8 + red),
                  (4, 4, 0x87000000, bytes([12]) + bytes(7) + green))
        meta = probe(raw)
        self.assertEqual(meta, dict(codec="GXT · BC1", width=8, height=4, levels=4,
                                    layers=3, layout="Swizzled"))
        self.assertEqual(decode(raw).getpixel((7, 0)), (0, 255, 0, 255))
        self.assertEqual(decode(raw, 1).getpixel((0, 1)), (0, 0, 255, 255))
        self.assertEqual(decode(raw, 3).size, (1, 1))
        info = {}
        self.assertEqual(decode(raw, info=info, layer=1).getpixel((1, 2)), (255, 0, 0, 119))
        self.assertEqual(info, dict(codec="GXT · BC2", levels=1, layers=3, layer=1, layout="Linear"))
        self.assertEqual(decode(raw, layer=2).getpixel((2, 2)), (0, 255, 0, 12))
        for layer, level in ((3, 0), (0, 4), (1, 1), (-1, 0), (0, -1), (0, 0.5)):
            with self.assertRaises(ValueError):
                decode(raw, level=level, layer=layer)

    def test_bc_linear_padded_pitch_and_opaque(self):
        padding = bytes(8)
        row1 = solid(0xf800) + padding
        row2 = solid(0x07e0) + padding
        image = decode(gxt((4, 8, 0x85000000, row1 + row2)))
        self.assertEqual(image.getpixel((2, 7)), (0, 255, 0, 255))
        raw = gxt((4, 4, 0x87004000, bytes(8) + solid(0x001f)))
        self.assertEqual(decode(raw).getpixel((3, 3)), (0, 0, 255, 255))

    def test_swizzled_rectangles(self):
        # Expected storage indices at each output pixel, computed by hand.
        for w, h, expected in ((4, 2, [0, 2, 4, 6, 1, 3, 5, 7]),
                               (2, 4, [0, 2, 1, 3, 4, 6, 5, 7]),
                               (4, 4, [0, 2, 8, 10, 1, 3, 9, 11, 4, 6, 12, 14, 5, 7, 13, 15])):
            raw = gxt((w, h, 0x5000, bytes(range(w*h)), 0, 1))
            self.assertEqual(decode(raw).getchannel("R").tobytes(), bytes(expected))

    def test_matches_existing_bc3_reader(self):
        from donor_legacy_image import native_gxt
        for w, h in ((4, 4), (32, 8), (16, 64)):
            data = bytes((n * 71) % 256 for n in range(w * h))
            raw = gxt((w, h, 0x87000000, data, 0, 1))
            self.assertEqual(decode(raw).tobytes(), native_gxt(raw).tobytes())

    def test_invalid_inputs(self):
        raw = gxt((4, 4, 0x85000000, solid(1), 0, 1),
                  (4, 4, 0x85000000, solid(0)))
        for n in range(len(raw)):
            with self.assertRaises(ValueError):
                probe(raw[:n])
        for offset, fmt, value in ((0, "I", 0), (8, "I", 0), (8, "I", 5000),
                                   (12, "I", 65), (16, "I", 0xffffffff), (32, "I", 95),
                                   (36, "I", 7), (56, "H", 0), (56, "H", 3), (58, "H", 4097),
                                   (60, "B", 0), (60, "B", 4), (64, "I", 96), (64, "I", 105)):
            bad = bytearray(raw)
            pack_into("<"+fmt, bad, offset, value)
            with self.subTest(offset=offset, value=value), self.assertRaises(ValueError):
                decode(bad)
        for offset, value in ((4, 8), (20, 1), (24, 1), (44, 1), (48, 0x40000000), (52, 0x1234)):
            bad = bytearray(raw)
            pack_into("<I", bad, offset, value)
            with self.subTest(offset=offset), self.assertRaises(UnsupportedGXT):
                probe(bad)


if __name__ == "__main__":
    unittest.main()

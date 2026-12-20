"""Synthetic code pages for the original FFU byte orders and pixel formats."""
from pathlib import Path
import struct
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import tempfile
from donor_ffu import Font, font
from donor_image import level_image


def sample(count=65, *, bit=4, order="<", palette=False):
    first = 1064 if palette else 32
    table = first+12
    data = table+8*count
    fmt = 3 if bit == 4 else 1
    stride = 4 if bit == 4 else 1
    tile = b"\xf2\x10\0\0" if bit == 4 else b"\xa0"
    end = data+stride*count
    header = struct.pack(order+"2sHI8B4I", b"UF" if order=="<" else b"FU", 1,count,
                         fmt,3,1,1 if order=="<" else 2,0,0,1,int(palette),end,first,table,data)
    colors = bytearray(first-32)
    if palette:
        colors[:4] = b"\x03\x10\x01\0"
        colors[8+15*4:8+16*4] = b"\x10\x20\x30\x7f"
    ranges = struct.pack(order+"3I",32,32+count,0)
    records = b"".join(struct.pack(order+"BBHI",3,1,stride,i*stride) for i in range(count))
    return header + colors + ranges + records + tile*count


class FontTests(unittest.TestCase):
    def test_cp932_page_cells_and_coverage(self):
        f = Font(sample())
        rows = list(f.rows())
        self.assertIn("A   U+0041",rows[33]["text"])
        self.assertEqual((rows[33]["page"],rows[33]["row"],rows[33]["column"]),(0,4,1))
        self.assertEqual((rows[64]["page"],rows[64]["row"],rows[64]["column"]),(1,0,0))
        meta = {}
        im = f.image(1,meta)
        self.assertEqual((meta["layers"],meta["glyphCount"],im.size),(2,65,(40,24)))
        self.assertEqual([im.getpixel((x,1))[3] for x in range(1,5)],[255,34,17,0])
        self.assertEqual(im.getpixel((6,1))[3],0)
        for page in (-1,2):
            with self.assertRaises(ValueError):
                f.image(page,{})

    def test_big_endian_monochrome_and_palette(self):
        mask = Font(sample(bit=1,order=">")).image(0,{})
        self.assertEqual([mask.getpixel((x,1))[3] for x in range(1,4)],[255,0,255])
        im = Font(sample(palette=True)).image(0,{})
        self.assertEqual(im.getpixel((1,1)),(16,32,48,127))

    def test_utf8_character_and_trailing_word(self):
        raw = bytearray(sample(count=1))
        raw[12] = 1
        struct.pack_into("<2I",raw,32,0xc3a9,0xc3aa)
        raw.extend(b"\x22\x11")
        struct.pack_into("<I",raw,16,len(raw))
        struct.pack_into("<H",raw,46,6)
        f = Font(raw)
        row, = f.rows()
        self.assertEqual(row["text"],"é   U+00E9")
        self.assertIn("+2 B   2211",row["fields"])
        self.assertEqual(f.image(0,{}).getpixel((1,1))[3],255)

    def test_invalid_span_range_and_directory(self):
        raw = sample()
        for pos in (0, 4, 8, 11, 12, 15, 20, 24, 28, 36, 40, 45, 46, 48):
            bad = bytearray(raw)
            bad[pos] = 255
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                Font(bad)
        with self.assertRaises(ValueError):
            Font(raw[:-1])

    def test_cached_selector_still_checks_id_and_archive_change(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = root/"test.pac"
            p.write_bytes(b"v1")
            args = ("test.pac","sample.ffu",17)
            source = SimpleNamespace(game=1,root=root,
                                     choose=lambda name,arc:SimpleNamespace(archive=arc,index=17))
            with patch("donor_model.ism_source",return_value=(sample(),None,None)) as read:
                info,_ = level_image(source,1,*args,0,1)
                self.assertEqual((info["layers"],info["codec"]),(2,"FFU 4 bpp"))
                font(source,*args)
                self.assertEqual(read.call_count,1)
                p.write_bytes(b"version 2")
                font(source,*args)
                self.assertEqual(read.call_count,2)
                with self.assertRaises(ValueError):
                    font(source,args[0],args[1],18)
                with self.assertRaises(ValueError):
                    level_image(source,1,*args,1)


if __name__ == "__main__":
    unittest.main()

"""Set PP_ROOT to the Producing Perfection directory to test local PS Vita metadata."""
import os
from pathlib import Path
from struct import pack, pack_into
import unittest

from vita_sfo import parse_sfo


def sample(*fields):
    keys = bytearray()
    values = bytearray()
    entries = bytearray()
    for name, kind, value in fields:
        capacity = (len(value) + 3) & ~3
        entries.extend(pack("<HHIII", len(keys), kind, len(value), capacity, len(values)))
        keys.extend(name + b"\0")
        values.extend(value.ljust(capacity, b"\0"))
    keys.extend(bytes(-len(keys) % 4))
    key_start = 20 + len(entries)
    return pack("<4sIIII", b"\0PSF", 0x101, key_start, key_start + len(keys), len(fields)) + entries + keys + values


class SfoTests(unittest.TestCase):
    def test_types_and_padding(self):
        title = "ネプテューヌ\nPP"
        raw = sample((b"TITLE", 0x204, title.encode() + b"\0"), (b"FLAGS", 0x404, b"\x01\0\0\x80"),
                     (b"BLOB", 4, b"a\0b"), (b"EMPTY", 0x204, b"\0"))
        self.assertEqual(parse_sfo(raw), {"TITLE": title, "FLAGS": 0x80000001, "BLOB": b"a\0b", "EMPTY": ""})

    def test_bounds(self):
        raw = sample((b"TITLE", 0x204, b"PP\0"), (b"VALUE", 0x404, bytes(4)))
        for length in range(len(raw)):
            with self.subTest(length=length), self.assertRaises(ValueError):
                parse_sfo(raw[:length])
        for offset, fmt, value in [(0, "I", 0), (4, "I", 3), (8, "I", 51), (12, "I", 49),
                                    (12, "I", len(raw) + 1), (16, "I", 0xffffffff),
                                    (20, "H", 1), (20, "H", 12), (24, "I", 5),
                                    (28, "I", 0xffffffff), (32, "I", 0xffffffff),
                                    (44, "I", 8), (48, "I", 0), (63, "B", 88)]:
            data = bytearray(raw)
            pack_into("<" + fmt, data, offset, value)
            with self.subTest(offset=offset, value=value), self.assertRaises(ValueError):
                parse_sfo(bytes(data))

    def test_invalid_fields(self):
        for field in [(b"", 4, b""), (b"\xff", 4, b""), (b"X", 0x999, bytes(4)),
                      (b"X", 0x404, bytes(3)), (b"X", 0x204, b""), (b"X", 0x204, b"abc"),
                      (b"X", 0x204, b"ab\0c\0"), (b"X", 0x204, b"\xff\0"), (b"DUP", 4, b"")]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                parse_sfo(sample((b"DUP", 4, b""), field))

    @unittest.skipUnless(os.environ.get("PP_ROOT"), "Set PP_ROOT to check a local PS Vita copy with six DLC")
    def test_pcse00400(self):
        root = Path(os.environ["PP_ROOT"])
        title_id = "PCSE00400"
        base = parse_sfo((root / "app" / title_id / "sce_sys" / "param.sfo").read_bytes())
        self.assertEqual(base["TITLE_ID"], title_id)
        self.assertEqual(base["TITLE"], "Hyperdimension\nNeptunia PP")
        self.assertEqual(base["CATEGORY"], "gd")
        self.assertEqual(base["APP_VER"], "01.00")
        self.assertEqual(base["CONTENT_ID"], "UP1063-PCSE00400_00-KAMIJIGENIDOLNEP")
        expected = {
            "NEPPCOS000000001": "Neptune's Sweet Swimsuit Set",
            "NEPPCOS000000003": "Noire's Cool Swimsuit Set",
            "NEPPCOS000000005": "Blanc's Smart Swimsuit Set",
            "NEPPCOS000000007": "Vert's Buoyant Swimsuit Set",
            "NEPPCOS000000020": "Nep Doll",
            "NEPPOBJ000000001": "Stage Item Politan",
        }
        for directory, title in expected.items():
            entry = parse_sfo((root / "addcont" / title_id / directory / "sce_sys" / "param.sfo").read_bytes())
            with self.subTest(directory=directory):
                self.assertEqual(entry["TITLE_ID"], title_id)
                self.assertEqual(entry["CATEGORY"], "ac")
                self.assertEqual(entry["TITLE"], title)
                self.assertEqual(entry["CONTENT_ID"], "UP1063-PCSE00400_00-" + directory)


if __name__ == "__main__":
    unittest.main()

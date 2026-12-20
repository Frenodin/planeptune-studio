"""Synthetic @UTF records. Run without game content or an installed SDK."""
import struct
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from cri_tables import utf
from sound_banks import table


def example(text, *, flag=0x72, row_size=4):
    # A defaulted unsigned short next to a variable string pointer.
    strings = b"CueName\0ID\0Name\0" + text + b"\0"
    columns = struct.pack(">BIHBI", flag, 8, 0xffff, 0x5a, 11)
    rows = struct.pack(">I", 16)
    end = 24 + len(columns)
    return struct.pack(">4sIIIIIHHI", b"@UTF", end + len(rows) + len(strings), end,
                       end + 4, end + 4 + len(strings), 0, 2, row_size, 1) + columns + rows + strings


class BankTableTests(unittest.TestCase):
    def test_constant_columns_and_per_bank_encoding(self):
        for encoding, name in (("cp932", "鳥の声"), ("utf8", "雪の音"), ("utf8", "Звук")):
            with self.subTest(encoding=encoding):
                self.assertEqual(table(example(name.encode(encoding))), [{"ID": 65535, "Name": name}])
        with self.assertRaises(UnicodeDecodeError):
            utf(example("鳥の声".encode("cp932")))

    def test_invalid_columns_or_offsets(self):
        for damaged in (example(b"ok", flag=0x22), example(b"ok", row_size=1),
                        example(b"test")[:-4], example(b"test")[:-1]+b"x"):
            with self.subTest(data=damaged), self.assertRaises(ValueError):
                table(damaged)

    def test_empty_bank_and_legacy_type(self):
        self.assertEqual(table(None), [])
        self.assertEqual(table(example(b"Bird", flag=0x32)), [{"ID": 65535, "Name": "Bird"}])


if __name__ == "__main__":
    unittest.main()

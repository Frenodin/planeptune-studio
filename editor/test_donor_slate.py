from struct import pack
import unittest

from donor_slate import code_ranges, unicode_pairs


def cmap(data, encoding=1):
    return pack(">HHHHI", 0,1,3,encoding,12)+data


class SlateTest(unittest.TestCase):
    def test_format_4_segment_and_indirect_lookup(self):
        # A..C has an explicit glyph array. Zero must not be modified by idDelta.
        raw = pack(">7H",4,38,0,4,4,1,0) + pack(">5H",67,65535,0,65,65535)
        raw += pack(">hhHHHHH", -2,1,4,0,12,0,42)
        self.assertEqual(list(unicode_pairs(cmap(raw))),[(65,10),(67,40),(65535,0)])

    def test_format_12_and_non_bmp(self):
        raw = pack(">HHIII3I",12,0,28,0,1,0x10000,0x10001,42)
        self.assertEqual(list(unicode_pairs(cmap(raw,10))),[(0x10000,42),(0x10001,43)])

    def test_reject_out_of_range(self):
        raw = pack(">HHIII3I",12,0,28,0,1,0x10000,0x110000,42)
        with self.assertRaises(ValueError):
            list(unicode_pairs(cmap(raw,10)))

    def test_keep_mapped_ranges(self):
        self.assertEqual(list(code_ranges([3,5,6,7,9,10])), ["U+0003","U+0005…U+0007","U+0009…U+000A"])


if __name__ == "__main__":
    unittest.main()

"""MA data rows must lead to the selected clip in the track inspector."""
import struct
import unittest

from donor_ma_motion import Motions


def controls(order="<", active=1, key=3):
    raw = bytearray(704)
    struct.pack_into(order+"4I", raw, 0, 384, 1, 128, 1)
    struct.pack_into(order+"6i", raw, 384, 512, active, 0, 0, 0, 4)
    struct.pack_into(order+"2I", raw, 512, 576, 2)
    struct.pack_into(order+"i3f", raw, 576, 0, 0, 0, 0)
    struct.pack_into(order+"i3f", raw, 640, key, 1, 2, 3)
    return Motions(raw, order, [(0, len(raw), "Node", "Sample")])


class LayerTracks(unittest.TestCase):
    def test_row_key_opens_clip(self):
        for order in ["<", ">"]:
            with self.subTest(order=order):
                data = controls(order)
                row, = data.rows()
                self.assertEqual(row["kind"], "MA_TRACK")
                clip = data.describe(row["key"])
                self.assertEqual(clip["member"], row["key"])
                self.assertEqual(clip["frames"], 4)
                self.assertEqual(clip["channels"][0]["components"], 3)
                with self.assertRaises(ValueError):
                    data.describe("absent")

    def test_static_layer_has_no_track_row(self):
        self.assertEqual(list(controls(active=0).rows()), [])

    def test_key_outside_clip_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "MA keys"):
            controls(key=4)

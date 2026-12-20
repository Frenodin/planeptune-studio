"""Exercise the native matrix layout and the line-oriented portrait player."""
import io
import json
import struct
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from donor_motion_portrait import Portrait
from donor_portrait_playback import Player, coefficients, serve
from test_donor_motion_portrait import example


def mesh(invalid=False, wrong_mask=False):
    raw = example()
    pos = next(Portrait(raw).meshes())["end"]
    struct.pack_into("<I", raw, pos, 1)
    raw[pos + 16] = int(not wrong_mask)
    struct.pack_into("<I12xII", raw, pos+32, 1, 512, 512)
    data = np.zeros(26, "<f4")
    data[4:20:4] = .125
    if invalid:
        data[4] = np.nan
    raw[pos+56:] = data.tobytes()
    return Portrait(raw)


def clip(count=2):
    values = np.zeros((30+count, 2), "<f4")
    values[12, 1] = 1
    values[12+count] = (1, .5)
    header = struct.pack("<4sIf4I100x", b"BMAM", 4, 30, len(values), count, 1, 2)
    return header + values.tobytes()


class MotionPortraitAnimationTests(unittest.TestCase):
    def test_control_masks_and_invalid_points(self):
        for invalid in (False, True):
            p = mesh(invalid)
            count, matrices, bad = coefficients(p, list(p.meshes()))
            self.assertEqual((count, bad), (2, int(invalid)))
            self.assertEqual(matrices[0][0, 0, 0], 0 if invalid else .125)
            self.assertTrue(np.all(np.isfinite(matrices[0])))
        p = mesh(wrong_mask=True)
        self.assertEqual(coefficients(p, list(p.meshes()))[0], 0)

    def test_player_moves_vertices_and_uses_original_opacity(self):
        p = mesh()
        atlas = Image.new("RGBA", (32, 16), (20, 70, 120, 255))
        lookup = (("arc", "model", 1), {"a": "a", "b": "b"}, lambda key: clip(2 if key == "a" else 3))
        with patch("donor_portrait_playback._pairs", return_value=lookup), \
                patch("donor_portrait_playback.load", return_value=(p, atlas)):
            view = Player(None, "arc", "a", 0, pixels=64)
        view.select("a")
        self.assertTrue(view.clip.same)
        self.assertEqual(view.render(0).getbbox(), (0, 0, 64, 32))
        self.assertEqual(view.render(1).getbbox(), (8, 0, 64, 32))
        self.assertIn(view.render(1).getpixel((10, 4))[3], (127, 128))
        view.select("b")
        self.assertFalse(view.clip.same)

    def test_bad_request_does_not_close_the_stream(self):
        p = mesh()
        lookup = (("arc", "model", 1), {"a": "a"}, lambda k: clip())
        with patch("donor_portrait_playback._pairs", return_value=lookup), \
                patch("donor_portrait_playback.load", return_value=(p, Image.new("RGBA", (32, 16)))):
            view = Player(None, "arc", "a", 0)
        out = io.StringIO()
        serve(view, ['{"count":13}', '{"start":-1}', '{"clip":"bad"}', '{"count":2}'], out)
        a, b, c, ok = map(json.loads, out.getvalue().splitlines())
        self.assertTrue(all("error" in row for row in (a, b, c)))
        self.assertEqual((len(ok["frames"]), ok["total"], ok["bones"], ok["fps"]), (2, 2, 2, 30))


if __name__ == "__main__":
    unittest.main()

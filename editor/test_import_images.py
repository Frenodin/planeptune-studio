import base64
import io
import json
import unittest
from unittest.mock import patch

import donor_image
from rebirth import Record
from rebirth_tid import Image


class ImportImages(unittest.TestCase):
    def test_bad_rows_do_not_stop_the_stream(self):
        sample = io.BytesIO()
        Image.new("RGBA", (256, 128), (2, 4, 8, 64)).save(sample, "PNG")
        item = Record("data/game.pac", 17, "face.png", 100, len(sample.getvalue()), 10)
        fields = dict(archive=item.archive, index="17", name=item.name, pixels=96)
        commands = [dict(fields, pixels=999), dict(fields, index=18), fields, dict(fields, pixels=512)]
        output = io.StringIO()
        with patch("rebirth.Install") as install:
            src = install.return_value
            src.game = 2
            src.choose.return_value = item
            src.read.return_value = sample.getvalue()
            donor_image.serve("game", "cli", 2, ["invalid"] + list(map(json.dumps, commands)), output)
            install.assert_called_once()
            self.assertEqual(src.read.call_count, 2)
        results = list(map(json.loads, output.getvalue().splitlines()))
        self.assertEqual([list(r) for r in results], [["error"]]*3 + [["png"]]*2)
        for response, dims in zip(results[3:], [(96, 48), (256, 128)]):
            image = Image.open(io.BytesIO(base64.b64decode(response["png"])))
            self.assertEqual(image.size, dims)
            self.assertEqual(image.getpixel((0, 0))[3], 64)

    def test_size_and_source_guard(self):
        with patch("rebirth.Install") as install:
            src = install.return_value
            src.game = 2
            src.choose.return_value = Record("a", 1, "b", 50, 64*1024**2+1, 0)
            with self.assertRaises(ValueError):
                donor_image.render(src, 2, "a", "b", 1, 96)
            src.choose.return_value = Record("a", 1, "b", 50, 51, 0)
            with self.assertRaises(ValueError):
                donor_image.render(src, 3, "a", "b", 1, 96)
            src.read.assert_not_called()

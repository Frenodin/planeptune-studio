"""Read-only inventory checks and original, synthetic examples for the Vita adapter."""
import io
import os
from pathlib import Path
from struct import pack
import tempfile
import unittest

from producing_perfection import CONTENT_PREFIX, TITLE_ID, ProducingPerfection
from test_vita_sfo import sample


def write_sfo(folder, code="KAMIJIGENIDOLNEP", category="gd"):
    path = folder / "sce_sys" / "param.sfo"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(sample(*[(k.encode(), 0x204, v.encode() + b"\0") for k, v in
                              dict(TITLE="Test", TITLE_ID=TITLE_ID, CATEGORY=category,
                                   CONTENT_ID=CONTENT_PREFIX + code).items()]))


def chunk(magic, fields):
    strings = bytearray()

    def string(value):
        start = len(strings)
        strings.extend(value.encode() + b"\0")
        return start

    columns = bytearray()
    for name, value in fields.items():
        key = string(name)
        text = isinstance(value, str)
        columns.extend(pack(">BII", 0x3a if text else 0x34, key, string(value) if text else value))
    rows = 24 + len(columns)
    end = rows + len(strings)
    data = pack(">4s5IHHI", b"@UTF", end, rows, rows, end, 0, len(fields), 0, 1) + columns + strings
    return pack("<4sIQ", magic, 0, len(data)) + data


class Inventory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.app = self.root / "app" / TITLE_ID
        self.rom = self.app / "romdata"
        self.rom.mkdir(parents=True)
        write_sfo(self.app)

    def test_dlc_validation_and_paths(self):
        extra = self.root / "addcont" / TITLE_ID / "NEPPCOS000000001"
        write_sfo(extra, extra.name, "ac")
        self.assertEqual(ProducingPerfection(self.root).assets[1].status, "missing")
        (extra / (extra.name + ".ifo")).write_bytes(b"test")
        for path in (self.root, self.app.parent, self.app):
            game = ProducingPerfection(path)
            self.assertEqual([a.status for a in game.assets], ["sfo", "sfo"])
            self.assertEqual(game.assets[1].details["IFO"], "4")
        write_sfo(extra, "NEPPCOS000000003", "ac")
        self.assertEqual(ProducingPerfection(self.root).assets[1].status, "invalid")
        write_sfo(self.app, "OTHER")
        with self.assertRaises(ValueError):
            ProducingPerfection(self.root)

    def test_bad_headers(self):
        for name in ("test.cpk", "test.awb", "test.png", "test.usm", "test.acb"):
            (self.rom / name).write_bytes(bytes(256))
        (self.rom / "bad.awb").write_bytes(b"AFS2"+bytes(32))
        (self.rom / "bad.cpk").write_bytes(b"CPK "+bytes(32))
        game = ProducingPerfection(self.root)
        self.assertEqual([r.status for r in game.assets], ["sfo"] + ["invalid"] * 2 + ["unreadable"] * 5)
        self.assertEqual(list(game.media()), [])

    def test_standalone_streams(self):
        from donor_streams import blocks
        data = pack("<4sBBBBIHHHII", b"AFS2", 1, 4, 2, 0, 1, 1, 0, 17, 26, 30)
        bank = self.rom / "voice.awb"
        bank.write_bytes(data + b"HCA\0")
        (self.rom / "scene.usm").write_bytes(b"CRID" + bytes(100))
        game = ProducingPerfection(self.root)
        video, sound = game.media()
        self.assertEqual(video.record()[-1], "video")
        self.assertEqual(sound.index, 17)
        self.assertEqual(b"".join(blocks(game, sound)), b"HCA\0")
        bank.write_bytes(data + b"????")
        self.assertEqual(ProducingPerfection(self.root).assets[-1].status, "file")

    def test_open_cpk_and_image(self):
        from PIL import Image
        from donor_image import indexed_image
        buffer = io.BytesIO()
        Image.new("RGB", (4, 2), (23, 45, 67)).save(buffer, "PNG")
        data = buffer.getvalue()
        head = chunk(b"CPK ", dict(ContentOffset=512, TocOffset=256))
        toc = chunk(b"TOC ", dict(FileName="demo.png", FileOffset=256, FileSize=len(data), ExtractSize=len(data)))
        (self.rom / "demo.cpk").write_bytes(head.ljust(256, b"\0") + toc.ljust(256, b"\0") + data)
        (self.rom / "loose.png").write_bytes(data)
        game = ProducingPerfection(self.root)
        self.assertEqual([r.status for r in game.assets], ["sfo", "cpk", "image", "image"])
        for i in [2, 3]:
            row = game.assets[i]
            image = indexed_image(game, 22, row.archive, row.name, i, 0, {})
            self.assertEqual(image.getpixel((1, 1)), (23, 45, 67))
            with self.assertRaises(ValueError):
                indexed_image(game, 22, "wrong", row.name, i, 0, {})

    @unittest.skipUnless(os.environ.get("PP_ROOT"), "requires a local copy of PCSE00400")
    def test_local_inventory(self):
        source = ProducingPerfection(os.environ["PP_ROOT"])
        self.assertEqual(source.assets[0].details["TITLE_ID"], TITLE_ID)
        self.assertEqual(sum(row.dlc for row in source.assets), 6)
        self.assertTrue(all(int(a.details["IFO"]) > 0 for a in source.assets if a.dlc))
        self.assertTrue(any(row.name == "romdata/cpk/gdoll.cpk" for row in source.assets))


if __name__ == "__main__":
    unittest.main()

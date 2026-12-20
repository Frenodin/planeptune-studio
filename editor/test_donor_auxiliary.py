"""Synthetic, in-memory PAC/CPK data, CFB previews, Orca projects and sound tables."""
from collections import defaultdict
from io import BytesIO
import json
from struct import pack, pack_into
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from donor_auxiliary import data_rows, image, is_thumb, matches, supported
from donor_auxiliary_sound import _tables
from donor_auxiliary_thumbs import Thumbnails


_ARC = "Sample.pac"
_INDEX, _LIST, _NAMES = "sehashindex.dat", "sehashlist.dat", "wavnamelist.dat"
_DB = "art/thumbs.db"


def _pc(game, files, archive=_ARC):
    entries = defaultdict(list)
    for i, (path, raw) in enumerate(files.items()):
        entry = SimpleNamespace(archive=archive, name=path, index=i, size=len(raw),
                                stored=len(raw) or 16, offset=200+i*50)
        entries[path.casefold()].append(entry)
    return SimpleNamespace(game=game, entries=entries, read=lambda r:files[r.name])


def _disc(game, files):
    table = {p:(100+i, 300+i, 16, len(b), len(b)) for i, (p, b) in enumerate(files.items())}
    return SimpleNamespace(game=game, archives={"disc":SimpleNamespace(name="Example.cpk")},
                           table=lambda arc:table, read=lambda arc, path:files[path])


def _props(row):
    return {k:json.loads(v) for k,v in (line.split(" = ", 1) for line in row["fields"].split("\n"))}


def _sound():
    index = bytearray(131072)
    pack_into("<H", index, 2*0x203, 2)
    # Two distinct stored IDs in the first slot, with reversed cue ordinals.
    refs = [(b"\x00\x07A", 1), (b"\x00\x07B", 0), (b"\x02\x03A", 1)]
    return {_INDEX:bytes(index), _LIST:b"".join(pack("<16sH", k, n) for k, n in refs),
            _NAMES:pack("<64s64s64s", b"alpha", b"beta", b"orphan")}


def _project():
    return b"""<?xml version="1.0" encoding="utf-8"?>
<OrcaTrees FileVersion="3" OriginalFilePath="PRIVATE"><OrcaTree>
  <Orca OrcaType="Test.ObjectProject" CpkDataAlignment="2048" Command="PRIVATE">
    <Orca OrcaType="Test.ObjectDirectory" OrcaName="Root">
      <Orca OrcaType="Test.ObjectDirectory" OrcaName="Assets">
        <Orca OrcaType="Test.ObjectFile" OrcaName="one.bin" Id="5" LocalFilePath="PRIVATE"/>
        <Orca OrcaType="Test.ObjectFile" OrcaName="missing.bin" Id="7" OriginalSize="12"/>
      </Orca>
    </Orca>
    <Orca OrcaType="Test.ObjectAttributeLink" LinkedObject="/CRI CPK Builder/Workspace/Project/Root/Assets/missing.bin"/>
    <Orca OrcaType="Test.ObjectAttributeLink" LinkedObject="/CRI CPK Builder/Workspace/Project/Root/Assets/one.bin"/>
  </Orca>
</OrcaTree></OrcaTrees>"""


def _compound(direct=False, catalog=False):
    """Create one JPEG in a mini stream, or one PNG in fragmented normal sectors."""
    end, free, fat_tag = 0xfffffffe, 0xffffffff, 0xfffffffd
    buf = BytesIO()
    if direct:
        Image.new("RGB", (40, 40), (12, 31, 54)).save(buf, "PNG", compress_level=0)
        data = pack("<III12x", 24, 3, buf.tell())+buf.getvalue()
    else:
        Image.new("RGB", (7, 5), (0, 0, 0)).save(buf, "JPEG")
        data = pack("<III", 12, 1, buf.tell())+buf.getvalue()
    count = (len(data)+511)//512
    sectors = list(range(3, 3+count))[::-1]
    header = bytearray(512)
    header[:8] = bytes.fromhex("d0cf11e0a1b11ae1")
    pack_into("<5H", header, 24, 62, 3, 0xfffe, 9, 6)
    pack_into("<9I", header, 40, 0, 1, 1, 0, 4096, 2, 1, end, 0)
    pack_into("<109I", header, 76, 0, *([free]*108))
    fat = [fat_tag, end, end]+[free]*125
    mini = [free]*128
    for a,b in zip(sectors, sectors[1:]+[end]):
        fat[a] = b
    directory = bytearray(512)

    def entry(pos, name, kind, child, start, size):
        label = (name+"\0").encode("utf-16le")
        directory[pos:pos+len(label)] = label
        pack_into("<HBBIII", directory, pos+64, len(label), kind, 1, free, free, child)
        pack_into("<IQ", directory, pos+116, start, size)

    if direct:
        entry(0, "Root Entry", 5, 1, end, 0)
        entry(128, "demo", 2, free, sectors[0], len(data))
    else:
        n = (len(data)+63)//64
        if catalog:
            title = "example.png\0\0".encode("utf-16le")
            catalog_data = pack("<HHIIIIIQ", 16, 7, 1, 96, 96, 16+len(title), 1, 9876)+title
            data = data.ljust(n*64, b"\0")+catalog_data
            entry(256, "Catalog", 2, free, n, len(catalog_data))
            mini[n] = end
        mini[:n] = list(range(1, n))+[end]
        entry(0, "Root Entry", 5, 1, sectors[0], (n+int(catalog))*64)
        entry(128, "1", 2, free, 0, 12+buf.tell())
        if catalog:
            pack_into("<I", directory, 128+72, 2)
    storage = b"".join(data[i*512:(i+1)*512].ljust(512, b"\0") for i in reversed(range(count)))
    return header+pack("<128I", *fat)+directory+pack("<128I", *mini)+storage


class AuxiliaryTests(unittest.TestCase):
    def test_scope_and_empty_identity(self):
        left, right = "parts/a_l.ism2", "parts/a_r.ism2"
        source = _pc(1, {left:b"", right:b"test"})
        self.assertTrue(matches(source, _ARC, left, 0))
        self.assertFalse(matches(source, _ARC, right, 1))
        entry, = data_rows(source, _ARC, left, 0)
        self.assertEqual(entry["link"], right)
        self.assertEqual((_props(entry)["bytes"], _props(entry)["storedBytes"], _props(entry)["siblingBytes"]),
                         (0, 16, 4))
        for name in ("thing.ti", "bad.dat", "test.sfo.backup", "file.h", "../x.ism2", "menu.mgp2"):
            self.assertFalse(supported(1, name, 0))
            self.assertFalse(supported(1, name, 1))
        with self.assertRaises(ValueError):
            list(data_rows(source, _ARC, left, 1))
        with self.assertRaises(ValueError):
            list(data_rows(source, "Other.pac", left, 0))

    def test_disc_prefix_pair_and_tmp(self):
        source = _disc(17, {"model/L_foot_01.ism2":b"", "model/R_foot_01.ism2":b""})
        name = "model/L_foot_01.ism2#100"
        row, = data_rows(source, "Example.cpk", name, 300)
        self.assertEqual(row["link"], "model/R_foot_01.ism2#101")
        with self.assertRaises(ValueError):
            list(data_rows(source, "Example.cpk", name.replace("#100", "#101"), 300))
        tmp = "set/model[20260101].tmp"
        row, = data_rows(_pc(4, {tmp:b"", "set/model.ism2":b"a"}), _ARC, tmp, 0)
        self.assertEqual(row["link"], "set/model.ism2")
        key = "model/dungeon/object/gimmick/note"
        row, = data_rows(_pc(5, {key:b""}), _ARC, key, 0)
        self.assertNotIn("link", row)

    def test_shader_header_and_original_line_offsets(self):
        shader = "custom_shader/demo.cg"
        alt = "sw_"+shader
        raw = "// 色\r\n\r\nfloat x;\r\n".encode("utf-8-sig")
        source = _pc(1, {shader:raw, alt:raw})
        head, first, blank, last = data_rows(source, _ARC, shader, 0)
        self.assertEqual(head["link"], alt)
        self.assertEqual((first["offset"], blank["text"], last["offset"]), (3, "", raw.index(b"float")))
        h = "event/script/101/eventbattle.h"
        script = "event/script/101/main.cl3"
        source = _pc(3, {h:"int n = -17; // 値".encode("cp932"), script:b"x"})
        head, line = data_rows(source, _ARC, h, 0)
        self.assertEqual(head["link"], script)
        self.assertEqual((_props(line)["symbol"], _props(line)["value"]), ("n", -17))
        self.assertIn("値", line["text"])

    def test_sound_zero_slot_and_explicit_audio_track(self):
        source = _pc(2, _sound())
        rows = list(data_rows(source, _ARC, _INDEX, 0))
        slots = [r for r in rows if r["kind"] == "SE_INDEX"]
        self.assertEqual(sum(_props(r)["count"] if r["kind"]=="SE_UNUSED" else 1 for r in rows), 65536)
        self.assertEqual([_props(r)["first"] for r in slots], [0,2])
        self.assertEqual(_props(slots[0])["names"], ["beta", "alpha"])
        self.assertEqual(slots[1]["link"], _LIST)
        bank = "test.xwb"
        links = [("beta", (bank, 23, bank, 23)), ("alpha", (bank, 11, bank, 11)),
                 ("alpha", (bank, 12, bank, 12))]
        with patch("donor_auxiliary_sound._xact", return_value=links):
            items = list(data_rows(source, _ARC, _LIST, 1))
            self.assertEqual((items[0]["key"], items[0]["link"]), ("23", bank))
            self.assertEqual(items[1]["link"], _NAMES)
            names = list(data_rows(source, _ARC, _NAMES, 2))
            self.assertEqual([r["key"] for r in names if r["kind"] == "SE_WAVE"], ["11","12","23"])
            self.assertNotIn("link", names[-1])

    def test_sound_rejects_bad_reference_and_tail(self):
        index, listing, names = _sound().values()
        for bad in ((index[:-1], listing, names), (index, listing[:-1], names),
                    (bytes(131072), listing, names), (index, listing[:-2]+b"\xff\xff", names),
                    (index, listing, names[:-1]+b"x")):
            with self.assertRaises(ValueError):
                _tables(*bad)

    def test_orca_layout_and_metadata_privacy(self):
        name = "dl01.cpkproj"
        source = _pc(1, {name:_project(), "assets/one.bin":b"ab", "dl01.cpk/assets/one.bin":b"b"})
        rows = list(data_rows(source, _ARC, name, 0))
        self.assertNotIn("PRIVATE", json.dumps(rows))
        files = [r for r in rows if r["kind"] == "CPK_FILE"]
        self.assertEqual(files[0]["link"], "assets/one.bin")
        self.assertEqual(_props(files[0])["layout"], 1)
        self.assertEqual(rows[-1]["link"], "dl01.cpk/assets/one.bin")
        self.assertFalse(_props(files[1])["present"])
        self.assertTrue(all(_project()[r["offset"]:].startswith(b"<Orca") for r in rows))

    def test_orca_rejects_entities_paths_and_stale_links(self):
        raw = _project()
        name = "dl02.cpkproj"
        for bad in (raw.replace(b"<OrcaTrees", b'<!DOCTYPE OrcaTrees [<!ENTITY demo "X">]><OrcaTrees'),
                    raw.replace(b"one.bin", b"../one.bin"), raw.replace(b"Root/Assets", b"Root/Elsewhere"),
                    raw.replace(b'Id="7"', b'Id="5"'), raw[:-10]):
            with self.assertRaises(ValueError):
                list(data_rows(_pc(1, {name:bad}), _ARC, name, 0))

    def test_direct_and_mini_streams_and_disc_identity(self):
        for direct in (True, False):
            data = _compound(direct)
            source = _pc(2, {_DB:data})
            self.assertTrue(is_thumb(2, _DB))
            header, row = data_rows(source, _ARC, _DB, 0)
            self.assertEqual((header["kind"], row["kind"], row["key"]), ("CFB", "THUMB", "0"))
            info = {}
            im = image(source, _ARC, _DB, 0, info=info)
            self.assertEqual(im.size, (40,40) if direct else (7,5))
            self.assertEqual(info["codec"], "PNG" if direct else "JPEG")
            self.assertEqual(im.getpixel((0,0)), (12,31,54,255) if direct else (0,0,0,255))
            with self.assertRaises(ValueError):
                image(source, _ARC, _DB, 0, layer=1)
            with self.assertRaises(ValueError):
                image(source, _ARC, _DB, 0, level=1)
            disc = _disc(15, {_DB:data})
            self.assertEqual(image(disc, "Example.cpk", _DB+"#100", 300).tobytes(), im.tobytes())

    def test_rejects_corrupt_fat_and_directory(self):
        for pos, value in ((44, 500), (76, 9999), (512+4*4,4), (1024+76,0),
                           (1024+128+120, 0x7fffffff), (1536,0), (1536,9999)):
            with self.subTest(pos=pos, value=value):
                raw = _compound()
                pack_into("<I", raw, pos, value)
                with self.assertRaises(ValueError):
                    Thumbnails(raw)
        for raw in (b"", _compound()[:-1], _compound(True)[:-512]):
            with self.assertRaises(ValueError):
                Thumbnails(raw)

    def test_catalog_continues_in_fragmented_root(self):
        raw = _compound(catalog=True)
        header, catalog, name, image_row = Thumbnails(raw).rows()
        self.assertEqual(_props(header)["layers"], 1)
        self.assertEqual(_props(catalog)["version"], 7)
        self.assertEqual((name["text"], name["key"], image_row["key"]), ("example.png", "1", "0"))
        self.assertEqual(int.from_bytes(raw[name["offset"]+4:name["offset"]+8], "little"), 1)
        pack_into("<I", raw, name["offset"], 512)
        with self.assertRaises(ValueError):
            Thumbnails(raw)

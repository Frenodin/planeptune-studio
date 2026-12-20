"""Synthetic, in-memory Noire expression, GUID, EXI2 and TEX records."""
from base64 import b64decode
from io import BytesIO
from struct import pack, pack_into, unpack
from types import SimpleNamespace
import unittest
from uuid import UUID
import zlib

from donor_noire_extra import data_rows, image, is_exi, model, slots, supported


_ARC = "Effects.pck"
_BANK = _ARC+"/Demo.exi#1"
_TEX = _ARC+"/Demo.tex#0"
_LOOP = "Examples.pck/exprLoop.exl#5"


def _source(archive, files, compressed=False):
    buffer = bytearray(b"example:")
    entries = []
    for i, (name, data) in enumerate(files):
        offset = ("ZLIB+" if compressed else "")+str(len(buffer))
        entries.append((i, name, archive, len(data), offset, 0))
        buffer.extend(data)
    if compressed:
        body = zlib.compress(buffer)
        buffer = pack("<4sII", b"ZLIB", len(buffer), len(body))+body
    meta = SimpleNamespace(st_size=len(buffer), st_mtime_ns=1, st_ino=10)
    path = SimpleNamespace(open=lambda mode:BytesIO(buffer), stat=lambda:meta)
    return SimpleNamespace(game=11, index=lambda:iter(entries), path=lambda _:path)


def _names(*names):
    result = bytearray(pack("<I", len(names)))
    for name in names:
        result.extend(name.encode("cp932")+b"\0")
        result.extend(bytes(-len(result)%4))
    return bytes(result)


def _example():
    points = [(1,2,3,1), (1,4,3,1), (5,2,3,1), (5,4,3,1)]
    colors = [(127,51,200,75)]*4
    uv = [(0,1,1,1), (0,0,1,1), (1,1,1,1), (1,0,1,1)]
    normals = [(0,0,-1,0)]*4
    vectors = b"".join(pack("<4f", *v) for v in points+colors+uv+normals)
    keys = pack("<fIfI", 1.25, 0, 2.5, 6)
    tracks = pack("<HHI", 2, 2, 0)+pack("<HHI", 1, 1, 1)*16
    obj = pack("<14H4I", 0, 15, 4, 17, 0, 0, 0, 0, 0, 1, 0, 1, 2, 2, 0, 12, 4, 8)+tracks
    emitter = pack("<HHII6f", 1, 2, 0, 0, 0, 0, 0, 0, 0, 1)+tracks
    matrix = [float(i%5 == 0) for i in range(16)]
    seq = b"".join(pack("<16fIHHfI", *matrix, n, 3, 12, 1.5, 0) for n in (0, 0x8000))
    effects = pack("<24sHH5I", "試作".encode("cp932"), 15, 2, 0, 1, 0, 0, 0)
    effects += pack("<24sHH5I", b"overlap", 15, 1, 1, 0, 1, 0, 0)
    payloads = dict(VTXS=vectors, KFMS=keys, OBJS=obj, EMTS=emitter, SEQS=seq,
                    RSQS=pack("<4H",3,6,9,12), CBSQ=b"", EFCS=effects, TNAM=_names("Demo1"), ENAM=_names("D1","D2"))
    chunks = b"".join(pack("<4sI", k.encode("ascii"), len(v)+8)+v for k,v in payloads.items())
    return bytearray(pack("<4sI4sI", b"FORM", 16+len(chunks), b"EXI2", 1)+chunks)


def _fx(raw, tex=_TEX):
    bgra = pack("<4I", 0x81004000, 16, 2, 2)+bytes([5,12,99,255])*4
    return _source(_ARC, [(tex, bgra), (_BANK, raw)])


def _rows(raw):
    return list(data_rows(_fx(raw), _ARC, _BANK, 1))


class NoireExtraTests(unittest.TestCase):
    def test_loops_and_archive_relative_offsets(self):
        raw = pack("<iIff", -1, 3, .25, 2.5)*6
        archive = _LOOP.partition("/")[0]
        source = _source(archive, [(_LOOP, raw)], True)
        rows = list(data_rows(source, archive, _LOOP, 0))
        self.assertEqual([r["offset"] for r in rows], [8,24,40,56,72,88])
        self.assertIn("int0 = -1", rows[0]["fields"])
        self.assertIn("float2 = 0.25", rows[5]["fields"])
        self.assertFalse(any("link" in r for r in rows))
        for bad in (raw[:-1], raw[:8]+pack("<f", float("inf"))+raw[12:]):
            with self.assertRaises(ValueError):
                list(data_rows(_source(archive, [(_LOOP, bad)]), archive, _LOOP, 0))

    def test_guid_uses_windows_byte_order_and_checks_filename(self):
        value = UUID("01234567-89ab-cdef-0123-456789abcdef")
        name = f"Demo/SyncToy_{value}.dat"
        line, = data_rows(_source(name, [(name,value.bytes_le)]), name, name, 0)
        self.assertEqual(line["text"], str(value))
        for body in (value.bytes, value.bytes_le[:-1]):
            with self.assertRaises(ValueError):
                list(data_rows(_source(name, [(name,body)]), name, name, 0))
        self.assertFalse(supported("Demo/SyncToy_example.dat"))
        self.assertFalse(supported("Demo/example.dat"))

    def test_sections_timeline_and_texture_link(self):
        raw = _example()
        rows = _rows(raw)
        first, second = [r for r in rows if r["kind"] == "EFCS"]
        self.assertIn("試作", first["text"])
        self.assertIn("overlapWithNext = 1", first["fields"])
        self.assertIn("firstSequence = 1", second["fields"])
        by_kind = {r["kind"]:r for r in rows}
        self.assertEqual(by_kind["TNAM"]["link"], _TEX)
        self.assertEqual(by_kind["TNAM"]["text"], "Demo1")
        self.assertIn('"emitter":0', by_kind["SEQS"]["fields"])
        self.assertIn('"object":0', by_kind["SEQS"]["fields"])
        self.assertIn("positions = 0", by_kind["EXI_MODEL"]["fields"])
        self.assertIn("[2,2,0]", by_kind["EXI_MODEL"]["fields"])
        self.assertIn("[2.5,6]", by_kind["KFMS"]["fields"])
        self.assertEqual(by_kind["EXI_MODEL"]["offset"], 8+32+raw.index(b"OBJS")+8)

    def test_tex_layer_and_standalone_strip(self):
        source = _fx(_example())
        info = {}
        picture = image(source, _ARC, _BANK, 1, 0, info)
        self.assertEqual((info["layer"], info["layers"], picture.getpixel((0,0))), (0,1,(99,12,5,255)))
        nested = _BANK+"@model/0.exi"
        self.assertTrue(is_exi(nested))
        self.assertFalse(supported(nested))
        scene = model(source, _ARC, nested, 1)
        self.assertTrue(scene["particleMeshes"])
        part = scene["meshes"][0]["parts"][0]
        self.assertEqual(unpack("<6i", b64decode(part["indices"])), (0,1,2,2,1,3))
        self.assertEqual(unpack("<12f", b64decode(scene["meshes"][0]["positions"]))[:3], (1,2,3))
        self.assertEqual(part["sourceMaps"][0]["path"], _TEX)
        self.assertEqual(slots(source, _ARC, nested, 1)[0]["triangles"], 2)
        overview = model(source, _ARC, _BANK, 1)
        self.assertNotEqual(overview["meshes"][0]["positions"], scene["meshes"][0]["positions"])
        with self.assertRaises(ValueError):
            image(source, _ARC, _BANK, 1, layer=1)
        with self.assertRaises(ValueError):
            image(source, _ARC, _BANK, 1, level=1)
        with self.assertRaises(ValueError):
            model(source, _ARC, _BANK+"@model/1.exi", 1)

    def test_native_untextured_object_has_no_fabricated_link(self):
        raw = _example()
        p = raw.index(b"OBJS")+8
        pack_into("<H", raw, p+14, 0x7fff)
        pack_into("<I", raw, p+40, 0)
        source = _fx(raw)
        self.assertEqual(slots(source, _ARC, _BANK, 1)[0]["images"], [])
        self.assertEqual(model(source, _ARC, _BANK, 1)["meshes"][0]["parts"][0]["sourceMaps"], [])

    def test_rejects_stale_identity_and_wrong_companions(self):
        source = _fx(_example())
        list(data_rows(source, _ARC, _BANK, 1))
        original_path = source.path
        source.path = lambda name:self.fail("Unknown archive accessed")
        with self.assertRaises(ValueError):
            list(data_rows(source, "Other.pck", _BANK, 1))
        source.path = original_path
        with self.assertRaises(ValueError):
            list(data_rows(source, _ARC, _BANK, 0))
        with self.assertRaises(ValueError):
            list(data_rows(source, _ARC, _BANK.replace("Demo","Other"), 1))
        with self.assertRaises(ValueError):
            list(data_rows(_fx(_example(), _ARC+"/Other.tex#0"), _ARC, _BANK, 1))
        source.game = 10
        with self.assertRaises(ValueError):
            list(data_rows(source, _ARC, _BANK, 1))

    def test_cache_invalidated_on_change(self):
        source = _fx(_example())
        list(data_rows(source, _ARC, _BANK, 1))
        bad = _example()
        bad[0] = 0
        source.path = _fx(bad).path
        source.path(_ARC).stat().st_mtime_ns += 1
        with self.assertRaises(ValueError):
            list(data_rows(source, _ARC, _BANK, 1))

    def test_rejects_bad_extents_and_indices(self):
        for tag, offset, fmt, value in (
            (b"VTXS", -4, "I", 4), (b"VTXS", 0, "f", float("nan")),
            (b"KFMS", 0, "f", float("inf")), (b"OBJS", 14, "H", 1),
            (b"OBJS", 28, "I", 0xffffffff), (b"OBJS", 48, "I", 0xffffffff),
            (b"EMTS", 4, "I", 1), (b"SEQS", 64, "I", 0x8001), (b"SEQS", 64, "I", 1),
            (b"EFCS", 28, "I", 0xffffffff), (b"EFCS", 36, "I", 4),
            (b"TNAM", 0, "I", 255), (b"ENAM", 0, "I", 1),
        ):
            with self.subTest(tag=tag, offset=offset, value=value):
                raw = _example()
                pack_into("<"+fmt, raw, raw.index(tag)+8+offset, value)
                with self.assertRaises(ValueError):
                    _rows(raw)
        for bad in (_example()[:-1], _example()+b"\0", b"FORM"):
            with self.assertRaises(ValueError):
                _rows(bad)

"""Synthetic CL3 links, nested image addresses, ISM2 meshes and tracks."""
import base64
import io
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest

from PIL import Image
from donor_cl3_children import describe, model, slots
from donor_data import decode
from donor_image import level_image
from test_donor_ism_materials import tid
from test_motion_channels import fixture


def collection(*entries):
    """Build a CL3 with explicit edges and potentially repeated member names."""
    payload = bytearray(len(entries)*560)
    links = bytearray()
    for i, (name, data, targets) in enumerate(entries):
        struct.pack_into("<512s5I", payload, 560*i, name.encode(), 0, len(payload),
                         len(data), len(links)//32, len(targets))
        payload.extend(data)
        for j, target in enumerate(targets):
            links.extend(struct.pack("<3I20x", 0, target, j))
    header = bytearray(224)
    struct.pack_into("<4s4I", header, 0, b"CL3L", 0, 3, 2, 64)
    struct.pack_into("<32s3I", header, 64, b"FILE_COLLECTION", len(entries), len(payload), 224)
    struct.pack_into("<32s3I", header, 144, b"FILE_LINK", len(links)//32, len(links), 224+len(payload))
    return bytes(header+payload+links)


def triangle():
    """One material, a named diffuse sampler, a UV triangle and one draw group."""
    data = bytearray(80)

    def put(value):
        start = len(data)
        data.extend(value)
        data.extend(bytes(-len(data) % 4))
        return start

    def words(*values):
        return put(struct.pack("<"+str(len(values))+"I", *values))

    def node(tag, *children, fields=()):
        return words(tag, 12+4*len(fields), len(children), *fields, *children)

    names = node(33, *(put(s+b"\0") for s in (b"mat", b"albedo", b"albedo-sampler",
                                              b"albedo-surface", b"paint.dds")))
    images = node(46, words(45, 1, 0, 0, 4))
    surface = node(106, fields=(3,))
    material = node(97, node(13, node(108, surface), fields=(0, 0, 8, 0)))
    sampler = words(3, 2, 4, 0, 2, 0, 0, 0)
    effect = node(98, node(99, node(101, sampler), fields=(8,)))
    packed = put(b"".join(struct.pack("<3f8e4x", x, y, 0, 0, 0, 1, x, 1, 0, 0, y)
                           for x, y in ((0, 0), (1, 0), (0, 1))))
    geom = node(89, words(0, 3, 12, 32, 0, packed),
                words(2, 4, 18, 32, 12, packed), words(14, 4, 18, 32, 20, packed),
                fields=(0, 3, 32))
    faces = put(struct.pack("<5I3H", 69, 20, 3, 5, 0, 0, 1, 2))
    mesh = node(11, node(10, geom, node(70, faces, fields=(0,))))
    scene = node(3)
    struct.pack_into("<4s12x2I8x12I", data, 0, b"ISM2", len(data), 6, 3, scene, 11, mesh,
                     33, names, 46, images, 97, material, 98, effect)
    return bytes(data)


def source(raw):
    entry = SimpleNamespace(archive="test.pac", name="skill/item.cl3", index=54, size=len(raw))

    def choose(path, archive):
        if (path, archive) != (entry.name, entry.archive):
            raise ValueError("Wrong CL3 parent")
        return entry

    return SimpleNamespace(game=4, entries={entry.name: [entry]}, choose=choose, read=lambda _: raw)


class Children(unittest.TestCase):
    def test_exact_links_with_repeated_filenames(self):
        raw = collection(("model.ism2", triangle(), [2, 3, 4]),
                         ("paint.tid", tid((255, 0, 0)), []),
                         ("PAINT.tid", tid((0, 0, 255)), []),
                         ("toon_shadow.tid", tid(), []),
                         ("loop.ism2", fixture("<"), []))
        parent = "skill/item.cl3"
        entries = list(decode(raw, parent, 4))
        self.assertEqual([r["kind"] for r in entries],
                         ["ISM2_MODEL", "CL3", "CL3", "CL3", "ISM2_MOTION"])
        item = parent+"@model/0.ism2"
        s = source(raw)
        result = model(s, "test.pac", item, 54)
        self.assertEqual(result["missingDiffuse"], 0)
        self.assertEqual(slots(s, "test.pac", item, 54),
                         [dict(name="mat", triangles=1, images=["paint.dds"])])
        part, = result["meshes"][0]["parts"]
        self.assertEqual([(r["role"], r["path"]) for r in part["sourceMaps"]],
                         [("colour", parent+"@image/2"), ("ramp", parent+"@image/3")])
        self.assertEqual(part["sourceMaps"][0]["original"], "paint.dds")
        colour = result["textures"][part["texture"]]
        with Image.open(io.BytesIO(base64.b64decode(colour))) as image:
            self.assertEqual(image.getpixel((0, 0)), (0, 0, 255, 255))
        motion = parent+"@model/4.ism2"
        clip = describe(s, "test.pac", motion, 54, "loop.ism2")
        self.assertEqual((clip["members"], clip["frames"]), (["loop.ism2"], 4))
        for reader, path in ((model, motion), (describe, item), (model, parent+"@model/1.ism2")):
            with self.assertRaises(ValueError):
                reader(s, "test.pac", path, 54)
        with self.assertRaises(ValueError):
            describe(s, "test.pac", motion, 54, "wrong.ism2")

    def test_unlinked_image_is_not_a_substitute(self):
        def read(targets):
            data = collection(("shape.ism2", triangle(), targets),
                              ("paint.tid", tid(), []), ("PAINT.tid", tid((9, 8, 7)), []))
            return model(source(data), "test.pac", "skill/item.cl3@model/0.ism2", 54)
        missing = read([])
        self.assertEqual(missing["missingDiffuse"], 1)
        self.assertEqual(missing["textureIssues"][0]["reason"], "missing")
        with self.assertRaises(ValueError):
            read([1, 2])

    def test_nested_directory_identity_and_offset(self):
        sub = collection(("shape.ism2", triangle(), [1]),
                         ("paint.tid", tid((17, 44, 99)), []),
                         ("loop.ism2", fixture(">"), []))
        raw = collection(("paint.tid", tid(), []), ("E01.cl3", sub, []))
        s = source(raw)
        entries = list(decode(raw, "skill/item.cl3", 4))
        self.assertEqual([r["key"] for r in entries], ["0", "1", "1.0", "1.1", "1.2"])
        self.assertEqual(entries[3]["text"], "E01.cl3 / paint.tid")
        self.assertEqual(raw[entries[3]["offset"]:][:4], b"TID\x90")
        result = model(s, "test.pac", "skill/item.cl3@model/1.0.ism2", 54)
        link, = result["meshes"][0]["parts"][0]["sourceMaps"]
        self.assertEqual(link["path"], "skill/item.cl3@image/1.1")
        _, img = level_image(s, 4, link["archive"], link["path"], link["index"], 0)
        self.assertEqual(img.getpixel((0, 0)), (17, 44, 99, 255))
        for key in ("1.00", "1.0", "1.3", "2.1", "0.1", "1.1.1", "-1", "1...", "1.1.x", "１.１"):
            with self.assertRaises(ValueError, msg=key):
                level_image(s, 4, "test.pac", "skill/item.cl3@image/"+key, 54, 0)
        with self.assertRaises(ValueError):
            level_image(s, 4, "test.pac", link["path"], 55, 0)
        with self.assertRaises(ValueError):
            level_image(s, 4, "else.pac", link["path"], 54, 0)

    def test_console_row_and_id_are_independent(self):
        raw = collection(("loop.ism2", fixture(">"), []))
        s = SimpleNamespace(game=16, archives={"game": Path("GAME.CPK")},
                            table=lambda _: {"FX.CL3": (31, 57, 0, len(raw), len(raw))},
                            read=lambda *_: raw)
        key = "FX.CL3#31@model/0.ism2"
        self.assertEqual(describe(s, "GAME.CPK", key, 57)["tracks"], 1)
        for path, index in ((key, 31), (key.replace("#31", "#57"), 57),
                            (key.replace("#31", "#031"), 57), (key.replace("#31", ""), 57)):
            with self.assertRaises(ValueError):
                describe(s, "GAME.CPK", path, index)


if __name__ == "__main__":
    unittest.main()

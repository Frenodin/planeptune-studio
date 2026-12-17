"""Synthetic controls, sampler bindings, texture and geometry boundaries."""
import struct
import unittest
from unittest.mock import Mock

from virtual_nodes import controls, node_rows
from virtual_stars import texture
from virtual_stars_mesh import decode, skeleton
from virtual_world import geometry, key
from virtual_preview import colours, colour_image, lookup, patch_slots


def camera():
    raw = bytearray(11256)
    struct.pack_into("<13I", raw, 0, 496, 0, 52, 1, 0, 1, 1, 1, 224, 12, 48, 0, 0)
    names = ["jointroot_000", "FOVY", "ROT_Z", "LOOK", "EYE"] + [f"EFFECT_{i}" for i in range(47)]
    cursor = 0
    for i, label in enumerate(names):
        raw[52+cursor:52+cursor+len(label)] = label.encode()
        struct.pack_into("<Ih", raw, 548 + 64*i + 4, cursor, 0 if i else -1)
        struct.pack_into("<3f", raw, 548 + 64*i + 32, i, 0, 0)
        cursor += len(label) + 1
    struct.pack_into("<14I", raw, len(raw)-340, 0, 1, 0, 224, 56, 0, 12, 1, 0, 0, 0, 0, 0, 0)
    struct.pack_into("<6H", raw, len(raw)-60, 0, 1, 2, 2, 1, 3)
    return bytes(raw)


def mdc(names, paths):
    labels, records, table = b"", b"", b""
    for name, path in zip(names, paths):
        records += struct.pack("<I12xI32x", len(labels), len(table))
        labels += name.encode() + b"\0"
        table += b"GxShader/shader_5_0/model\0"
        if path:
            table += path.encode() + b"\0"
        table += b"gColorMapSampler\0"
    return struct.pack("<4I32x", len(labels), len(names), 0, len(table)) + labels + records + table


class VirtualPreview(unittest.TestCase):
    def test_nodes_identity_offset_and_parent(self):
        raw = camera()
        source = Mock()
        source.table.return_value = ("arc", [(0, 0, "mdl", len(raw), 12, 34)])
        source.read.return_value = raw
        path = "001/0000000c-00000022.mdl#0"
        rows = list(node_rows(source, "arc", path))
        self.assertEqual(len(rows), 52)
        self.assertEqual(rows[4], dict(key="4", kind="node", text="EYE", offset=804, parent=0,
                                       fields="X   4\nY   0\nZ   0"))
        with self.assertRaises(ValueError):
            list(node_rows(source, "other", path))
        with self.assertRaises(ValueError):
            list(node_rows(source, "arc", path.replace("0c-", "0d-")))
        source.read.assert_called_once_with(1, 0, "mdl")

    def test_nodes_do_not_capture_real_geometry_or_corrupt_rigs(self):
        for offset, fmt, value in ((-284, "f", 0.1), (804+8, "h", 4), (804+32, "f", float("nan")),
                                  (-60, "H", 9), (804+4, "I", 1)):
            raw = bytearray(camera())
            struct.pack_into("<"+fmt, raw, offset, value)
            with self.assertRaises(ValueError):
                controls(bytes(raw))

    def test_sampler_offsets_preserve_empty_and_repeated_slots(self):
        ref = "MODEL/MAP/EDIT/TEXTURE/a_c"
        paths = [None, ref, ref, None]
        raw = mdc(["empty", "x", "y", "alpha"], paths)
        self.assertEqual(colours(raw), paths)
        for bad in (raw[:-1], raw.replace(b"gColorMapSampler", b"gOtherMapSampler"),
                    raw.replace(b"/a_c", b"/a_n")):
            with self.assertRaises(ValueError):
                colours(bad)

    def test_patch_requires_exact_path_and_slot_order(self):
        path = "MODEL/CHARA/C100/C100"
        ref = "MODEL/CHARA/C100/TEXTURE/001/"
        base = "PATCH/JP/107/"
        patch = "PATCH/JP/108/"
        slots = [base+ref+"hair_c", None]
        binding = mdc(["hair", "body"], slots)
        prefix = "material:"+path+".mdl.dae:"
        sskk = ("SSKKArchive\0" + prefix+"hair\0"+ref+"hair_c.dds\0" +
                prefix+"body\0"+ref+"body_c.dds\0").encode()
        src = Mock()
        src.table.side_effect = lambda i: ("arc", [(0, 0, typ, 0, key((base if i == 7 else patch)+path), 1)
                                                     for typ in ("bin", "mdc", "mdl")])
        src.read.side_effect = lambda i, j, kind: binding if kind == "mdc" else sskk
        self.assertEqual(patch_slots(src, 8, 2, binding, slots), [slots[0], base+ref+"body_c"])
        self.assertEqual(patch_slots(src, 8, 2, mdc(["body", "hair"], slots), slots), slots)
        wrong = [slots[0].replace("C100", "C200"), None]
        self.assertEqual(patch_slots(src, 8, 2, binding, wrong), wrong)

    def test_ambiguous_texture_is_not_selected(self):
        source = Mock()
        source.table.return_value = ("arc", 2*[(0, 0, "tex", 0, key("a"), 1)])
        self.assertIsNone(lookup(source, 1, "a", "tex"))

    def test_mip_chain_length_and_strict_export(self):
        for fmt, block in ((0x5d004512, 8), (0x5d204512, 16)):
            raw = struct.pack("<HHII", 16, 16, fmt, 0) + bytes(23*block)
            self.assertEqual(colour_image(raw).size, (16, 16))
            for bad in (raw[:-1], raw+b"\0"):
                with self.assertRaises(ValueError):
                    colour_image(bad)
            with self.assertRaises(ValueError):
                texture(raw)

    def test_world_extent_is_preview_only(self):
        raw = bytearray(52+16+192)
        raw[52:56] = b"root"
        struct.pack_into("<h", raw, 68+8, -1)
        struct.pack_into("<16f", raw, 68+128, 1,0,0,0, 0,1,0,0, 0,0,1,0, 220,0,0,1)
        _, xyz = skeleton(raw, 68, 1, ["root"], preview=True, world=True)
        self.assertEqual(xyz[0, 0], -220)
        for preview in (False, True):
            with self.assertRaises(ValueError):
                skeleton(raw, 68, 1, ["root"], preview=preview)
        with self.assertRaises(ValueError):
            decode(raw, False, world=True)

    def test_attachment_uses_first_uv_and_rejects_bad_layout(self):
        header = struct.pack("<13I", 16, 0, 1, 1, 0, 1, 1, 1, 276, 6, 80, 0, 0)
        draw = struct.pack("<14I", 0, 1, 0, 276, 92, 0, 6, 1, 0, 0, 0, 0, 0, 0)
        vertices = b"".join(struct.pack("<3f64x4f", x, y, 0, x, y, 8, 9) for x, y in ((0,0), (0,1), (1,1)))
        layout = bytes.fromhex("0000000003020000 00000c0003020200 0000180003020e00 0000240003020c00 "
                               "0000300003020f00 00003c0003020d00 0000480004140300 00004c0002020800 "
                               "0000540002020900 ffff000000000000")
        raw = header + bytes(16+192+384) + draw + vertices + struct.pack("<3H", 0, 1, 2) + layout
        view = geometry(raw, attachment=True, preview=True)
        self.assertEqual(view["uv"].tolist(), [[0,0], [0,1], [1,1]])
        with self.assertRaises(ValueError):
            geometry(raw, attachment=True)
        with self.assertRaises(ValueError):
            geometry(raw[:-1]+b"!", attachment=True, preview=True)

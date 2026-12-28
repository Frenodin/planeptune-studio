"""Asset-level controls for the shared preview adapters, no game files needed."""
from pathlib import Path
from struct import pack, pack_into
import tempfile
import unittest

from producing_perfection import Asset, ProducingPerfection
from tamsoft_assets import bank_info, mesh, unkeyed
from test_donor_legacy_image import bc1
from test_vita_support import cpk, fixture, tmd, tmo
import vita_bindings
import vita_tamsoft


def bank(*chunks):
    start = 12 + 4*len(chunks)
    offsets = [sum(map(len, chunks[:i])) for i in range(len(chunks))]
    return pack("<3I", start, len(chunks), start+sum(map(len,chunks))) + \
        pack(f"<{len(chunks)}I", *offsets) + b"".join(chunks)


def named():
    entries = [(0, tmd()), (1, bank(bc1())), (11, pack("<4I32s32s", 2,0,32,0,b"BODY",b"BODY"))]
    blocks = [pack("<7I", 1,1,k,16,0,28,len(data))+data for k,data in entries]
    offsets = [60+sum(map(len, blocks[:i])) for i in range(3)]
    return pack("<15I", 1,3,0,*offsets,*map(len,blocks),0,1,11,1,1,1) + b"".join(blocks)


class TamsoftAssets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rom = fixture(self.root)

    def test_cat_inside_cpk(self):
        (self.rom/"actors.cpk").write_bytes(cpk("demo.cat", named()))
        s = ProducingPerfection(self.root)
        i, row = next((i,r) for i,r in enumerate(s.assets) if r.status == "model")
        self.assertEqual(row.details["CAT name"], "BODY")
        self.assertEqual(row.details["Diffuse"], "1 / 1")
        self.assertEqual(vita_tamsoft.model(s,row.archive,row.name,i)["missingDiffuse"],0)
        tex = s.assets[row.bindings[0]]
        self.assertEqual(s.payload(tex),bank(bc1()))
        self.assertEqual(tex.details["Layout"],"DDS bank")

    def test_dds_alias_and_bounds(self):
        valid = bank(b"", bc1(), bc1(True))
        self.assertEqual(bank_info(valid)["layers"],"8")
        self.assertEqual(bank_info(valid)["Slots"],"3")
        for raw in (valid[:-1], bank(bc1(),bc1()[:-1]), bank(bc1(), b""), bank(bytes(136))):
            with self.assertRaises(ValueError):
                bank_info(raw)

    def test_duplicate_names_and_scopes(self):
        def row(path, tag, status):
            return Asset("base", path, 0, self.root, status, {"CAT":f"{tag}/0","CAT name":"HEAD",
                         "Layout":"DDS bank" if tag else "TMD0","Slots":"2"}, slots=(0,1,2))
        model = row("hero.cat/0#0", 0, "model")
        tex = row("hero.cat/1#0.lds", 1, "image")
        wrong = row("alt.cat/1#0.lds", 1, "image")
        vita_bindings.prepare([model, tex, wrong])
        self.assertEqual(model.bindings, {0:1,1:1})
        vita_bindings.prepare([model, tex, tex])
        self.assertFalse(model.bindings)
        vita_bindings.prepare([model, model, tex])
        self.assertFalse(model.bindings)

    def test_loose_lds_and_native_extension(self):
        for name in ("tmd","tex"):
            (self.rom/name).mkdir()
        (self.rom/"tmd/actor.tmd2").write_bytes(tmd())
        (self.rom/"tex/actor.lds").write_bytes(bank(bc1()))
        (self.rom/"sheet.gxt").write_bytes(bank(bc1(),bc1()))
        s = ProducingPerfection(self.root)
        i,row = next((i,r) for i,r in enumerate(s.assets) if r.name.endswith("actor.tmd2"))
        self.assertEqual(row.details["Layout"],"TMD0")
        self.assertEqual(vita_tamsoft.model(s,row.archive,row.name,i)["missingDiffuse"],0)
        i,row = next((i,r) for i,r in enumerate(s.assets) if r.name.endswith("sheet.gxt"))
        self.assertEqual(s.image(row.archive,row.name,i,1,{},1).size,(2,2))
        with self.assertRaises(ValueError):
            s.image(row.archive,row.name,i,0,{},2)

    def test_unkeyed_motion(self):
        raw = bytearray(tmo()[:292])
        pack_into("<II",raw,48,0,0)
        pack_into("<II",raw,76+9*12,0,0)
        self.assertEqual(unkeyed(raw)["Tracks"],"2")
        (self.rom/"still.tmo").write_bytes(raw)
        s = ProducingPerfection(self.root)
        i,row = next((i,r) for i,r in enumerate(s.assets) if r.name.endswith("still.tmo"))
        self.assertEqual(row.status,"table")
        self.assertEqual(next(vita_tamsoft.data_rows(s,row.archive,row.name,i))["kind"],"TMO0")
        pack_into("<I",raw,80,1)
        with self.assertRaises(ValueError):
            unkeyed(raw)

    def test_duplicate_and_late_keys_are_graph_only(self):
        for pos, fmt, value, reason in ((68,"I",100,"duplicate"),(296,"h",4,"tail")):
            raw = bytearray(tmo())
            pack_into("<"+fmt,raw,pos,value)
            (self.rom/"motion.tmo").write_bytes(raw)
            s = ProducingPerfection(self.root)
            i,row = next((i,r) for i,r in enumerate(s.assets) if r.name.endswith("motion.tmo"))
            self.assertEqual(row.details["Graph only"],reason)
            self.assertNotIn("Rig",row.details)
            self.assertTrue(vita_tamsoft.describe(s,row.archive,row.name,i)["channels"])

    def test_strips_match_full_decode(self):
        from PIL import Image
        from tamsoft_assets import _half_bc7
        pixels = bytes(range(256))*17
        full = Image.frombytes("RGBA", (32,136), pixels, "bcn", (7,"BC7"))
        self.assertEqual(full.reduce(2).tobytes(),
                         _half_bc7(pixels,32,136).tobytes())

    def test_invalid_layout(self):
        for fmt in (0x8ef,0x2497,0x359f,0x65):
            raw = bytearray(tmd())
            pack_into("<H",raw,6,fmt)
            with self.assertRaises(ValueError):
                mesh(raw)

    def test_empty_cat_has_no_table(self):
        raw = pack("<7I",1,1,0,256,256,1,1).ljust(256,b"\0")+pack("<7I",0,1,1,256,0,256,0)
        (self.rom/"empty.cat").write_bytes(raw)
        row = next(r for r in ProducingPerfection(self.root).assets if r.name.endswith("empty.cat"))
        self.assertEqual((row.status,row.details["CAT"]),("file","0"))

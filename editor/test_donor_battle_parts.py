"""Synthetic MGP2 meshes, CWD keys, TI sprite sheets and backup records."""
import base64
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest

import numpy as np
from donor_battle_parts import data_rows, model, slots, image, supported
from donor_data import decode
from test_donor_cl3_children import collection, source
from test_donor_ism_materials import tid


def pac(game=4, **files):
    entries = {}
    for i, (name, data) in enumerate(files.items()):
        entries[name] = [SimpleNamespace(archive="x.pac", name=name, index=i, size=len(data))]

    def choose(path, archive):
        item, = (r for r in entries[path] if r.archive == archive)
        return item

    return SimpleNamespace(game=game, entries=entries, choose=choose, read=lambda r: files[r.name])


def mgp():
    data = bytearray(3088)
    struct.pack_into("<16s", data, 0, b"MGP2[2000.06.01]")
    tables = [(b"Surface", 1, 1584, 1144), (b"Polygon", 2, 2784, 304), (b"Point", 4, 2736, 48)]
    for i in range(32):
        item = tables[i] if i < 3 else (b"NonData", 0, 0, 0)
        struct.pack_into("<16s3I", data, 552+32*i, *item)
    struct.pack_into("<3I16s", data, 1584+524, 0, 2, 9999, b"Paint.dds")
    struct.pack_into("<12f", data, 2736, 0,0,0, 1,0,0, 1,1,0, 0,1,0)
    # Different UVs and a winding change across the shared point.
    for i, ids in enumerate(((0,1,2), (0,3,2))):
        pos = 2784+152*i
        struct.pack_into("<4H4x6f", data, pos, 3, *ids, i, 0, 1-i, 0, 1-i, 1)
        struct.pack_into("<9f", data, pos+92, *([0,0,1]*3))
    return data


def ti(order="<"):
    data = bytearray(1580)
    mark = b"TIL0001" if order == "<" else b"TIB0001"
    struct.pack_into(order+"8s8x6I12xI8xI", data, 0, mark, 296, 1, 1284, 2, 1076, 1, 1, len(data))
    struct.pack_into("<512s256s", data, 296, b"D:\\legacy\\Paint.png", b"Paint.png")
    struct.pack_into(order+"64s4I", data, 1076, b"Title", 0, 0, 0, 2)
    for i in range(2):
        x, y = 8*i, 1
        corners = (x, y, x+4, y, x+4, 3, x, 3)
        struct.pack_into(order+"8i8f", data, 1284+148*i+8, *corners,
                         *(c/(4 if j%2 else 8) for j,c in enumerate(corners)))
    return data


def cwd(order="<"):
    data = bytearray(4248)
    mark = b"CWDL002" if order == "<" else b"CWDB002"
    struct.pack_into(order+"7s57x2f", data, 0, mark, 1280, 720)
    for i, (name, n, stride, p) in enumerate(((b"CW_OBJECT",1,316,2780), (b"CW_KEY",2,76,3096),
                                              (b"CW_FILE",1,848,3248))):
        struct.pack_into(order+"32s3I", data, 320+44*i, name, n, stride, p)
    struct.pack_into("<64s", data, 2788, b"Object")
    struct.pack_into(order+"32i", data, 2780+112, *([-1]*8+[0]+[-1]*23))
    struct.pack_into(order+"64sI512s", data, 3248, b"Effect", 2, b".\\effect.TI")
    for i in range(2):
        at = 4096+76*i
        struct.pack_into(order+"7i", data, 3096+76*i, 8, 15*i, 76, at, 0, -1 if i else 1, i-1)
        struct.pack_into(order+"2I60x2I", data, at, 3, 68, 0, 0)
    return data


class BattleParts(unittest.TestCase):
    def test_nested_links_use_the_selected_local_directory(self):
        inner = collection(("m.mgp2", mgp(), [2]), ("Paint.tid", tid((255,0,0)), []),
                           ("paint.tid", tid((0,0,255)), []), ("effect.TI", ti(">"), [2]),
                           ("main.CWD", cwd(">"), [3]))
        raw = collection(("sub.CL3", inner, []), ("Paint.tid", tid((0,255,0)), []))
        src, a, n = source(raw), "test.pac", "skill/item.cl3"
        indexed = {r["key"]: r["kind"] for r in decode(raw, n, 4)}
        self.assertEqual([indexed["0."+str(i)] for i in range(5)],
                         ["MGP2_MODEL","CL3","CL3","TI_DATA","CWD_DATA"])
        part, = model(src, a, n+"@model/0.0.mgp2", 54)["meshes"][0]["parts"]
        ref, = part["sourceMaps"]
        self.assertEqual((ref["path"], ref["index"]), (n+"@image/0.2", 54))
        for key, link in [("0.4.cwd","@data/0.3.ti"), ("0.3.ti","@image/0.2"), ("0.0.mgp2","@image/0.2")]:
            rows = list(data_rows(src, a, n+"@data/"+key, 54))
            self.assertEqual({r["link"] for r in rows if r.get("link")}, {n+link})
        info = {}
        sprite = image(src, a, n+"@data/0.3.ti@image/1", 54, 0, info)
        self.assertEqual(info["sheet"], n+"@image/0.2")
        self.assertEqual(sprite.getpixel((1,1)), (0,0,255,255))
        for bad in ("@model/0.0.ti","@data/0.0.0.ti","@data/00.0.ti","@data/0.3.cwd",
                    "@data/0.4.ti","@data/0.2.mgp2","@model/0.4.mgp2"):
            with self.assertRaises(ValueError):
                list(data_rows(src, a, n+bad, 54))

    def test_cpk_row_and_entry_id_are_independently_validated(self):
        from test_console_tid import file
        pixels = file(0x90, 2, 2, bytes((4,5,6,255))*4)
        raw = collection(("m.mgp2", mgp(), [1]), ("renamed.tid", pixels, []))
        arc, path = "GAME2.cpk", "SKILL/1.CL3"
        table = {path:(127, 44, 0, len(raw), len(raw))}
        src = SimpleNamespace(game=17, archives={"GAME2":Path(arc)}, table=lambda _:table,
                              read=lambda arc, name:raw)
        mesh = path+"#127@model/0.mgp2"
        draw, = model(src, arc, mesh, 44)["meshes"][0]["parts"]
        ref, = draw["sourceMaps"]
        self.assertEqual((ref["path"], ref["original"], ref["index"]), (path+"#127@image/1","Paint.dds",44))
        for name, idx in [(mesh,127), (path+"#44@model/0.mgp2",44), (path+"@model/0.mgp2",44)]:
            with self.assertRaises(ValueError):
                slots(src,arc,name,idx)

    def test_ti_without_link_accepts_only_one_matching_local_file(self):
        for names, valid in [((), False), (("other.tid",), False), (("Paint.tid",), True),
                             (("PAINT.tid","paint.tid"), False)]:
            raw = collection(("effect.TI", ti(), []), *((n,tid(),[]) for n in names))
            src, a, n = source(raw), "test.pac", "skill/item.cl3@data/0.ti"
            rows = list(data_rows(src, a, n, 54))
            self.assertEqual(rows[-1]["kind"], "TI_SPRITE" if valid else "TI_REGION")
            self.assertEqual(bool(rows[-1].get("link")), valid)
            if not valid:
                with self.assertRaises(ValueError):
                    image(src,a,n+"@image/0",54,0,{})

    def test_cwd_uses_sparse_ti_ids_instead_of_row_numbers(self):
        atlas, animation = ti(">"), cwd()
        struct.pack_into(">I", atlas, 1076+64, 12)
        struct.pack_into("<I", animation, 4096+68, 12)
        raw = collection(("main.CWD", animation, [1]), ("effect.TI", atlas, []))
        src, a, n = source(raw), "test.pac", "skill/item.cl3@data/"
        rows = list(data_rows(src, a, n+"1.ti", 54))
        self.assertEqual([r["key"] for r in rows if r["kind"]=="TI_BLOCK"], ["12"])
        events = [r for r in data_rows(src, a, n+"0.cwd", 54) if r["kind"]=="CW_KEY"]
        self.assertIn("Title\nTI_BLOCK #12", events[0]["fields"])
        self.assertIn("TI_BLOCK #0", events[1]["fields"])
        self.assertNotIn("Title", events[1]["fields"])
        self.assertEqual(events[1]["link"], n+"1.ti")

    def test_ti_fractional_borders_and_nonrectangular_frame(self):
        data = ti()
        for k, (bottom, v) in enumerate(((438,438/512), (474,474.5/512))):
            struct.pack_into("<8i8f", data, 1284+8+148*k, 0,0,512,0,512,bottom,256,bottom,
                             0.,0.,1.,0.,1.,v,.5,v)
        src = pac(**{"test.ti":data,"paint.tid":tid()})
        info = {}
        sprite = image(src,"x.pac","test.ti@image/1",0,0,info)
        self.assertEqual(info["sourceSize"], (512,512))
        self.assertEqual(sprite.getpixel((0,3))[3], 0)
        self.assertEqual(sprite.getpixel((3,3))[3], 255)

    def test_static_object_has_no_keys_or_files(self):
        raw = cwd()[:3096]
        struct.pack_into("<32i", raw, 2780+112, *([-1]*32))
        for i in (1, 2):
            struct.pack_into("<I", raw, 320+44*i+32, 0)
            struct.pack_into("<I", raw, 320+44*i+40, len(raw))
        args = (pac(**{"empty.cwd":raw}), "x.pac", "empty.cwd", 0)
        self.assertEqual([r["kind"] for r in data_rows(*args)], ["CWD","CW_OBJECT"])
        struct.pack_into("<i", raw, 2780+112, 0)
        with self.assertRaises(ValueError):
            list(data_rows(*args))

    def test_mgp_preserves_corner_uv_normals_and_links(self):
        src = pac(**{"x/m.mgp2": mgp(), "x/paint.tid": tid()})
        args = (src, "x.pac", "x/m.mgp2", 0)
        self.assertEqual(slots(*args), [dict(name="Surface 0", triangles=2, images=["Paint.dds"])])
        self.assertEqual([r["link"] for r in data_rows(*args) if "link" in r], ["x/paint.tid"])
        view = model(*args)
        draw, = view["meshes"]
        self.assertEqual(view["missingDiffuse"], 0)
        part, = draw["parts"]
        self.assertEqual(part["sourceMaps"][0]["index"], 1)
        indices = np.frombuffer(base64.b64decode(part["indices"]), "<i4").reshape(-1, 3)
        np.testing.assert_array_equal(indices, [[0,1,2], [5,4,3]])
        uv = np.frombuffer(base64.b64decode(draw["uv"]), "<f4").reshape(-1, 2)
        np.testing.assert_array_equal(uv[[0,3]], [[0,0], [1,0]])
        # Another archive has the same path. Do not mix the two.
        src.entries["x/paint.tid"][0].archive = "other.pac"
        self.assertEqual(model(*args)["missingDiffuse"], 1)
        self.assertFalse(any("link" in r for r in data_rows(*args)))

    def test_mgp_validates_tables_surface_span_and_corner_data(self):
        for pos, fmt, val in [(552+20, "<I", 1536), (1584+528, "<I", 1), (2786, "<H", 4),
                              (2784+12, "<f", float("nan")), (2784+92, "<f", float("inf"))]:
            raw = mgp()
            struct.pack_into(fmt, raw, pos, val)
            with self.assertRaises(ValueError):
                model(pac(**{"x.mgp2":raw}), "x.pac", "x.mgp2", 0)
        raw = mgp()
        struct.pack_into("<32s", raw, 1584+536, b"../Paint.png")
        with self.assertRaises(ValueError):
            slots(pac(**{"x.mgp2":raw}), "x.pac", "x.mgp2", 0)

    def test_ti_laid_out_on_an_earlier_sheet_and_tiled(self):
        src = pac(**{"fx/menu.ti": ti(), "fx/paint.tid": tid()})
        rows = list(data_rows(src,"x.pac","fx/menu.ti",0))
        sprites = [r for r in rows if r["kind"] == "TI_SPRITE"]
        self.assertEqual([r["link"] for r in sprites], ["fx/paint.tid"]*2)
        for row in sprites:
            info = {}
            cropped = image(src, "x.pac", "fx/menu.ti@image/"+row["key"], 0, 0, info)
            self.assertEqual((info["sheetIndex"], info["sourceSize"], info["sheetSize"]), (1,(8,4),(4,4)))
            self.assertEqual((info["sheetRegion"], cropped.size), ((0,1,2,3),(2,2)))
            self.assertEqual(cropped.getpixel((1,1)), (40,65,215,255))
        for key, index, level, layer in [("00",0,0,0), ("2",0,0,0), ("0",1,0,0), ("0",0,1,0), ("0",0,0,1)]:
            with self.assertRaises(ValueError):
                image(src, "x.pac", "fx/menu.ti@image/"+key, index, level, {}, layer)

    def test_ti_checks_both_file_labels_sheet_block_and_uv(self):
        for pos, fmt, val in [(808,"<c",b"X"), (1284+80,"<I",1), (1076+76,"<I",3),
                              (1284+40,"<f",.2), (1284+48,"<f",float("nan")), (64,"<I",0)]:
            raw = ti()
            struct.pack_into(fmt, raw, pos, val)
            with self.assertRaises(ValueError):
                list(data_rows(pac(**{"sprite.ti":raw}),"x.pac","sprite.ti",0))

    def test_cwd_chain_events_and_parent_ids(self):
        raw = cwd()
        files = {"SKILL/1.CWD": raw, "SKILL/Effect.TI": ti()}
        table = {n:(i+19, i+7, 0, len(b), len(b)) for i, (n,b) in enumerate(files.items())}
        src = SimpleNamespace(game=17, archives={"GAME2":Path("GAME2.cpk")}, table=lambda arc:table,
                              read=lambda arc, name: files[name])
        args = (src,"GAME2.cpk","SKILL/1.CWD#19",7)
        rows = list(data_rows(*args))
        self.assertEqual([r["link"] for r in rows if r.get("link")], ["SKILL/Effect.TI#20"]*3)
        self.assertIn("TI_BLOCK #0", rows[-1]["fields"])
        for path, index in [("SKILL/1.CWD",7), ("SKILL/1.CWD#19",19), ("SKILL/1.CWD#7",7)]:
            with self.assertRaises(ValueError):
                data_rows(src,"GAME2.cpk",path,index)
        for pos,val in [(3096+20,0), (3172+24,-1), (3096+12,4095), (4096+72,1), (3096+16,1)]:
            files["SKILL/1.CWD"] = cwd()
            struct.pack_into("<i",files["SKILL/1.CWD"],pos,val)
            with self.assertRaises(ValueError):
                list(data_rows(*args))

    def test_backups_use_original_table_readers(self):
        raw = struct.pack("<4s7I", b"SSAD",0x33200,0,6,0,1,60,100)
        raw += struct.pack("<4sI4sI4s",b"PART",0,b"NAME",4,b"Arm")
        s = pac(3, **{"title.ssa.bak":raw})
        self.assertIn("Arm",list(data_rows(s,"x.pac","title.ssa.bak",0))[-1]["text"])
        psf = struct.pack("<4s4IHHIII4sI",b"\0PSF",0x101,36,40,1,0,0x404,4,4,0,b"tag",32)
        name = "sce_sys/param.sfo.backup"
        row, = data_rows(pac(2, **{name:psf}),"x.pac",name,0)
        self.assertEqual((row["kind"],row["key"],row["text"]), ("SFO","tag","32"))
        for game, name in [(3,"x.bak"),(4,"x.ssa.bak"),(2,"foo.sfo.backup"),(17,"x.ti#1@image/0"),
                           (17,"a.mgp2"),(2,"../x.ti"),(5,"x.cwd"),(4,"x.mgp2#1")]:
            self.assertFalse(supported(game,name))


if __name__ == "__main__":
    unittest.main()

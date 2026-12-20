"""Read the actual ISM2 indices and UV buffers, including paged CL3 data."""
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest

from donor_ism_diagnostics import data_rows, supported
from donor_static import _layout
from test_donor_cl3_children import collection, source, triangle
from test_donor_battle_parts import pac
from test_donor_ism_materials import tid
from test_motion_channels import fixture


def mesh(count, *, damaged=False, wide=False):
    """Reuse the real effect layout with a longer source index buffer."""
    raw = bytearray(triangle())
    _, children, sections = _layout(raw, False)
    geom, group = children(children(sections[11])[0])
    if damaged:
        # A skinned mesh with one bad vertex. The second face remains valid.
        struct.pack_into("<2I", raw, 56, 50, len(raw))
        raw.extend(struct.pack("<3I", 50, 12, 0))
        base = len(raw)
        for i in range(101):
            x = i % 8
            y = i // 8
            point = [float("nan")]*3 if not i else [x, y, 0]
            raw.extend(struct.pack("<3f8e4x", *point, 0, 0, 1, x, 1, 0, 0, y))
        struct.pack_into("<I", raw, geom+16, 101)
        for stream in children(geom):
            struct.pack_into("<I", raw, stream+20, base)
    pos = len(raw)
    struct.pack_into("<I", raw, group+16, pos)
    raw.extend(struct.pack("<5I", 69, 20, 3*count, 7 if wide else 5, 0))
    fmt = "<3I" if wide else "<3H"
    raw.extend(struct.pack(fmt, 0, 1, 2))
    raw.extend(struct.pack(fmt, 1, 2, 3 if damaged else 0)*(count-1))
    struct.pack_into("<I", raw, 16, len(raw))
    return bytes(raw), pos+20


class Inspector(unittest.TestCase):
    def test_compact_sampler_must_point_into_the_same_material(self):
        for valid in (True,False):
            raw = bytearray(triangle())
            _, children, sections = _layout(raw,False)
            material = children(sections[97])[0]
            surface = children(children(material)[0])[0]
            param = children(children(children(sections[98])[0])[0])[0]
            field = len(raw)
            raw.extend(struct.pack("<4I",106,16,0,2))
            struct.pack_into("<I",raw,material+28,len(raw))
            raw.extend(struct.pack("<5I",108,12,2,surface,field))
            struct.pack_into("<6I",raw,param,3,2,2,field if valid else surface,2,8)
            struct.pack_into("<I",raw,16,len(raw))
            rows = data_rows(pac(**{"x/item.ism2":bytes(raw)}),"x.pac","x/item.ism2",0)
            image, = [r for r in rows if r["kind"]=="ISM2_MAP"]
            self.assertEqual(image["offset"],param if valid else material)
            self.assertEqual("albedo" in image["fields"],valid)

    def test_pac_and_missing_map(self):
        shape, image = "x/item.ism2", "x/texture/paint.tid"
        raw = triangle()
        for present in (True, False):
            files = {shape: raw}
            if present:
                files[image] = tid()
            rows = data_rows(pac(**files), "x.pac", shape, 0)
            self.assertEqual([x["kind"] for x in rows],
                             ["ISM2", "ISM2_MESH", "ISM2_MATERIAL", "ISM2_MAP", "ISM2_FACE"])
            self.assertIn("UV   0 0 … 1 1", rows[0]["fields"])
            self.assertIn("paint.dds", rows[2]["fields"])
            channel, face = rows[-2:]
            self.assertIn("albedo", channel["fields"])
            self.assertEqual(struct.unpack_from("<I", raw, channel["offset"])[0], 3)
            self.assertEqual(struct.unpack_from("<3H", raw, face["offset"]), (0, 1, 2))
            self.assertIn("#1   XYZ   1 0 0   N   0 0 1   UV   1 0", face["fields"])
            if present:
                self.assertEqual((channel["link"], channel["mediaArchive"], channel["mediaIndex"]),
                                 (image, "x.pac", 1))
            else:
                self.assertFalse({"link", "mediaArchive", "mediaIndex"} & channel.keys())
                self.assertIn(image, channel["fields"])

    def test_last_page_offsets_with_16_and_32_bit_indices(self):
        for wide in (False, True):
            raw, base = mesh(261, wide=wide)
            s = pac(**{"x/item.ism2":raw})
            def rows(path):
                return data_rows(s, "x.pac", path, 0)
            item = "x/item.ism2"
            pages = [x for x in rows(item) if x["kind"] == "ISM2_RANGE"]
            self.assertEqual([x["link"] for x in pages], [item+"@faces/0.0", item+"@faces/0.256"])
            self.assertEqual([x["offset"] for x in pages], [base, base+256*(12 if wide else 6)])
            first, last = (rows(x["link"]) for x in pages)
            self.assertEqual((len(first), len(last)), (256, 5))
            self.assertEqual([x["key"] for x in last], list(map(str, range(256,261))))
            self.assertTrue(last[-1]["text"].endswith("1 2 0"))
            for key in ("0.1", "0.512", "1.0", "00.0", "0.0256", "0.0@faces/0.0", "-1.0", "0.０"):
                with self.assertRaises(ValueError, msg=key):
                    rows(item+"@faces/"+key)

    def test_cl3_indices_instead_of_duplicate_leaf_names(self):
        raw, _ = mesh(257)
        sub = collection(("shape.ism2", raw, [2]), ("paint.tid", tid(), []),
                         ("PAINT.tid", tid((1,2,3)), []), ("idle.ism2", fixture("<"), []))
        s = source(collection(("E01.cl3", sub, [])))
        for tag in ("@model/", "@data/"):
            path = "skill/item.cl3"+tag+"0.0.ism2"
            rows = data_rows(s, "test.pac", path, 54)
            image, = [x for x in rows if x["kind"]=="ISM2_MAP"]
            self.assertEqual((image["link"],image["mediaIndex"]), ("skill/item.cl3@image/0.2",54))
            end = rows[-1]["link"]
            self.assertEqual(end, path+"@faces/0.256")
            face, = data_rows(s, "test.pac", end, 54)
            self.assertEqual(face["key"],"256")
            for invalid in ("0.1.ism2","0.3.ism2","0.0.0.ism2","00.0.ism2"):
                with self.assertRaises(ValueError):
                    data_rows(s,"test.pac","skill/item.cl3"+tag+invalid,54)
            with self.assertRaises(ValueError):
                data_rows(s,"test.pac",path,55)

    def test_unlinked_image_has_no_jump(self):
        s = source(collection(("shape.ism2", triangle(), []), ("paint.tid", tid(), [])))
        rows = data_rows(s, "test.pac", "skill/item.cl3@data/0.ism2", 54)
        image, = [x for x in rows if x["kind"]=="ISM2_MAP"]
        self.assertNotIn("link", image)
        self.assertIn("albedo", image["fields"])

    def test_texture_bundle_alone_does_not_confirm_a_map(self):
        for name in ("other.tid","paint.tid"):
            raw = collection((name, tid(), []))
            s = pac(**{"x/item.ism2":triangle(),"x/texture/001.cl3":raw})
            rows = data_rows(s,"x.pac","x/item.ism2",0)
            image, = [x for x in rows if x["kind"]=="ISM2_MAP"]
            if name=="paint.tid":
                self.assertEqual(image["link"], "x/texture/001.cl3#paint.tid")
            else:
                self.assertNotIn("link",image)

    def test_cpk_path_keeps_both_ordinals(self):
        shape, image = "MODEL/ITEM.ism2", "MODEL/TEXTURE/paint.tid"
        files = {shape:triangle(), image:tid()}
        table = {p:(127+k,44+k,0,len(b),len(b)) for k,(p,b) in enumerate(files.items())}
        s = SimpleNamespace(game=17,archives={"GAME2":Path("GAME2.cpk")},
                            table=lambda _:table,read=lambda _,name:files[name])
        rows = data_rows(s,"GAME2.cpk",shape+"#127",44)
        link, = [x for x in rows if x["kind"]=="ISM2_MAP"]
        self.assertEqual((link["link"],link["mediaIndex"]),(image+"#128",45))
        for suffix, ident in (("",44),("#0127",44),("#44",44),("#127",127)):
            with self.assertRaises(ValueError):
                data_rows(s,"GAME2.cpk",shape+suffix,ident)

    def test_nan_keeps_source_face_and_uv(self):
        raw, base = mesh(300,damaged=True)
        s = pac(**{"x/item.ism2":raw})
        rows = data_rows(s,"x.pac","x/item.ism2",0)
        self.assertIn("300   →   299", rows[0]["fields"])
        self.assertIn("101   →   100", rows[0]["fields"])
        skipped, = [r for r in rows if r["kind"]=="ISM2_SKIPPED"]
        self.assertEqual(skipped["offset"], base)
        self.assertIn("XYZ   NaN NaN NaN", skipped["fields"])
        self.assertIn("UV   0 0", skipped["fields"])
        page = data_rows(s,"x.pac","x/item.ism2@faces/0.0",0)
        self.assertEqual(page[0], skipped)
        self.assertTrue(page[1]["text"].endswith("1 2 3"))

    def test_small_mesh_lists_a_skipped_triangle_only_once(self):
        raw, _ = mesh(2,damaged=True)
        rows = data_rows(pac(**{"x/item.ism2":raw}),"x.pac","x/item.ism2",0)
        skipped, = [r for r in rows if r["kind"]=="ISM2_SKIPPED"]
        self.assertEqual(skipped["key"],"0")
        kept, = [r for r in rows if r["kind"]=="ISM2_FACE"]
        self.assertEqual(kept["key"],"1")

    def test_reflected_face_and_missing_face_in_one_stream(self):
        data, indices = mesh(20,damaged=True)
        raw = bytearray(data)
        _, children, sections = _layout(raw,False)
        geom, _ = children(children(sections[11])[0])
        base = len(raw)
        # Vertex 0 has exactly one reflected UV twin and four verified
        # neighbors. Vertex 10 has no twin and belongs to just one face.
        xy = [(1,0), (-1,0), (1,1), (2,0), (1,-1), (0,0),
              (-1,1), (-2,0), (-1,-1), (0,0)]
        for i in range(210):
            x,y = xy[i] if i<len(xy) else (i,i)
            point = [float("nan")]*3 if i in (0,10) else [x,y,0]
            raw.extend(struct.pack("<3f8e4x", *point, 0,0,1, abs(x), 1,0,0,y))
        struct.pack_into("<I",raw,geom+16,210)
        for stream in children(geom):
            struct.pack_into("<I",raw,stream+20,base)
        faces = [(center,start+j,start+(j+1)%4) for center,start in ((0,2),(1,6)) for j in range(4)]
        faces += [(10,11,12)]+[(11,12,13)]*11
        for j,face in enumerate(faces):
            struct.pack_into("<3H",raw,indices+6*j,*face)
        struct.pack_into("<I",raw,16,len(raw))
        s = pac(**{"x/item.ism2":bytes(raw)})
        rows = data_rows(s,"x.pac","x/item.ism2",0)
        skipped, = [r for r in rows if r["kind"]=="ISM2_SKIPPED"]
        self.assertEqual(skipped["key"],"8")
        page = data_rows(s,"x.pac","x/item.ism2@faces/0.0",0)
        self.assertEqual(page[0]["kind"],"ISM2_FACE")
        self.assertIn("XYZ   NaN NaN NaN",page[0]["fields"])
        self.assertEqual(page[8],skipped)

    def test_empty_scene_and_address_validation(self):
        raw = bytearray(100)
        struct.pack_into("<4s12x2I8x8I", raw, 0, b"ISM2", 100, 2, 33, 48, 3, 80, 33, 12, 1, 64)
        struct.pack_into("<5I", raw, 80, 3, 20, 0, 0, 0)
        s = pac(**{"x/item.ism2":bytes(raw)})
        row, = data_rows(s,"x.pac","x/item.ism2",0)
        self.assertEqual(row["kind"],"empty")
        with self.assertRaises(ValueError):
            data_rows(s,"x.pac","x/item.ism2@faces/0.0",0)
        for game,path in ((1,"./x.ism2"), (2,"../x.ism2"), (3,"x.ism2#2"), (5,"x/..//x.ism2"),
                          (4,"x.ism2@model/0.ism2"), (4,"x.ism2a123"), (17,"a.cl3@data/0.ism2"),
                          (16,"a.cl3#013@model/0.ism2"), (21,"x.ism2#3"), (4,"x.ism2@faces/0.0\n")):
            self.assertFalse(supported(game,path))
        self.assertTrue(supported(4,"model/attach/t2440/model.ism2a05756"))
        self.assertTrue(supported(16,"a.cl3#13@model/0.5.ism2@faces/1.256"))


if __name__ == "__main__":
    unittest.main()

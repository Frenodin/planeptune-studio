"""Synthetic fixtures only. Set SUPER_RPG_ROOT to include the read-only PC game checks."""
from io import StringIO
import json
import os
from pathlib import Path
from struct import pack, unpack_from
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

import super_rpg as rpg
from super_rpg_audio import decode, _page
from super_rpg_atlas import Region, regions
from super_rpg_data import languages
from super_rpg_json import JsonRig
from super_rpg_playback import serve
from super_rpg_pose import Pose, interpolate, order_slots
from super_rpg_spine import Reader
from super_rpg_render import straight_alpha


def _text(s):
    v = s.encode()
    return pack("<I", len(v))+v+bytes(-len(v)%4)


def _sample(mode=2, channels=1, n=64):
    size = channels*(n*2 if mode == 2 else 36)
    return (pack("<4s6I", b"FSB5", 1, 1, 8, 0, size, mode)+bytes(32)+
            pack("<II", 16+32*(channels-1), n*4)+bytes(size))


class AudioTests(unittest.TestCase):
    def test_wave(self):
        for kind,expected in [(2,1),(7,0x69)]:
            for channels in [1,2]:
                data = decode(_sample(kind,channels),channels,44100,64/44100)
                self.assertEqual(data[:4],b"RIFF")
                self.assertEqual(unpack_from("<I",data,4)[0],len(data)-8)
                self.assertEqual(unpack_from("<HH",data,20),(expected,channels))
                self.assertEqual(unpack_from("<I",data,data.index(b"fact")+8)[0],64)

    def test_short_or_wrong_stream(self):
        for raw in (_sample()[:-1],bytes(70),_sample(7,1,63),_sample(15)):
            with self.assertRaises(ValueError):
                decode(raw,1,44100,64/44100)
        with self.assertRaises(ValueError):
            decode(_sample(),2,44100,64/44100)

    def test_full_lacing_segment(self):
        raw = _page(1,0,[bytes(255),b"xy"])
        self.assertEqual(raw[:4], b"OggS")
        self.assertEqual(raw[26:30],bytes([3,255,0,2]))


class SpineTests(unittest.TestCase):
    def test_binary_setup(self):
        header = b"\x00\x073.6.52"+pack(">ffB",3.,2.,0)
        bone = b"\x01\x05root"+pack(">8fB",0,1,3,1,1,0,0,4,0)
        rig = Reader(header+bone+bytes(8)).setup().scan()
        self.assertEqual(rig.bones,["root"])
        self.assertEqual(rig.parents,[-1])
        self.assertEqual(rig.clips,{})
        with self.assertRaises(ValueError):
            Reader(header+bone+bytes(9)).setup().scan()

    def test_json_weighted_deformed_and_draw_order(self):
        doc = dict(skeleton=dict(spine="3.6.52"),bones=[dict(name="root"),dict(name="a",parent="root",x=2)],
                   slots=[dict(name="draw",bone="root",attachment="tri")])
        triangle = dict(type="mesh",uvs=[0,0,1,0,0,1],triangles=[0,1,2],
                        vertices=[2,0,0,0,.5,1,0,0,.5,1,0,1,0,1,1,0,0,1,1])
        doc["skins"] = {"default":{"draw":{"tri":triangle}}}
        doc["animations"] = {"move":{
            "bones":{"a":{"translate":[dict(time=0),dict(time=1,x=4)]}},
            "deform":{"default":{"draw":{"tri":[dict(time=0),dict(time=1,offset=5,vertices=[8])]}}}}}
        rig = JsonRig(json.dumps(doc).encode())
        pose = Pose(rig,rig.selected("move"),.5)
        np.testing.assert_allclose(pose.coordinates(0,pose.attachment(0)),[[2,0],[1,4],[0,1]],atol=1e-12)
        self.assertEqual(order_slots(4,[(1,2)]),[0,2,3,1])
        self.assertEqual(interpolate((0,0,1),(1,0,0),.8),0)
        self.assertAlmostEqual(interpolate((0,0,(.1,.1,.9,.9)),(1,0,0),.3),.3)

    def test_rotated_region_and_premultiplied_colour(self):
        atlas = "\np.png\nsize: 40, 50\nbutton\n  rotate: true\n  xy: 1, 2\n\nq.png\nsize: 3, 5\n"
        self.assertEqual([x[0] for x in regions(atlas)],["p.png","q.png"])
        reg = Region(0,(1,2),(4,6),(4,6),(0,0),True)
        np.testing.assert_allclose(reg.uv(np.array([[0,0],[1,0],[0,1]]),(10,10)),[[.1,.6],[.1,.2],[.7,.6]])
        pic = straight_alpha(Image.new("RGBA",(1,1),(64,32,8,128)))
        self.assertEqual(pic.getpixel((0,0)),(128,64,16,128))

    def test_server_recovers_and_honours_skin(self):
        out = StringIO()
        source = Mock()
        commands = [b'{"count":13}',b'{"start":false}',b'{"skin":"a","clip":"test","start":4,"count":3}']
        with patch("super_rpg_playback.playback",return_value={"frames":[]}) as play:
            serve(source,"file","path",1,commands,out)
            play.assert_called_once_with(source,"file","path",1,"test",4,3,"a")
        replies = [json.loads(v) for v in out.getvalue().splitlines()]
        self.assertEqual(["error" in v for v in replies],[True,True,False])


class MetadataTests(unittest.TestCase):
    def test_mesh_records_and_bounds(self):
        entry = rpg.Resource("resources.assets",1,"sample.mesh",0,"Mesh",1)
        obj = Mock(path_id=1)
        src = Mock()
        src.choose.return_value = entry
        src.obj.return_value = obj
        channels = [SimpleNamespace(dimension=0) for _ in range(8)]
        for i,offset,dimension in ((0,0,3),(1,12,3),(3,24,2),(7,32,4)):
            channels[i] = SimpleNamespace(stream=0,offset=offset,dimension=dimension,format=0)
        verts = b"".join(pack("<12f",x,y,0,0,0,1,x,y,1,0,0,1)
                         for x,y in ((0,0),(1,0),(0,1)))
        stream = SimpleNamespace(m_VertexCount=3,m_DataSize=verts,m_Channels=channels)
        sub = SimpleNamespace(topology=0,firstByte=0,indexCount=3,firstVertex=0,vertexCount=3,baseVertex=0)
        for mode,fmt in enumerate(("<3H","<3I")):
            for last in (2,3):
                index = pack(fmt,0,1,last)
                obj.read.return_value = SimpleNamespace(m_Name="sample",m_VertexData=stream,m_SubMeshes=[sub],
                                                        m_IndexFormat=mode,m_IndexBuffer=index)
                obj.get_raw_data.return_value = pack("<I",len(index))+index+pack("<I",len(verts))+verts
                result = rpg.data_rows(src,entry.archive,entry.name,entry.index)
                if last == 3:
                    with self.assertRaises(ValueError):
                        list(result)
                else:
                    rows = list(result)
                    self.assertEqual([r["kind"] for r in rows],["Mesh"]+["Vertex"]*3+["SubMesh","Triangle"])
                    self.assertEqual(rows[1]["offset"],8+len(index))
                    self.assertIn("UV0 = (1.0, 0.0)",rows[2]["fields"])
                    self.assertEqual(rows[-1]["offset"],4)
                    self.assertIn("(0, 1, 2)",rows[-1]["fields"])

    def test_footers_determine_locale_order(self):
        header = _text("private")*4+bytes(8)+pack("<I",1)
        term = _text("Items/key")+bytes(4)+_text("")+pack("<I",2)+_text("one")+_text("一")
        term += pack("<I",2)+_text("")*2+pack("<I",2)+bytes(4)
        footer = pack("<I",2)+_text("EN")+_text("en")+bytes(4)+_text("JP")+_text("ja")+bytes(4)
        row, = languages(header+term+footer,32)
        self.assertEqual(row["offset"],32+len(header))
        self.assertEqual(row["kind"],"item")
        self.assertIn("JP (ja)  一",row["fields"])
        self.assertNotIn("private",json.dumps(row))

    def test_path_and_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            source = rpg.SuperRPG.__new__(rpg.SuperRPG)
            source.data = path/"data"
            source.data.mkdir()
            (path/"external").write_bytes(b"other")
            with self.assertRaises(ValueError):
                source.path("../external")
        source._tables = {"ok":{1:rpg.Resource("ok",1,"sprite",16,"Sprite")}}
        self.assertEqual(source.choose("ok","sprite",1).size,16)
        with self.assertRaises(ValueError):
            source.choose("ok","different",1)


@unittest.skipUnless(os.environ.get("SUPER_RPG_ROOT"),"set SUPER_RPG_ROOT to a local PC installation")
class InstalledTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = rpg.SuperRPG(os.environ["SUPER_RPG_ROOT"])

    def test_playable_forms(self):
        actors = list(self.src.characters())
        self.assertEqual(len(actors),8)
        self.assertEqual(sum(len(x["forms"]) for x in actors),12)
        form = actors[0]["forms"]["normal"]
        pic = rpg.image(self.src,form["portraitArchive"],form["portrait"],form["portraitId"])
        self.assertIsNotNone(pic.getbbox())
        result = rpg.playback(self.src,form["meshArchive"],form["mesh"],form["meshId"],count=2)
        self.assertIn("Run",result["clips"])
        self.assertEqual(len(set(result["frames"])),2)

    def test_plane_mesh_data(self):
        key = "meshes/resources.assets/Plane001.mesh"
        result = list(rpg.data_rows(self.src,"resources.assets",key,2262))
        self.assertEqual(sum(r["kind"]=="Vertex" for r in result),81)
        self.assertEqual(sum(r["kind"]=="Triangle" for r in result),128)

    def test_original_stage_materials(self):
        path = "meshes/resources.assets/Plane001.mesh"
        base = rpg.preview(self.src, "resources.assets", path, 2262)
        self.assertEqual(len(base["sourcePlacements"]),3)
        seen = {}
        for use in base["sourcePlacements"]:
            scene = rpg.preview(self.src,"resources.assets",path+"@use/"+str(use["id"]),2262)
            self.assertEqual(scene["missingDiffuse"],0)
            part = scene["meshes"][0]["parts"][0]
            seen[use["name"]] = part["sourceMaps"][0]["index"]
        self.assertEqual(seen,{"lastation_road_fight":1169,"leanbox_forest_fight":2093,"forest_cutscenes":2093})
        with self.assertRaises(ValueError):
            rpg.preview(self.src,"resources.assets",path+"@use/1",2262)

    def test_language_and_map(self):
        entry, = [v for v in self.src.table(rpg.ASSETS).values() if v.name.endswith("/I2Languages.asset")]
        records = rpg.data_rows(self.src,entry.archive,entry.name,entry.index)
        self.assertEqual(sum(1 for _ in records),22231)
        code,selection,cells = rpg.cells(self.src,"levels/018/leanbox_city.unity")
        self.assertEqual((code,selection),("0018","000"))
        key,(objects,pictures,meta) = next(cells)
        self.assertEqual(key,selection)
        self.assertTrue(objects and pictures and meta["_logic"] and meta["_colliders"]["ground"])


if __name__ == "__main__":
    unittest.main()

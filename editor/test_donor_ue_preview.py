"""Synthetic UE4 package selection, texture, mapped geometry and level tests."""
from io import StringIO
from struct import pack, pack_into
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np

from donor_ue_core import _header_types, reference, select, virtual
from donor_ue_data import Package
from donor_ue_material import Surface, _role
from donor_ue_mesh import Mesh, Reader, _parts, _static, _view
from donor_ue_model import material_slots, render
from donor_ue_preview import serve
from donor_ue_texture import Texture
from donor_ue_world import Level, PAGE, _foliage, _pages, choices, matrix
from four_go import ARCHIVE
from test_donor_data_ue import build, string


def texture(cube=False,streamed=False,first=0):
    codec = "PF_B8G8R8A8"
    size = 1<<first
    faces = 6 if cube else 1
    data = b"".join(bytes((2,3,n,255)) for n in range(faces))
    raw = bytearray(b"\1\0\1\0\1\0\0\0"+bytes(8)+pack("<4I",0,size,size,faces))
    raw += string(codec)+pack("<2I",first,1)
    raw += pack("<4IQ",1,1 if streamed else 72,len(data),len(data),0 if streamed else len(raw)+24)
    if not streamed:
        raw += data
    raw += pack("<2I",1,1)
    pack_into("<I",raw,16,len(raw))
    raw += bytes(8)
    end = len(raw)
    if streamed:
        raw += data
    pkg = NS(raw=raw+bytes(4),bulk=end,fname=lambda p:codec if p==8 else "None")
    return pkg,NS(kind="TextureCube" if cube else "Texture2D",offset=0,size=end)


def static_lod(x):
    xyz = np.asarray([[x,0,0],[x,100,0],[x,0,100]],"<f4")
    attr = bytes((0,0,0,0,0,127,127,0))+pack("<2e",.75,.125)
    raw = pack("<HI7II",1,1,0,0,1,0,2,1,0,0)
    raw += pack("<4I",12,3,12,3)+xyz.tobytes()
    raw += pack("<H7I",1,1,12,3,0,0,12,3)+attr*3
    return raw+pack("<HII3I3H",1,0,0,0,1,6,0,1,2)


class UEPreviewTests(unittest.TestCase):
    def test_fast_directory_and_exact_nested_path(self):
        raw = build().replace(b"DataTable",b"Texture2D")
        self.assertEqual(list(_header_types(raw,len(raw))),[("Texture2D",1,"Group")])
        pkg = Package(raw)
        source = NS(rows={"A.uasset":(2,0,len(raw),b"")},_ue_selected=("A.uasset",pkg))
        self.assertEqual(reference(source,"/Game/a.A"),"A.uasset")
        name = virtual(2,1,pkg.exports[0])
        self.assertEqual(select(source,ARCHIVE,name,2)[2],1)
        for key in ("A.uasset#4","ue4/3/1/Group.png","ue4/2/1/Other.mesh","ue4/2/0/Group.png"):
            with self.assertRaises(ValueError):
                select(source,ARCHIVE,key,2)

    def test_nested_picker_preserves_both_original_and_export_offsets(self):
        raw = build()
        pkg = Package(raw)
        source = NS(rows={"A.uasset":(2,0,len(raw),b"")},_ue_selected=("A.uasset",pkg))
        out = StringIO()
        serve(source,ARCHIVE,"A.uasset#2",2,["DataTable\n","bad\n"],out)
        self.assertIn("2\tue4/2/1/Group.asset\t"+ARCHIVE+"\t",out.getvalue())
        self.assertIn("#ERROR",out.getvalue())
        self.assertEqual(out.getvalue().count("#END"),3)

    @patch("donor_ue_texture.native",return_value=({},0))
    def test_inline_and_streamed_cube_faces(self,_):
        for streamed in (False,True):
            pkg,obj = texture(True,streamed,2)
            tex = Texture(pkg,obj)
            info = {}
            self.assertEqual(tex.decode(0,5,info).getpixel((0,0)),(5,3,2,255))
            self.assertEqual((info["firstMip"],info["faces"],info["face"]),(2,6,5))
            for level,layer in ((-1,0),(1,0),(0,6),(0,-1)):
                with self.assertRaises(ValueError):
                    tex.decode(level,layer)
            pkg.raw[-13] = 8
            with self.assertRaises(ValueError):
                Texture(pkg,obj) if not streamed else Texture(NS(raw=pkg.raw,bulk=len(pkg.raw),fname=pkg.fname),obj)

    @patch("donor_ue_texture.native",return_value=({},0))
    def test_reject_inconsistent_cube_and_extent(self,_):
        pkg,obj = texture()
        obj.kind = "TextureCube"
        with self.assertRaises(ValueError):
            Texture(pkg,obj)
        obj.kind = "Texture2D"
        pack_into("<I",pkg.raw,16,obj.size+1)
        with self.assertRaises(ValueError):
            Texture(pkg,obj)

    def test_additional_lod_and_winding(self):
        pre = pack("<HIii",1,1,0,0)+bytes(16)+pack("<II",0,2)
        raw = pre+static_lod(10)+pack("<3I",0,1,0)*4+static_lod(25)
        pkg = NS(raw=raw,entry=lambda _:None)
        mesh = _static(Reader(pkg,0,len(raw)),{"Materials":["M"]},1)
        np.testing.assert_allclose(mesh.view["vertices"][0],[.25,0,0])
        np.testing.assert_allclose(mesh.view["uv"][1],[.75,.125])
        face, = mesh.view["parts"][0]
        a,b,c = mesh.view["vertices"][face]
        self.assertGreater(np.dot(np.cross(b-a,c-a),mesh.view["normals"][0]),0)
        with self.assertRaises(ValueError):
            _static(Reader(pkg,0,len(raw)-1),{"Materials":["M"]},1)
        with self.assertRaises(ValueError):
            _static(Reader(pkg,0,len(raw)),{"Materials":["M"]},2)

    def test_section_rejects_gaps_and_invalid_vertex_indices(self):
        indices = np.array([0,1,2])
        for sections in ([(0,1,1,0,2)],[(0,0,1,0,1)],[(0,0,0,0,2)]):
            with self.assertRaises(ValueError):
                _parts(sections,indices,3)

    def test_outline_and_material_links(self):
        xyz = np.eye(3,dtype="<f4")
        mesh = Mesh(_view(xyz,xyz,np.ones((3,2)),{0:np.array([[0,1,2]])}),["M"],1,1)
        mat = Surface("Outline","",({"path":"x","role":"mask"},),True,(1,0,0,1))
        source = NS()
        slots = material_slots(source,mesh,[mat])
        self.assertEqual(_role("ColorTexture","sample.uasset"),"colour")
        self.assertEqual(_role("","sample_nm.uasset"),"normal")
        result = render(source,[("node",mesh,slots,np.eye(4)[None])])
        part = result["meshes"][0]["parts"][0]
        self.assertTrue(part["outline"])
        self.assertEqual(part["sourceMaps"][0]["path"],"x")
        self.assertEqual(result["missingDiffuse"],0)

    def test_child_attachment_and_cycle(self):
        pkg = NS(exports=[1,2],path=lambda n:str(n),_component_props={
            1:({"RelativeLocation":{"Vector":(100,300,200)},"RelativeRotation":{"Rotator":(0,90,0)}},0),
            2:({"RelativeLocation":{"Vector":(100,0,0)},"AttachParent":"1"},0)})
        level = Level(None,pkg)
        np.testing.assert_allclose(level.transform(2)[:3,3],[1,2,4])
        level.transforms.clear()
        pkg._component_props[1][0]["AttachParent"] = "2"
        with self.assertRaises(ValueError):
            level.transform(1)
        with self.assertRaises(ValueError):
            matrix({"RelativeLocation":{"Vector":(0,float("inf"),0)}})

    def test_instanced_pages_preserve_locations_and_attributes(self):
        placements = np.tile(np.eye(4,dtype="<f4"),(PAGE+1,1,1))
        placements[-1,3,:3] = [100,300,200]
        records = np.column_stack((placements.reshape(-1,16),np.zeros((PAGE+1,4)))).astype("<f4")
        raw = bytes(4)+pack("<II",80,len(records))+records.tobytes()+pack("<II",40,0)
        values = _foliage(raw,PAGE+1,PAGE,2*PAGE)
        np.testing.assert_allclose(values[0,:3,3],[1,2,3])
        with self.assertRaises(ValueError):
            _foliage(raw[:-1],PAGE+1)
        obj = NS(kind="FoliageInstancedStaticMeshComponent",name="A")
        pkg = NS(exports=[obj],_component_props={1:({"StaticMesh":"/Game/A.A","NumBuiltInstances":PAGE+1},0)})
        self.assertEqual([x.start for x in choices(pkg,17).values()],[0,PAGE])

    def test_whole_map_draw_budget_keeps_every_instance(self):
        mesh = NS(view={"parts":{0:np.empty((400,3))}})
        placements = np.tile(np.eye(4),(10000,1,1))
        pages = list(_pages([("mesh",mesh,{},placements)]))
        self.assertEqual([len(g[0][3]) for g in pages],[7500,2500])

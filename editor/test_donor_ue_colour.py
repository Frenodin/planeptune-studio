"""Synthetic UE4 uniform, mask, engine default and mesh-effect tests."""
from base64 import b64decode
from io import BytesIO
from struct import pack
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from donor_ue_bake import _grid, _mask, _srgb, compatible, preview, preview_view
from donor_ue_colour import _uniforms, _vectors, complete, engine_default
from donor_ue_material import Surface, diffuse
from donor_ue_mesh import Mesh, Reader, _static, _view
from donor_ue_model import material_slots, render
from test_donor_ue_preview import static_lod


def _material(kind,note=""):
    return Surface(kind,"",(),False,recipe=kind,note=note)


def _texture(array,srgb=False):
    image = Image.fromarray(np.asarray(array,dtype="u1"))
    return NS(properties={"SRGB":srgb},fit=lambda size:0,
              decode=lambda level:image.convert("RGBA"),codec="PF_G8" if image.mode=="L" else "PF_DXT1")


def _mesh():
    xyz = np.eye(3,dtype="<f4")
    uv = np.array([[0,1],[.5,1],[1,1]],dtype="<f4")
    return Mesh(_view(xyz,xyz,uv,{0:np.array([[0,1,2]])}),["None"],1,1)


def _uniform_package():
    names = ["FMaterialUniformExpressionVectorParameter","SelectionColor",
             "FMaterialUniformExpressionComponentSwizzle","FMaterialUniformExpressionConstant",
             "FMaterialUniformExpressionFoldedMath"]
    def name(i):
        return pack("<2i",i,0)
    def const(x):
        return name(3)+pack("<4fB",x,x,x,x,15)
    selection = name(0)+name(1)+pack("<4f",0,0,0,1)
    rgb = name(2)+selection+bytes([0,1,2,255,3])
    inverse = name(4)+const(1)+rgb+b"\1"
    colour = name(4)+const(.18)+inverse+b"\2"
    state = bytes(range(16))
    raw = pack("<4I",2,1,1,0)+state+pack("<I",7)+b"Sample\0"+pack("<I",4)+selection+rgb+inverse+colour
    pkg = NS(raw=raw,fname=lambda p:names[int.from_bytes(raw[p:p+4],"little")])
    obj = NS(name="Sample",offset=0,size=len(raw))
    return pkg,obj,{"StateId":{"Guid":state.hex()}}


class UEColour(unittest.TestCase):
    def test_reused_name_does_not_authorise_a_different_material_graph(self):
        mat = Surface("M_GreyBall","",(),False)
        obj = NS(kind="Material",name=mat.label)
        pkg = NS(exports=[obj])
        props = {"StateId":{"Guid":"0"*32},
                 "BaseColor":{"ColorMaterialInput":{"expression":"MaterialExpressionConstant_0"}}}
        with patch("donor_ue_colour.read_package",return_value=pkg), \
                patch("donor_ue_colour.native",return_value=(props,0)), \
                patch("donor_ue_colour._uniforms") as vectors:
            self.assertIs(complete(NS(),"Other.uasset",mat),mat)
            vectors.assert_not_called()

    def test_uniform_table_and_bounds(self):
        pkg,obj,props = _uniform_package()
        values = _uniforms(pkg,obj,props,0)
        np.testing.assert_allclose(values[-1][1],[.18,.18,.18])
        self.assertEqual(list(_srgb(values[-1][1])),[118]*3)
        with self.assertRaises(ValueError):
            _uniforms(pkg,obj,{"StateId":{"Guid":"other"}},0)
        obj.size -= 1
        with self.assertRaises(ValueError):
            _uniforms(pkg,obj,props,0)
        recursive = NS(raw=bytes(256),fname=lambda p:"FMaterialUniformExpressionComponentSwizzle")
        with self.assertRaises(ValueError):
            _vectors(recursive,0,256,1)

    def test_default_is_taken_only_from_the_explicit_engine_section(self):
        entry = "Engine/Config/BaseEngine.ini"
        path = "Engine/Content/EngineMaterials/WorldGridMaterial.uasset"
        setting = b"DefaultMaterialName=/Engine/EngineMaterials/WorldGridMaterial.WorldGridMaterial\n"
        raw = b"[/Script/Engine.Engine]\n"+setting
        s = NS(rows={entry:(8,0,len(raw)),path:(9,0,37)},read=lambda _:raw)
        with patch("donor_ue_material.surface",return_value=_material("grid")) as read:
            mat = engine_default(s)
            read.assert_called_once_with(s,path)
            self.assertEqual((mat.note,mat.recipe),("ueDefault","grid"))
        for bad in (b"[Other]\n"+setting,raw+setting):
            wrong = NS(rows=s.rows,read=lambda _:bad)
            self.assertIsNone(engine_default(wrong))
        mesh = _mesh()
        self.assertEqual(material_slots(s,mesh)[0].note,"ueDefault")
        mesh.materials[0] = "/Game/Broken.DoesNotExist"
        self.assertFalse(material_slots(s,mesh)[0].note)

    def test_mesh_vertex_colour_survives_lod_read(self):
        pre = pack("<HIii",1,1,0,0)+bytes(16)+pack("<II",0,1)
        plain = static_lod(10)
        values = bytes((0,10,20,30, 40,50,60,70, 80,90,100,110))
        raw = pre+plain[:-28]+pack("<H4I",1,4,3,4,3)+values+plain[-18:]
        mesh = _static(Reader(NS(raw=raw,entry=lambda _:None),0,len(raw)),{"Materials":["M"]})
        self.assertEqual(mesh.colours.tobytes(),values)
        uv = mesh.view["uv"].copy()
        view = preview_view(mesh,{0:_material("vertex")})
        np.testing.assert_allclose(view["uv"],(np.array([[20,30],[60,70],[100,110]])+.5)/256)
        np.testing.assert_equal(mesh.view["uv"],uv)
        self.assertIsNone(_mesh().colours)

    def test_mask_stays_separate_from_colour_and_normal(self):
        # Green selects the second colour. Red only shades the top/bottom pass.
        tex = _texture([[[255,0,17],[255,255,190],[0,255,10],[255,128,255]]],True)
        red,blue = (1,0,0),(0,0,1)
        shelf = np.asarray(_mask(tex,red,blue,False,4))
        top = np.asarray(_mask(tex,red,blue,True,4))
        np.testing.assert_equal(shelf[0,:3],[[0,0,255],[255,0,0],[255,0,0]])
        np.testing.assert_equal(top[0,2],[0,0,0])
        self.assertEqual(shelf[0,3,0],128)

    def test_grid_reads_the_mask_and_preserves_input_uv(self):
        tex = _texture(np.full((4,4,3),[255,0,0],dtype="u1"))
        image = _grid(tex,16)
        expected = round(255*(1.055*(.5*(.295+.365*.25))**(1/2.4)-.055))
        self.assertEqual(image.getpixel((0,0)),(expected,)*3)
        tex.properties["SRGB"] = True
        with self.assertRaises(ValueError):
            _grid(tex,16)
        mesh = _mesh()
        mat = _material("grid")
        source = mesh.view["uv"].copy()
        new = preview_view(mesh,{0:mat})
        np.testing.assert_equal(mesh.view["uv"],source)
        np.testing.assert_equal(new["uv"],source*.5)

    def test_unknown_vertex_inputs_do_not_manufacture_colour(self):
        mesh = _mesh()
        for kind in ("circle","vertex"):
            mat = compatible(mesh,{0:_material(kind)})[0]
            self.assertFalse(mat.recipe)
            self.assertIsNone(diffuse(NS(),mat))
        mesh.view["parts"][1] = mesh.view["parts"][0].copy()
        mats = compatible(mesh,{0:_material("grid"),1:_material("constant")})
        self.assertFalse(mats[0].recipe)

    def test_static_particle_seam_and_authored_alpha(self):
        mesh = _mesh()
        mesh.colours = np.array([[0,0,0,a] for a in (0,128,255)],dtype="u1")
        mat = Surface("Ring","",(),False,recipe="circle",params=("source",),note="ueParticle")
        tex = _texture([[0,80],[40,200]])
        with patch("donor_ue_bake._texture",return_value=tex):
            image = preview(NS(),mat,256)
        self.assertEqual(image.getpixel((1,255)),(255,255,255,140))
        self.assertEqual(image.getpixel((0,0))[3],0)
        view = preview_view(mesh,{0:mat})
        np.testing.assert_allclose(view["uv"][:,1],(np.array([0,128,255])+.5)/256)
        mesh.view["uv"][1,1] = 0
        self.assertFalse(compatible(mesh,{0:mat})[0].recipe)

    def test_gradient_and_angle_are_distinct(self):
        stripe = preview(None,_material("gradient"),512)
        self.assertEqual(stripe.getpixel((0,0)),(137,137,137))
        self.assertGreater(stripe.getpixel((1,511))[0],190)
        guard = preview(None,_material("guard"),256)
        weapon = preview(None,_material("weapon"),256)
        self.assertEqual(guard.getpixel((0,0))[3],255)
        self.assertEqual(guard.getpixel((0,255))[3],8)
        self.assertEqual(weapon.getpixel((0,0))[3],0)
        self.assertEqual(weapon.getpixel((0,255))[3],255)

    def test_intentional_invisibility_and_one_note_per_scene(self):
        mesh = _mesh()
        material = _material("hidden","ueHidden")
        result = render(NS(),[("a",mesh,{0:material},None),("b",mesh,{0:material},None)])
        self.assertEqual(result["missingDiffuse"],0)
        self.assertEqual(result["materialNotes"],["ueHidden"])
        self.assertEqual(result["meshes"][0]["parts"][0]["materialNote"],"ueHidden")
        raw, = result["textures"].values()
        with Image.open(BytesIO(b64decode(raw))) as image:
            self.assertEqual(image.getchannel("A").getextrema(),(0,0))


if __name__=="__main__":
    unittest.main()

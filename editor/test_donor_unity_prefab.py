"""Synthetic tests for direct Unity prefabs, external materials and the object browser."""
from io import BytesIO, StringIO
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import donor_unity_prefab_catalog as directory
import donor_unity_preview as preview
from donor_unity_prefab_geometry import _original_slot, _skin, _transform, scene
from donor_unity_prefab_material import Surface, split_uv


def bundle(cab,compressed,at_end):
    import lz4.block
    directory_data = (bytes(16)+pack(">IIIHI",1,16,16,0,1)+pack(">QQI",0,16,4)
                      +cab.encode("ascii")+b"\0")
    data = lz4.block.compress(directory_data,store_size=False) if compressed else directory_data
    flags = 64+(128 if at_end else 0)+(3 if compressed else 0)
    head = (b"UnityFS\0"+pack(">I",8)+b"5.x.x\0engine-version\0"+
            pack(">QIII",64+16+len(data),len(data),len(directory_data),flags))
    return head.ljust(64,b"\0")+(bytes(16)+data if at_end else data+bytes(16))


def obj(asset,index,kind,item,name=""):
    result = NS(type=NS(name=kind),path_id=index,file_id=0,assets_file=asset,read=lambda:item,
                peek_name=lambda:name,byte_size=32,byte_start=16)
    asset.objects[index] = result
    return result


def demo():
    asset = NS(name="test",objects={})
    mesh = obj(asset,1,"Mesh",None,"mesh")
    roots = []
    renderers = []
    for i in range(3):
        data = NS(m_Name=f"item{i}",m_Component=[],m_IsActive=True)
        go = obj(asset,10+i,"GameObject",data,data.m_Name)
        local = NS(m_GameObject=go,m_LocalPosition=NS(x=i,y=i,z=0),m_LocalScale=NS(x=1,y=1,z=1),
                   m_LocalRotation=NS(x=0,y=0,z=0,w=1),m_Children=[])
        transform = obj(asset,20+i,"Transform",local)
        data.m_Component.append(NS(component=transform))
        if i:
            renderer = obj(asset,30+i,"MeshRenderer",NS(m_Enabled=True,m_Materials=[]))
            filt = obj(asset,40+i,"MeshFilter",NS(m_Mesh=mesh))
            data.m_Component.extend([NS(component=filt),NS(component=renderer)])
            renderers.append(renderer)
            roots[0].read().m_Children.append(transform)
        roots.append(transform)
    levels = [NS(renderers=[NS(renderer=value)]) for value in renderers]
    lod = obj(asset,50,"LODGroup",NS(m_Enabled=True,m_LODs=levels))
    root = roots[0].read().m_GameObject
    root.read().m_Component.append(NS(component=lod))
    return asset,root,roots


class UnityPrefabCatalogTests(unittest.TestCase):
    def test_unassigned_slot_reports_its_source_state(self):
        import donor_unity_prefab as prefab
        draw = NS(node=NS(path="a/b", active=False), renderer=NS(m_Enabled=True), obj=NS(type=NS(name="MeshRenderer")))
        parts = {0:np.array([[0,1,2]])}
        view = dict(vertices=np.eye(3), uv=np.zeros((3,2)), parts=parts)
        slots = {0:Surface("frame [0]",None,{},"",None,None,"")}
        root = NS(peek_name=lambda:"item")
        with patch.object(prefab,"_scene",return_value=(NS(),root,[],[draw])), \
             patch.object(prefab,"geometry",return_value=(view,slots,None)):
            for active,expected in [(False,"unityInactiveSlot"),(True,"unityEmpty")]:
                draw.node.active = active
                result = prefab.model(None,None,None,None)
                self.assertEqual(result["textureIssues"][0]["reason"],"unassigned")
                self.assertEqual(result["materialNotes"],[expected])
                self.assertEqual(result["meshes"][0]["parts"][0]["materialNote"],expected)
                self.assertEqual(result["missingDiffuse"],1)

    def test_directory_uses_only_valid_ranges(self):
        cab = "CAB-"+"a"*32
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"demo.bundle"
            for compressed in (True,False):
                for at_end in (True,False):
                    path.write_bytes(bundle(cab,compressed,at_end))
                    self.assertEqual(list(directory._cab_names(path)),[cab])
            path.write_bytes(path.read_bytes()[:-2])
            with self.assertRaises(ValueError):
                list(directory._cab_names(path))

    def test_variant_label_and_ordinal_are_bound_to_root(self):
        asset,root,_ = demo()
        src = NS(game=18,files={"attach_a0010_assets_all.bundle":None},loose=False)
        cat = NS(source=src,pack=next(iter(src.files)),files=[asset],ids={"test":0},
                 env=None,textures={},_prefab_roots=[("item",root)])
        src._unity_catalog = cat
        index,path,archive,*_ = next(directory.choices(cat,0,"RomFS"))
        self.assertEqual(path,"unity/0/prefab/0/PrefabVariant/item0.mesh")
        catalog,value = directory.select(src,archive,path,index)
        self.assertIs(value,root)
        self.assertEqual(catalog.link(asset.objects[1])["path"],"unity/0/0/1/Mesh/mesh.mesh")
        for bad in (path.replace("item0","other"),path.replace("prefab/0","prefab/-1")):
            with self.assertRaises(ValueError):
                directory.select(src,archive,bad,index)

    def test_variant_protocol_dispatch(self):
        asset,root,_ = demo()
        name = "attach_a0010_assets_all.bundle"
        cat = NS(pack=name,files=[asset],_prefab_roots=[("item",root)])
        src = NS(game=18,files={name:None},loose=False,_unity_catalog=cat)
        path = directory.variant_path(0,0,root)
        commands = ["PrefabVariant","#MODEL\t"+path,"#DATA\t"+path,"#SLOTS\t"+path]
        output = StringIO()
        with patch("donor_unity_prefab.model",return_value={"meshes":[]}), \
             patch("donor_unity_prefab.data_rows",return_value=[{"text":"node"}]), \
             patch("donor_unity_prefab.slots",return_value=[{"name":"slot"}]):
            preview.serve(src,"RomFS",name+"#0",0,commands,output)
        data = output.getvalue()
        self.assertIn("#TYPE\tPrefabVariant\t1",data)
        self.assertIn("0\t"+path+"\tRomFS\t32\t0\t0",data)
        self.assertNotIn("#ERROR",data)
        self.assertIn('{"meshes":[]}',data)
        self.assertIn('[{"text":"node"}]',data)
        self.assertIn('[{"name":"slot"}]',data)

    def test_lod_filter_and_cycle(self):
        asset,root,transforms = demo()
        catalog = NS(resolve=lambda obj,ptr:ptr)
        nodes,draws = scene(catalog,root)
        self.assertEqual(len(nodes),3)
        self.assertEqual([draw.node.path for draw in draws],["item0/item1"])
        np.testing.assert_array_equal(draws[0].node.world[:3,3],[1,1,0])
        transforms[-1].read().m_Children.append(transforms[0])
        with self.assertRaises(ValueError):
            scene(catalog,root)

    def test_inactive_vehicle_is_visible_only_without_active_mesh(self):
        asset,root,transforms = demo()
        catalog = NS(resolve=lambda obj,ptr:ptr)
        transforms[1].read().m_GameObject.read().m_IsActive = False
        _,draws = scene(catalog,root)
        self.assertEqual(len(draws),1)
        self.assertFalse(draws[0].node.active)
        asset.objects[50].read().m_Enabled = False
        _,draws = scene(catalog,root)
        self.assertEqual(len(draws),1)
        self.assertEqual(draws[0].node.path,"item0/item2")

    def test_patch_material_must_point_into_the_same_cab(self):
        asset,_,_ = demo()
        material = obj(asset,87,"Material",None,"Surface")
        tex = obj(asset,86,"Texture2D",None,"Colour")
        tex.file_id = 1
        patched = NS(name="patch",objects={},externals=[NS(name=asset.name)])
        props = NS(m_TexEnvs=[("BaseMap",NS(m_Texture=tex))])
        new = obj(patched,91,"Material",NS(m_SavedProperties=props),"Surface")
        source = NS(game=6,packs={2:Path("test__patch_101_assets_all.bundle")})
        catalog = NS(source=source,assets={"patch":patched},locations={"test":(1,"test_assets_all.bundle",0)})
        with patch.object(directory,"_contents",return_value=["patch"]):
            self.assertIs(directory.Prefab.patched_material(catalog,material),new)
            patched.externals[0].name = "other"
            self.assertIsNone(directory.Prefab.patched_material(catalog,material))

    def test_original_material_requires_unique_reference(self):
        asset,_,_ = demo()
        catalog = NS(resolve=lambda obj,ptr:ptr)
        mat = obj(asset,70,"Material",None,"base")
        for i in (1,2):
            asset.objects[30+i].read().m_GameObject = asset.objects[10+i]
            asset.objects[40+i].read().m_GameObject = asset.objects[10+i]
            asset.objects[30+i].read().m_Materials = [mat]
        self.assertIs(_original_slot(catalog,asset.objects[1],0),mat)
        asset.objects[32].read().m_Materials = [obj(asset,71,"Material",None,"variant")]
        self.assertIsNone(_original_slot(catalog,asset.objects[1],0))


class UnityPrefabMaterialTests(unittest.TestCase):
    def test_shared_vertices_are_split_without_altering_other_uvs(self):
        uv = np.array([[0,0],[1,0],[0,1],[1,1]],float)
        parts = {1:np.array([[0,1,2]]),0:np.array([[2,1,3]])}
        maps = {0:NS(uv=lambda:(1.,1.,.5,0.)),1:NS(uv=lambda:(1.,1.,0.,0.))}
        result,faces,ids = split_uv(uv,parts,maps)
        np.testing.assert_array_equal(ids,[0,1,2,3,1,2])
        np.testing.assert_array_equal(faces[1],parts[1])
        np.testing.assert_array_equal(faces[0],[[5,4,3]])
        np.testing.assert_allclose(result[faces[0]],uv[parts[0]]+[.5,0.])
        np.testing.assert_allclose(result[faces[1]],uv[parts[1]])

    def test_palette_and_clip_apply_to_independent_channels(self):
        pixels = {"base":Image.new("RGBA",(1,1),(255,255,255,0)),
                  "mask":Image.new("RGBA",(1,1),(255,0,0,0)),
                  "clip":Image.new("RGBA",(1,1),(127,0,0,255))}
        colours = {"_PartsColor"+str(i):NS(r=1.,g=0.,b=0.) for i in range(4)}
        maps = {k:(NS(label=v,read=lambda:NS(m_Width=1,m_Height=1,m_MipCount=1)),None)
                for k,v in (("_BaseMap","base"),("_ColoringMask","mask"),("_TransparencyMask","clip"))}
        catalog = NS(source=NS(game=19),texture=lambda tex,level:pixels[tex.label])
        mat = Surface("test",True,maps,"_BaseMap",None,colours,"_TransparencyMask")
        image = Image.open(BytesIO(mat.image(catalog,128)))
        self.assertEqual(image.getpixel((0,0)),(255,0,0,127))
        self.assertEqual(pixels["base"].getpixel((0,0)),(255,255,255,0))

    def test_per_renderer_skin_matrix_and_world_placement(self):
        world = np.eye(4)[None]
        world[0,0,3] = 5.
        inverse = np.eye(4)[None]
        inverse[0,0,3] = -3.
        placement = np.eye(4)
        placement[2,3] = 2.
        arm = NS(mapping=[0],matrices=lambda:world,bind=lambda mesh:inverse)
        reader = NS(m_BoneIndices=[[0]],m_BoneWeights=None)
        view = dict(vertices=np.array([[1.,0.,1.]]),normals=np.array([[0.,1.,0.]]))
        _skin(view,arm,None,reader,placement)
        np.testing.assert_allclose(view["vertices"],[[3.,0.,3.]])

    def test_reflected_placement_reverses_triangles(self):
        view = dict(vertices=np.eye(3),normals=np.eye(3),parts={0:np.array([[0,1,2]])})
        _transform(view,np.diag([-2.,1.,1.,1.]))
        np.testing.assert_array_equal(view["parts"][0],[[2,1,0]])
        np.testing.assert_allclose(view["normals"][0],[-.5,0.,0.])

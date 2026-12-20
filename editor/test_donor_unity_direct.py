"""Validate PC addresses and secondary Unity models in the original bundle context."""
from collections import OrderedDict
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np

from donor_unity_prefab_catalog import select,variant_link,variant_rows
from donor_unity_prefab_geometry import _skeleton_parent,scene
from donor_unity_variant_sources import _scan
from test_donor_unity_prefab import bundle,demo


def source(game,suffix):
    path = "Assets/Model/Test"+suffix
    src = NS(game=game,names=["test.bundle",path],extra=[],packs={0:NS(name="test.bundle")},
             links={1:[0]},ids={path:1},container_key=str.lower)
    root = NS(path_id=42,type=NS(name="GameObject"))
    ptr = NS(file_id=0,path_id=root.path_id,type=root.type,deref=lambda:root)
    cab = NS(name="cab",is_dependency=False,container={path.lower():ptr})
    src._unity_catalog = NS(source=src,pack=0,env=None,files=[cab],ids={"cab":0},textures={})
    return src,path,root


class DirectAssetTests(unittest.TestCase):
    def test_address_keeps_path_ids_local_to_the_bundle(self):
        from donor_unity_data import _address
        class Local(dict):
            path_dict={42:"this", 43:"external"}
        file=NS(container=Local(this=NS(file_id=0),external=NS(file_id=2)))
        self.assertEqual(_address(NS(assets_file=file,path_id=42)),"this")
        self.assertEqual(_address(NS(assets_file=file,path_id=43)),"")
        self.assertEqual(_address(NS(assets_file=file,path_id=99)),"")

    def test_selects_imported_fbx_and_native_prefabs(self):
        for game in (6,7):
            for suffix in (".fbx",".FBX",".prefab"):
                with self.subTest(game=game,suffix=suffix):
                    src,path,root = source(game,suffix)
                    _,selected = select(src,"test.bundle",path,1)
                    self.assertIs(selected,root)

    def test_rejects_mismatched_address_or_dependency(self):
        src,path,root = source(6,".fbx")
        for archive,name,index in (("other.bundle",path,1),("test.bundle",path,0),
                                   ("test.bundle",path+"x",1)):
            with self.assertRaises(ValueError):
                select(src,archive,name,index)
        asset = src._unity_catalog.files[0]
        asset.container[path.lower()].file_id = 1
        with self.assertRaises(ValueError):
            select(src,"test.bundle",path,1)

    def test_package_extension_does_not_imply_a_prefab(self):
        src,path,_ = source(7,".mat")
        with self.assertRaises(ValueError):
            select(src,"test.bundle",path,1)

    def test_external_mesh_can_use_a_sibling_bundle(self):
        src,path,root = source(6,".prefab")
        src.packs[3] = NS(name="primary.bundle")
        src.packs[4] = NS(name="materials.bundle")
        src.links[5] = [3,0,4]
        catalog,_ = select(src,"test.bundle",path,1)
        catalog.nested = True
        self.assertIn(4,list(catalog.dependencies()))

    def test_secondary_model_link_uses_original_root(self):
        asset,_,nodes = demo()
        root = nodes[1].read().m_GameObject
        ptr = NS(file_id=0,path_id=root.path_id,deref=lambda:root,type=root.type)
        asset.is_dependency = False
        asset.container = {"Sample":ptr}
        src = NS(game=18,files={"Data/share_map_example.bundle":None},loose=False)
        catalog = NS(source=src,pack=next(iter(src.files)),files=[asset],ids={"test":0},
                     env=None,textures={})
        src._unity_catalog = catalog
        line, = variant_rows(src,NS(assets=[asset]),catalog.pack,0)
        self.assertEqual(line["kind"],"PrefabVariant")
        self.assertEqual(line["link"],variant_link(catalog,0,root))
        _,selected = select(src,"RomFS",line["link"],0)
        self.assertIs(selected,root)
        collision = NS(path_id=root.path_id,assets_file=NS(name="different"))
        self.assertIsNone(variant_link(catalog,0,collision))

    def test_hidden_attachment_isolated_from_whole_character(self):
        asset,root,transforms = demo()
        asset.objects[31].read().m_Enabled = False
        root.read().m_Component.pop()  # Compare peers, not alternate LODs.
        catalog = NS(resolve=lambda obj,ptr:ptr,nested=True)
        sibling, = scene(catalog,root)[1]
        self.assertEqual(sibling.obj.path_id,32)
        child = transforms[1].read().m_GameObject
        draw, = scene(catalog,child)[1]
        self.assertFalse(draw.renderer.m_Enabled)
        asset.objects[32].read().m_Enabled = False
        self.assertEqual(len(scene(catalog,root)[1]),2)
        catalog.nested = False
        self.assertEqual(scene(catalog,root)[1],[])

    def test_parent_frame_for_subobject_with_external_skeleton(self):
        _,_,transforms = demo()
        transforms[0].read().m_Father = NS(path_id=0)
        transforms[1].read().m_Father = transforms[0]
        transforms[2].read().m_Father = transforms[1]
        catalog = NS(resolve=lambda obj,ptr:ptr,selection_root=transforms[2])
        matrix = _skeleton_parent(catalog,transforms[0])
        np.testing.assert_allclose(matrix[:3,3],[-1,-1,0])
        transforms[0].read().m_Father = transforms[1]
        with self.assertRaises(ValueError):
            _skeleton_parent(catalog,transforms[0])

    def test_compressed_switch_cache_uses_the_cab_identity(self):
        files = {"first":bundle("CAB-"+"a"*32,False,False),
                 "second":bundle("CAB-"+"b"*32,True,True)}
        src = NS(_variant_cabs={},_variant_payloads=OrderedDict(),
                 files={k:(0,len(v)) for k,v in files.items()})
        wanted = {"CAB-"+"b"*32}
        with patch("unity_world_sources.read_files",return_value=iter(files.items())):
            _scan(src,files,wanted)
        self.assertFalse(wanted)
        self.assertEqual(src._variant_cabs["CAB-"+"a"*32],"first")
        self.assertEqual(list(src._variant_payloads),["second"])


if __name__=="__main__":
    unittest.main()

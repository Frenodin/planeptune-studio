"""Synthetic scene lookup, locator and skinned geometry tests. No game files needed."""
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

import numpy as np

from unity_world_geometry import recover_slots, skin_world
from unity_world_layers import _guid
from unity_world_locator import select, _targets
from unity_world_sources import address, maps, read_files
from world_logic import convert, mechanism_index, locator_tag


def pointer(key,name):
    return NS(file_id=0,path_id=key,deref=lambda:NS(peek_name=lambda:name))


class SceneLookupTests(unittest.TestCase):
    def test_exact_address_then_quality_then_fallback(self):
        scene = "Level/HIGH/Model/Map/1000/020/Division/FinalizeScene.unity"
        low = scene.replace("HIGH","LOW")
        middle = scene.replace("HIGH","MIDDLE").replace("/020/","/010/")
        pack = "map_1000_020__qual_low_scenes_all.bundle"
        source = NS(game=6,ids={scene:1,low:2,middle:3},links={1:[4],2:[5],3:[6]},
                    packs={4:Path(pack.replace("low","high")),5:Path(pack),6:Path("middle")})
        self.assertEqual(address(source,pack),low)
        self.assertEqual(maps(source,low)["1000"],{"010":middle,"020":low})
        self.assertEqual(maps(source)["1000"]["020"],scene)
        with self.assertRaises(ValueError):
            address(source,pack.replace("020","021"))
        source.links[1] = [5]
        with self.assertRaises(ValueError):
            address(source,pack)

    def test_pc_locator_bundle(self):
        scene = "Level/HIGH/Model/MapLocator/12345678/Locator/FinalizeScene.unity"
        pack = "map_locator_12345678__qual_high__patch_01_scenes_all.bundle"
        source = NS(game=7,ids={scene:3},links={3:[8]},packs={8:Path(pack)})
        self.assertEqual(select(source,pack),(scene,12345678))
        with self.assertRaises(ValueError):
            select(source,pack.replace("01","03"))
        rows = [dict(map_category_num_=1000,map_model_num_=n) for n in (10,10,20,30)]
        self.assertEqual(_targets(rows,{"1000":{"010":scene}}),{("1000","010")})

    def test_switch_suffix_and_guid(self):
        key = "Switch/map_1100_090__qual_high_scenes_all.bundle"
        source = NS(game=19,files={key:None},ids={key:6})
        self.assertEqual(address(source,key+"#6"),key)
        with self.assertRaises(ValueError):
            address(source,key+"#5")
        source.game = 18
        key = "Switch/high_map_1100_090_finalizescene_scenes_all.bundle"
        source.files = {"other":None,key:None}
        self.assertEqual(address(source,key+"#1"),key)
        with self.assertRaises(ValueError):
            address(source,key+"#0")
        self.assertEqual(_guid(dict(x=0x1234,y=1,z=0,w=0xab)),"432100001000000000000000ba000000")
        with self.assertRaises(ValueError):
            _guid(dict(x=0,y=0,z=-1,w=0))

    def test_read_compressed_tail_once(self):
        raw = bytes(range(20))
        spans = []
        def read(stream,at,n):
            spans.append((at,n))
            return raw[at:at+n]
        source = NS(stream=nullcontext,read=read,keys=[0,10,20],
                    blocks=[(0,0,1,10),(10,1,1,10)],files={"a":(1,2),"b":(4,4),"c":(9,8)})
        self.assertEqual(list(read_files(source,["c","a","b"])),
                         [("a",raw[1:3]),("b",raw[4:8]),("c",raw[9:17])])
        self.assertEqual(spans,[(1,9),(10,10)])


class SceneGeometryTests(unittest.TestCase):
    def test_renderer_bind_poses_apply_before_world_matrix(self):
        def bind(x):
            matrix = np.eye(4)
            matrix[0,3] = x
            return NS(**{f"e{i}{j}":matrix[i,j] for i in range(4) for j in range(4)})
        def resolve(bone):
            matrix = np.eye(4)
            matrix[:2,:2] = [[0,-1],[1,0]]
            matrix[0,3] = bone
            return matrix,True
        renderer = NS(m_Bones=[pointer(2,"A"),pointer(6,"B")])
        mesh = NS(m_BindPose=[bind(3),bind(7)])
        reader = NS(m_BoneIndices=[[0,1]],m_BoneWeights=[[.25,.75]])
        xyz,n = skin_world(np.array([[2.,0,0]]),np.array([[1.,0,0]]),reader,renderer,mesh,resolve)
        np.testing.assert_allclose(xyz,[[5.,8.,0.]])
        np.testing.assert_allclose(n,[[0.,1.,0.]])
        reader.m_BoneIndices = [[0,2]]
        with self.assertRaises(ValueError):
            skin_world(xyz,n,reader,renderer,mesh,resolve)

    def test_sibling_requires_matching_evidence(self):
        def item(number,material):
            obj = pointer(number,f"stone_set{number:03}")
            return NS(m_GameObject=obj,m_Materials=[material])
        mesh = {i:pointer(100+i,f"stone_set{i:03}") for i in range(1,5)}
        material = pointer(9,"wall_stone")
        records = [NS(read=lambda i=i:item(i,material)) for i in range(1,3)]
        target = item(4,pointer(0,""))
        stats = {}
        self.assertIsNone(recover_slots(records[:1],mesh,stats)(mesh[4],target,0))
        self.assertIs(recover_slots(records,mesh,stats)(mesh[4],target,0),material)
        self.assertEqual(stats["siblingMaterials"][0]["examples"],2)
        records.append(NS(read=lambda:item(3,pointer(10,"other_stone"))))
        self.assertIsNone(recover_slots(records,mesh,stats)(mesh[4],target,0))

    def test_foreign_locator_ids_are_only_metadata(self):
        row = dict(number_=1,name_="Bike",quaternion_=dict(x=0,y=0,z=0,w=1),
                   position_=dict(x=2,y=3,z=4),type_bike_battle_enemy_=[dict(enemy_id_=123)])
        layout = convert(7,{},{"id_":5},"scene",[dict(locator_type_=[row])])
        entry, = layout["entries"]
        self.assertEqual((entry["kind"],entry["record"],entry["x"]),("enemy",0,2))
        self.assertIn("#123",entry["origin"])
        self.assertEqual(mechanism_index(7,layout)[0]["keys"],[entry["id"]])
        self.assertEqual(locator_tag({"name_":"MapLocator_BATTLE_PIN_04"}),"battle_pin")
        self.assertEqual(locator_tag({"name_":"MapLocator_BATTLE_PIN_04_extra"}),"unknown")


if __name__=="__main__":
    unittest.main()

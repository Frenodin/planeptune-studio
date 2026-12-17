import base64
import struct
import unittest

from game_maker import dependencies
from riders import normal


def catalog(address, offset=4):
    raw = address.encode("utf-16-le")
    keys = struct.pack("<iBi",1,1,len(raw))+raw
    entries = struct.pack("<15i",2, 0,0,-1,0,0,0,0, 1,1,0,0,0,0,0)
    buckets = struct.pack("<4i",1,offset,1,0)
    return dict(m_InternalIds=["body.bundle","ca8102c1a306aef4e8a48b584695db09"],
                m_KeyDataString=base64.b64encode(keys),
                m_EntryDataString=base64.b64encode(entries),
                m_BucketDataString=base64.b64encode(buckets))


class RidersTests(unittest.TestCase):
    def setUp(self):
        self.player = dict(id_=1,base_model_num_=101,base_color_num_=1,base_icon_key_name_="C0101_001",
                           equip_costume_=300101,map_icon_key_name_="icon_map_Neptune",trans_model_num_=1510)

    def test_address_by_primary_key(self):
        found = {}
        graph,n = dependencies(catalog("Assets/Нептун.prefab"),found)
        self.assertEqual(found,{1:"Assets/Нептун.prefab"})
        self.assertEqual((graph[1],n),((0,),2))

    def test_key_bounds(self):
        for off in (0,10,500):
            with self.assertRaises(ValueError):
                dependencies(catalog("Assets/Test.asset",off),{})

    def test_only_standard_outfit(self):
        adult = dict(id_=6,base_model_num_=1500,trans_model_num_=1510)
        row,form = normal([adult,self.player],[])
        self.assertIs(row,self.player)
        self.assertTrue(form["mesh"].endswith("/C0101_001.prefab"))
        for bad in (adult,dict(self.player,equip_costume_=300102),dict(self.player,base_model_num_=1500)):
            with self.assertRaises(ValueError):
                normal([bad],[])

    def test_changed_edition(self):
        with self.assertRaises(ValueError):
            normal([self.player],["Assets/Model/Chara/C1510/Prefab/C1510_001.prefab"])
        with self.assertRaises(ValueError):
            normal([dict(self.player,trans_model_num_=110)],[])


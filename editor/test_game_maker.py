import base64
import struct
import unittest
from game_maker import dependencies, forms
from game_maker_mesh import weights


def catalog(link=0,dep=0):
    entries = struct.pack("<i14i",2, 0,0,-1,0,0,0,0, 1,1,dep,0,0,0,0)
    buckets = struct.pack("<4i",1,0,1,link)
    return dict(m_InternalIds=["body.bundle","skin.prefab"],
                m_EntryDataString=base64.b64encode(entries),
                m_BucketDataString=base64.b64encode(buckets))


class GameMakerTests(unittest.TestCase):
    def test_graph(self):
        graph,n = dependencies(catalog())
        self.assertEqual((graph[1],n),((0,),2))

    def test_broken_graph(self):
        for doc in (catalog(-1),catalog(2),catalog(1),catalog(dep=1),catalog(dep=-1)):
            with self.assertRaises(ValueError):
                dependencies(doc)

    def test_neptune_not_adult(self):
        adult = dict(id_=50,base_icon_key_name_="NeptuneA",base_model_num_=1500)
        hero = dict(id_=1,base_icon_key_name_="Nepu",trans_icon_key_name_="PurpleHeart",
                    base_model_num_=100,trans_model_num_=110,base_color_num_=1,trans_color_num_=1,
                    equip_costume_=300101,trans_parts_attach_=250101)
        row,parts = forms([adult,hero])
        self.assertIs(row,hero)
        self.assertTrue(parts["hdd"]["mesh"].endswith("/C0110_001.prefab"))
        with self.assertRaises(ValueError):forms([adult])
        with self.assertRaises(ValueError):forms([dict(hero,base_model_num_=1500)])

    def test_rigid_face(self):
        j,w = weights([[1]],None,[35,29],1)
        self.assertEqual(j.tolist(),[[29,0,0,0]])
        self.assertEqual(w.tolist(),[[1,0,0,0]])

    def test_weight_bounds(self):
        j,w = weights([[1,0]],[[.25,.75]],[6,9],1)
        self.assertEqual(j.tolist(),[[9,6,0,0]])
        for ids,values in (([[2]],None),([[0,1]],None),([[0]],[[0]]),([[0]],[[float("nan")]])):
            with self.assertRaises(ValueError):
                weights(ids,values,[0,1],1)


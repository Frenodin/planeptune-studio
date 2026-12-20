"""Synthetic UE level, terrain and physical shape checks."""
from struct import pack,pack_into
from types import SimpleNamespace as NS
import unittest

import numpy as np

from donor_ue_collision import _convex,_cooked,_triangles,_primitive,layers
from donor_ue_locations import _type,owner
from donor_ue_terrain import Tile,geometry,heightfield,heightmap
from donor_ue_terrain_paint import Paint
from donor_ue_world import _pages,_terrain_solid,cells


class LocationTests(unittest.TestCase):
    def test_owner_requires_explicit_parent(self):
        src = NS(_ue_world_graph={})
        key = "bg/Maps/map11_04.umap"
        self.assertIsNone(owner(src,key))
        src._ue_world_graph[key] = ["A","B"]
        self.assertIsNone(owner(src,key))
        src._ue_world_graph[key].append("level/bg11_04_Lv.umap")
        self.assertEqual(owner(src,key),"level/bg11_04_Lv.umap")
        src._ue_world_graph["Placement/A.umap"] = ["A","B"]
        self.assertIsNone(owner(src,"Placement/A.umap"))

    def test_area_selection_by_exact_index(self):
        key = "bg/Maps/map11_04.umap"
        src = NS(rows={key:(8,), "bg/Maps/map11_02.umap":(5,)},_ue_world_graph={})
        code,area,_ = cells(src,key+"#8")
        self.assertEqual((code,area),("11","04"))
        with self.assertRaises(ValueError):
            cells(src,key+"#5")
        self.assertEqual(_type("SpawnSearchingPoint_C"),"treasure")
        self.assertEqual(_type("SpawnMonster_C"),"enemy")
        self.assertIsNone(_type("DirectionalLight"))

    def test_grid_decoding_preserves_axes_and_endpoints(self):
        raw = bytearray(110+4*9)
        pack_into("<II8s3I",raw,0,1,len(raw)-8,b"NXS\1HFHF",0,3,3)
        pack_into("<2I",raw,78,3,3)
        pack_into("<2I",raw,94,4,9)
        expected = np.arange(-4,5,dtype=np.int16).reshape(3,3)
        cells = np.frombuffer(raw,"<i2",18,110).reshape(3,3,2)
        cells[:,:,0] = expected[:,::-1].T
        cells[0,0,1] = -32768
        heights = heightfield(raw,3)
        np.testing.assert_array_equal(heights,expected)
        rgba = np.zeros((3,4,4),np.uint8)
        encoded = expected.astype(int)+32768
        rgba[:,1:,0] = encoded//256
        rgba[:,1:,1] = encoded%256
        np.testing.assert_array_equal(heightmap(rgba,(.25,1/3,.25,0),3),expected)
        with self.assertRaises(ValueError):
            heightmap(rgba,(.25,1/3,.5,0),3)
        cells[0,1,1] = 4
        with self.assertRaises(ValueError):
            heightfield(raw,3)

    def test_terrain_geometry_and_solid(self):
        matrix = np.diag([100.,200.,300.,1.])
        tile = Tile("A",0,0,matrix,np.full((3,3),128,np.int16),{},[])
        p,n,uv,f = geometry(tile,2)
        np.testing.assert_allclose(p[-1],[2,2,6])
        np.testing.assert_allclose(uv[-1],[1,1])
        np.testing.assert_allclose(n,[[0,1,0]]*9)
        a,b,c = p[f].transpose(1,0,2)
        self.assertTrue((np.cross(b-a,c-a)[:,1]>0).all())
        small,_,_,_ = geometry(tile,1)
        np.testing.assert_array_equal(small,p[[0,2,6,8]])
        view = dict(vertices=p,parts={0:f})
        v,faces,pose = _terrain_solid(("A",NS(view=view),{},None))
        self.assertIs(v,p)
        self.assertIs(faces,f)
        np.testing.assert_array_equal(pose,[np.eye(4)])

    def test_weight_masks_are_normalized(self):
        paint = Paint.__new__(Paint)
        paint.layers = {"Red":(np.array([[[255,0,0]]],np.uint8),1),
                        "Blue":(np.array([[[0,0,255]]],np.uint8),1)}
        masks = {"Red":np.array([[3,0],[1,0]],np.uint8),"Blue":np.array([[1,1],[0,0]],np.uint8)}
        tile = Tile("A",0,0,np.eye(4),np.zeros((2,2)),masks,[])
        np.testing.assert_array_equal(paint.pixels(tile,2),
                                      [[[191,0,64],[0,0,255]],[[255,0,0],[0,0,0]]])

    def test_foliage_keeps_all_instances(self):
        mesh = NS(view={"parts":{0:np.empty((1,3))}})
        poses = np.tile(np.eye(4),(8200,1,1))
        poses[:,0,3] = np.arange(8200)
        pages = list(_pages([("tree",mesh,{},poses)]))
        self.assertEqual([len(page[0][3]) for page in pages],[8192,8])
        np.testing.assert_array_equal(np.concatenate([page[0][3] for page in pages]),poses)


class CollisionTests(unittest.TestCase):
    def test_triangle_indices_and_count(self):
        for fmt,flags in (("B",7),("H",11)):
            raw = pack("<8sIIfII9f3"+fmt,b"NXS\1MESH",12,flags,.01,3,1,
                       0,0,0, 1,0,0, 0,1,0, 0,1,2)
            v,f = _triangles(raw)
            self.assertEqual(v.shape,(3,3))
            self.assertEqual(f.tolist(),[[0,1,2]])
            with self.assertRaises(ValueError):
                _triangles(raw[:-1])
            with self.assertRaises(ValueError):
                _triangles(raw[:-1]+b"\7")

    def test_convex_hull_and_presence(self):
        header = b"NXS\1CVXM"+pack("<II",13,0)+b"ICE\1CLHL\7\0\0\0ICE\1CVHL\7\0\0\0"
        points = pack("<4I12f",4,6,4,12,0,0,0,1,0,0,0,1,0,0,0,1)
        polys = b"".join(pack("<4fHBB",0,1,0,0,3*i,3,0) for i in range(4))
        raw = header+points+polys+bytes([0,2,1,0,1,3,0,3,2,1,2,3])+bytes(124)
        v,f = _convex(raw)
        self.assertEqual((v.shape,f.shape),((4,3),(4,3)))
        with self.assertRaises(ValueError):
            _convex(raw[:-1])
        stream = bytearray(56)+pack("<BIII",1,2,2,0)+b"\0\1"+raw+b"\0\1"+raw+bytes(12)
        pack_into("<3I",stream,16,1,1,1)
        pack_into("<3I",stream,36,72,len(stream)-56,len(stream)-56)
        props = {"AggGeom":{"KAggregateGeom":{"ConvexElems":{}}}}
        self.assertEqual(len(list(_cooked(props,stream))),1)
        stream[69+len(raw)+2] = 1
        with self.assertRaises(ValueError):
            list(_cooked(props,stream))

    def test_channel_filters_and_shape_position(self):
        self.assertEqual(layers({"CollisionProfileName":"NoCollision"}),())
        self.assertEqual(layers({}),("ground","camera"))
        mask = {"CollisionResponses":{"CollisionResponse":{"ResponseArray":{
            "ResponseChannel":[dict(Channel="Camera",Response="ECR_Ignore")]}}}}
        self.assertEqual(layers(mask),("ground",))
        v,f = _primitive("BoxElems",dict(X=2,Y=4,Z=6,Center={"Vector":[1,2,3]}))
        np.testing.assert_allclose(v.min(0),[0,0,0])
        np.testing.assert_allclose(v.max(0),[2,4,6])
        self.assertEqual(len(f),12)


if __name__=="__main__":
    unittest.main()

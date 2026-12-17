import tempfile
import unittest
from pathlib import Path
import numpy as np
from world_project import write_world,read_cell,describe
from world_collision import collider
from world_nav import build,route,islands,adjacency,load,generate


class NavMesh(unittest.TestCase):
    def setUp(self):
        self.v=np.array([[0,0,0],[0,0,2],[1,0,0],[1,.25,0],[0,.25,2],[1,.25,2]],float)
        self.f=np.array([[0,1,2],[3,4,5]])

    def mesh(self,step=.3,radius=.2,slope=45):
        return build([collider(self.v,self.f)],slope,step,radius)

    def test_step_and_width(self):
        t,l=self.mesh()
        self.assertEqual(len(route(t,l,0,1)),4)
        self.assertEqual(len(l),1)
        for t,l in [self.mesh(step=.1),self.mesh(radius=1.2)]:
            self.assertEqual(islands(adjacency(2,l))[1],2)
            self.assertEqual(route(t,l,0,1),[])

    def test_partial_portal(self):
        self.v[2]=[0,0,0]
        self.v[0]=[-1,0,0]
        self.v[3:]=[[0,0,0],[0,0,1],[1,0,0]]
        t,l=self.mesh()
        self.assertEqual(len(l),1)
        np.testing.assert_allclose(route(t,l,0,1)[1],[0,0,.5])
        self.assertEqual(len(self.mesh(radius=.6)[1]),0)

    def test_slope(self):
        self.v[5,1]=3
        self.assertEqual(len(self.mesh()[0]),1)
        self.assertEqual(len(self.mesh(slope=80)[0]),2)
        with self.assertRaises(ValueError):self.mesh(step=-.1)

    def test_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            obj=dict(vertices=self.v,normals=np.ones((6,3)),uv=np.zeros((6,2)),parts={0:self.f})
            data=([("floor",obj,{0:"stone"})],{"stone":None},dict(source="floor",skipped=[],missing=[]))
            a=write_world(folder,1,"game","01","01",[("01",data)])
            path=Path(a["path"])
            info=generate(path,"01",45,.3,.2,"up")
            self.assertEqual(describe(path)["nav"][0]["regions"],1)
            self.assertEqual(len(read_cell(path,"01:nav")["meshes"]),1)
            file=Path(info["path"])
            with self.assertRaises(ValueError):load(file,"01","no match")
            with self.assertRaises(ValueError):generate(path,"01",45,.3,.2,"down")
            self.assertEqual(describe(path)["nav"][0]["regions"],1)
            generate(path,"01",45,.1,.2,"up")
            self.assertEqual(len(read_cell(path,"01:nav")["meshes"]),2)
            file.write_bytes(b"bad")
            self.assertEqual(describe(path)["nav"][0]["side"],"invalid")
            self.assertTrue(read_cell(path,"01")["meshes"])

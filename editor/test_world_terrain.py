import unittest
import numpy as np
from world_terrain import collision,validate
from world_collision import collider
from world_nav import build,adjacency,islands


class Terrain(unittest.TestCase):
    def setUp(self):
        points=np.array([[0,0,0],[0,0,20],[20,0,0],[20,0,20]])
        faces=np.array([[0,1,2],[2,1,3]])
        poses=np.stack((np.eye(4),np.eye(4)))
        poses[1,0,3]=100
        self.groups=[collider(points,faces,poses)]

    def test_raise_only_here(self):
        brush=validate([["lift",10,0,10,6,1.5,2]])
        result=collision(self.groups,brush,True)
        self.assertEqual(len(result),2)
        raised,other=result
        self.assertAlmostEqual(raised[0][:,1].max(),1.5)
        self.assertEqual(other[0][:,1].max(),0)
        self.assertEqual(other[2][0,0,3],100)
        t,l=build([raised],45,.3,.25)
        self.assertEqual(islands(adjacency(len(t),l))[1],1)
        result=collision(self.groups,brush+[["level",10,1.5,10,6,.25,2]])
        p=result[0][0]
        self.assertTrue(np.allclose(p[np.hypot(p[:,0]-10,p[:,2]-10)<1,1],.25))

    def test_miss(self):
        with self.assertRaises(ValueError):collision(self.groups,[["lift",10,40,10,6,1,2]],True)
        with self.assertRaises(ValueError):validate([["lift",0,0,0,-1,1,2]])
        with self.assertRaises(ValueError):validate([["lift",np.inf,0,0,2,1,2]])

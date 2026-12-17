import unittest
from world_biome import plant
import numpy as np


class Biome(unittest.TestCase):
    def setUp(self):
        points=np.array([[0,0,0],[0,0,10],[10,1,0],[10,1,10]],float)
        self.groups=[(points,np.array([[0,1,2],[2,1,3]]),np.eye(4)[None])]

    def test_scatter(self):
        pts=plant(self.groups,5,.5,5,45,8,25,4)
        self.assertEqual(len(pts),25)
        self.assertEqual(pts,plant(self.groups,5,.5,5,45,8,25,4))
        self.assertNotEqual(pts,plant(self.groups,5,.5,5,45,8,25,5))
        for x,y,z,yaw,scale in pts:self.assertAlmostEqual(x*.1,y,4)

    def test_void(self):
        with self.assertRaises(ValueError):plant(self.groups,12,.5,5,45,8,25,4)
        self.assertLess(len(plant(self.groups,0,0,0,45,8,25,4)),25)
        with self.assertRaises(ValueError):plant(self.groups,0,0,0,45,8,5000,4)

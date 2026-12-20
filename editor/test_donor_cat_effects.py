"""Synthetic IBMB and BR3M samples. No installed game is required."""
import struct
import unittest
import numpy as np
from donor_cat_model import _draws,_texture_names
from donor_cat_effects import _header,_nodes,_blocks,_keys,_resources,has_motion


def triangle():
    raw=bytearray(280)
    struct.pack_into("<4s15I",raw,0,b"BR3M",35,1,0,64,64,152,168,264,280,280,0,0x20001,0,0,0)
    struct.pack_into("<II",raw,84,0xffffffff,0xffffffff)
    struct.pack_into("<5If",raw,96,28,3,0,3,0,.5)
    struct.pack_into("<3H",raw,152,0,1,2)
    for i,(x,y) in enumerate(((0,0),(1,0),(0,1))):
        struct.pack_into("<3fI3f",raw,168+28*i,x,y,0,0xffffffff,0,0,1)
    struct.pack_into("<f",raw,264,.5)
    return raw


def particle():
    raw=bytearray(896)
    struct.pack_into("<4sII",raw,0,b"IBMB",0x01030101,65)
    struct.pack_into("<3I",raw,16,0,1,1)
    struct.pack_into("<3I",raw,32,0xffffffff,40,48)
    struct.pack_into("<I",raw,64,56)
    struct.pack_into("<2I",raw,88,800,816)
    struct.pack_into("<2I",raw,96,0,704)
    struct.pack_into("<I",raw,96+280,2)
    raw[800:806]=b"asset\0"
    struct.pack_into("<I4fI4f",raw,816,1,1.,2.,.25,0.,2,3.,4.,.75,1.)
    return raw


class EffectTests(unittest.TestCase):
    def test_triangle_and_source_area(self):
        raw=triangle()
        item,=_draws(raw)
        self.assertEqual(item.texture,None)
        self.assertEqual(item.step,28)
        self.assertEqual(item.areas[0],.5)
        np.testing.assert_array_equal(item.points[2],[0,1,0])
        np.testing.assert_array_equal(item.faces,[[0,1,2]])

    def test_bad_geometry_rejected(self):
        raw=triangle()
        struct.pack_into("<H",raw,154,3)
        with self.assertRaises(ValueError):list(_draws(raw))
        raw=triangle()
        struct.pack_into("<f",raw,264,7)
        with self.assertRaises(ValueError):list(_draws(raw))
        with self.assertRaises(ValueError):list(_draws(raw[:-1]))

    def test_texture_alias(self):
        raw=struct.pack("<III32sII32s",0,0,3,b"tex",1,3,b"tex")
        self.assertEqual(list(_texture_names(raw)),[(4,0,"tex",0),(44,1,"tex",0)])
        with self.assertRaises(ValueError):list(_texture_names(raw.replace(b"tex",b"dif",1)))

    def test_node_and_key_payload(self):
        raw=particle()
        h=_header(raw)
        self.assertTrue(has_motion(raw))
        refs=_resources(raw,h)
        self.assertEqual(set(refs),{(0,1),(0,2)})
        self.assertEqual(refs[0,1][1],"asset")
        node,=_nodes(raw,h)
        block,=_blocks(raw,h,[node])
        self.assertEqual(block,(816,0,288,2,"Scalar"))
        mode,left,right,values,times=_keys(raw,816,2,"Scalar")
        np.testing.assert_array_equal(mode[:,0],[1,2])
        np.testing.assert_array_equal(left[:,0],[1.,3.])
        np.testing.assert_array_equal(right[:,0],[2.,4.])
        np.testing.assert_array_equal(times,[0.,1.])
        np.testing.assert_array_equal(values[:,0],[.25,.75])

    def test_invalid_tree_or_time(self):
        raw=particle()
        h=_header(raw)
        struct.pack_into("<III",raw,104,1,0,1)
        with self.assertRaises(ValueError):list(_nodes(raw,h))
        raw=particle()
        struct.pack_into("<f",raw,852,-1.)
        with self.assertRaises(ValueError):_keys(raw,816,2,"Scalar")
        raw=particle()
        struct.pack_into("<I",raw,96+288,4)
        with self.assertRaises(ValueError):list(_blocks(raw,h,_nodes(raw,h)))


if __name__=="__main__":
    unittest.main()

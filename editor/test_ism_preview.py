"""Synthetic ISM2 samples for the read-only mesh preview."""
import struct
import unittest
import numpy as np
from donor_static import node_rows,rigid


def mesh(*,standalone=False,bad=None,indices=(1,2,3,0,2,3)):
    b=bytearray(4096)
    def put(off,*words):
        struct.pack_into("<%dI"%len(words),b,off,*words)
    b[:4]=b"ISM2"
    put(16,len(b),4)
    put(32,33,64,11,96,*( (97,112,98,128) if standalone else (3,112,50,128) ))
    put(64,33,12,1,80)
    b[80:84]=b"body"
    put(96,11,12,1,144)
    put(112,97 if standalone else 3,12,int(standalone),144)
    put(128,98 if standalone else 50,12,1,144)
    put(144,10,12,2,176,272)
    put(176,89,24,2,0,100,24,208,240)
    put(208,0,3,12,24,0,512)
    put(240,2,4,18,24,12,512)
    put(272,70,16,1,0,304)
    put(304,69,20,len(indices),5,0)
    struct.pack_into("<%dH"%len(indices),b,324,*indices)
    if bad:struct.pack_into("<3f",b,512+24,*bad)
    return b


class IsmPreviewTests(unittest.TestCase):
    def test_preview_remaps_faces_only_after_validation(self):
        bad=(float("nan"),)*3
        data=mesh(bad=bad)
        with self.assertRaisesRegex(ValueError,"coordinates"):
            rigid(data,bind_pose=True)
        view=rigid(data,bind_pose=True,preview=True)
        self.assertEqual(view["skippedTriangles"],1)
        self.assertEqual(len(view["vertices"]),99)
        self.assertTrue(np.isfinite(view["vertices"]).all())
        np.testing.assert_array_equal(view["parts"]["body"],[[0,1,2]])
        for data in (mesh(bad=bad,indices=(1,2,100)),mesh(bad=bad,indices=(1,2,3)),
                     mesh(bad=(float("nan"),0,0)),mesh(bad=(float("inf"),)*3)):
            with self.assertRaises(ValueError):
                rigid(data,bind_pose=True,preview=True)

    def test_standalone_mesh_is_not_a_map_fragment(self):
        data=mesh(standalone=True)
        with self.assertRaisesRegex(ValueError,"static layout"):
            rigid(data,bind_pose=True)
        with self.assertRaisesRegex(ValueError,"map fragment layout"):
            node_rows(data)
        self.assertIn("body",rigid(data,bind_pose=True,preview=True)["parts"])

import io
import struct
import unittest

from action_u import directory, dds
from action_u_mesh import decode, skeleton


def archive(off=32,size=4,key=0):
    return struct.pack("<8I8I",1,1,0,32,36,0,1,0,0,1,key,16,0,off,size,0)+b"tmd0"


def cat_rig(n,left,right_leg,left_leg):
    # The complete set of common CAT IDs, with a variable number of secondary joints.
    ids=list(range(n))
    ids[1:7]=[3502629220,3634891543,3042508516,4188039365,2386009624,165002967]
    ids[7:20]=[1923054338,2855474325,173039107,3134038616,1502495602,780760036,3078627934,
               1539898667,751816125,3049692167,1510643484,755869578,3020224048]
    ids[left:left+13]=[2291156577,1346120182,4032783200,1086496571,2254334609,4049164807,1750076349,
                       2216219848,4078953566,1779873252,2245705471,4074606185,1809113043]
    ids[right_leg:right_leg+4]=[1780428627,1758112273,3016778138,1370314402]
    ids[left_leg:left_leg+4]=[2416972336,2462422898,1239375097,2879548353]
    return ids


class ActionUTests(unittest.TestCase):
    def test_cat_offsets(self):
        raw=archive()
        self.assertEqual(list(directory(io.BytesIO(raw),len(raw))),[(0,0,64,4)])

    def test_cat_bounds(self):
        for raw in (archive(size=5),archive(off=4),archive(key=1),archive()[:-1],b""):
            with self.assertRaises(ValueError):
                list(directory(io.BytesIO(raw),len(raw)))

    def test_texture_bounds(self):
        for raw in (b"GXT",struct.pack("<4I",16,1,16,3),struct.pack("<4I",16,1,144,0)+bytes(128)):
            with self.assertRaises(ValueError):
                dds(raw,0)

    def test_bad_mesh(self):
        for payload in (b"tmd0",bytes(160),b"tmd0\x00\x00\xe7\x08\x20"+bytes(160)):
            with self.assertRaises(ValueError):
                decode(payload)

    def test_distinct_hdd_limbs(self):
        for hdd,n,left,leg in ((False,72,24,52),(True,63,25,47)):
            ids=cat_rig(n,left,leg,52 if hdd else 56)
            names=skeleton(ids)
            self.assertEqual(names[left+3],"L_hand")
            self.assertEqual(names[leg+2],"R_foot_01")
            self.assertEqual(names[52 if hdd else 56],"L_leg_01")
            with self.assertRaises(ValueError):skeleton(ids+[ids[6]])
            ids[left+3]=999
            with self.assertRaises(ValueError):skeleton(ids)

    def test_preview_wire_format(self):
        import base64
        import numpy as np
        from PIL import Image
        from rebirth_preview import scene
        view=dict(vertices=np.eye(3),normals=np.eye(3),uv=np.zeros((3,2)),
                  parts={"body":np.array([[0,1,2]],dtype=np.int64)})
        data=scene(view,{"body_c":Image.new("RGBA",(1,1))})["meshes"][0]
        self.assertEqual(len(base64.b64decode(data["positions"])),36)
        self.assertEqual(len(base64.b64decode(data["normals"])),36)
        self.assertEqual(len(base64.b64decode(data["uv"])),24)
        self.assertEqual(struct.unpack("<3i",base64.b64decode(data["parts"][0]["indices"])),(0,1,2))



import struct
import unittest
from unittest.mock import patch
from megadimension import colors,face,tid
from hero_assets import validate_forms


class MegadimensionTests(unittest.TestCase):
    def test_argb_and_rgba(self):
        for kind,pixel in ((0x82,b"\xff\x01\x02\x03"),(0x90,b"\x01\x02\x03\xff")):
            d=bytearray(128)+pixel
            struct.pack_into("<4s3I",d,0,b"TID"+bytes([kind]),132,128,1)
            struct.pack_into("<3I2H3I",d,68,1,1,32,1,1,0,4,128)
            self.assertEqual(tid(bytes(d)).getpixel((0,0)),(1,2,3,255))
            with self.assertRaises(ValueError):tid(bytes(d[:-1]))

    def test_truncated_animation(self):
        with self.assertRaises(ValueError):face(struct.pack(">fI",1.4,1),None,None)

    def test_cl3_outside_collection(self):
        d=bytearray(224+560)
        struct.pack_into("<4s4I",d,0,b"CL3L",0,3,2,64)
        struct.pack_into("<32s3I",d,64,b"FILE_COLLECTION",1,560,224)
        struct.pack_into("<II",d,224+516,560,1)
        with self.assertRaises(ValueError):colors(d)

    def test_next_requires_hdd_and_preserves_old_form(self):
        rig=dict(sha="abc",address="assets/model.prefab",scale=1)
        with patch("hero_assets.load_rig",return_value=(None,dict(models=[rig]))):
            with self.assertRaises(ValueError):validate_forms(None,dict(nextRig=rig))
            forms,_=validate_forms(None,dict(normalRig=rig,hddRig=rig))
            self.assertEqual(set(forms),{"normalRig","hddRig"})
            forms,reports=validate_forms(None,dict(normalRig=rig,hddRig=rig,nextRig=rig))
            self.assertEqual(forms["nextRig"],rig)
            self.assertEqual(len(reports),1)

"""Synthetic nested FxED material references and vertex formats."""
from struct import pack_into
import unittest
import numpy as np
from donor_ninja_fx import _graphics,_geometry,nested


class NinjaFxTests(unittest.TestCase):
    def test_graphic_fields_are_typed(self):
        raw=np.zeros((3,68),"<u4")
        short=raw.view("<u2")
        short[0,4:10]=[2,0xffff,2,7,5,0x405]
        short[1,4:10]=[2,0xffff,1,7,0xffff,0x405]
        short[2,4:10]=[4,0,0,0xffff,0xffff,0x200]
        usage,refs=_graphics(raw,3,8)
        self.assertEqual(usage[2],[(0,(7,5)),(1,(7,))])
        self.assertEqual(refs[2]["textures"],(4,))
        self.assertIsNone(refs[2]["model"])
        with self.assertRaises(ValueError):_graphics(raw,2,8)
        with self.assertRaises(ValueError):_graphics(raw,3,7)

    def test_packed_uv_precedes_last_word(self):
        b=bytearray(160+3*28)
        h=[0]*40
        h[1]=0xb70000
        h[23]=160
        for i in range(3):
            pack_into("<3f",b,160+i*28,0.,float(i),0.)
            pack_into("<hhI",b,180+i*28,512,1024,0x12345678)
        view=_geometry(b,h,3,np.array([[0,1,2]]))
        np.testing.assert_allclose(view["uv"],[[.5,1.]]*3)
        with self.assertRaises(ValueError):_geometry(b[:-1],h,3,None)

    def test_nested_selection(self):
        self.assertEqual(nested("FxED/ch01.cat/0#3@model/7.tmd2")[1],"7")
        self.assertIsNotNone(nested("FxED/com.cat/0#3"))
        self.assertIsNone(nested("FxED/../ch01.cat/0#3"))
        self.assertIsNone(nested("FxED/com.cat/0#2@model/7.tmd2"))


if __name__=="__main__":unittest.main()

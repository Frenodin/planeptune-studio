import unittest
from struct import pack
import numpy as np
from virtual_stars_motion import angles,spherical
from four_go_motion import sequence
from pssg_motion import rotation
from cat_motion import header
from motion_catalog import build_motion
from types import SimpleNamespace


class ExtraMotion(unittest.TestCase):
    def test_spherical_turn(self):
        # The MPK parameters select rotation axes X, Y, Z respectively.
        actual=spherical(np.array([[0,0,.25],[.5,0,.25],[0,.5,.25]]))
        np.testing.assert_allclose(actual@np.array([1.,0,0]),[[1,0,0],[0,0,-1],[0,1,0]],atol=1.e-6)
        np.testing.assert_allclose(np.linalg.det(actual),1)

    def test_mpk_ranges(self):
        channel=pack("<IHHf",2,3,4,0)
        series=pack("<IHH3f",4,3,8,0,.25,.5)
        row=channel*6+bytes(4)+channel*3
        data=row*2+channel*5+series+bytes(4)+channel*3
        self.assertEqual(list(angles(data,3,1)[0,:,2]),[0,.25,.5])
        for bad in (data[:-1],data+bytes(4),pack("<I",0xffffffff)+data[4:]):
            with self.assertRaises(ValueError):angles(bad,3,1)

    def test_invalid_packages(self):
        with self.assertRaises(ValueError):sequence(bytes(777),"unrelated")
        with self.assertRaises(ValueError):header(b"tmo1"+bytes(60))
        with self.assertRaises(ValueError):rotation(np.zeros((1,4)))

    def test_attack_binding(self):
        import battle_fx
        for code in (0,30031,30501):
            item=dict(code=code,percent=20)
            self.assertEqual(battle_fx.validate(None,item),item)
        for code,pct in ((1,0),(30051,100),(30051,-1),(True,1)):
            with self.assertRaises(ValueError):battle_fx.validate(None,dict(code=code,percent=pct))
        with self.assertRaises(ValueError):
            battle_fx.validate(None,dict(code=0,percent=0,sha="bad",address="../x"))
        with self.assertRaises(ValueError):
            battle_fx.inspect(b"not a bundle","assets/ef_bt_pl_058_001.prefab")

    def test_unknown_game(self):
        with self.assertRaises(ValueError):build_motion(SimpleNamespace(game=999),{},None,None,"001",None)

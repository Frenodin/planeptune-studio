"""Synthetic tactical map and foreign marker fixtures."""
from struct import pack
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np
from donor_noire_world import _grid,_board,_solid,_tiles,cells
from donor_noire_layout import layouts


def board():
    tri=pack("<9f",0,0,0,0,0,1,1,0,0)
    return (pack("<8sIII6f",b"Grid    ",156,2,1,-1,5,-1,5,1,6)
            +pack("<8f",*([10000.]*4),*([1.5]*4))+pack("<II",1,1)+tri+tri)


class NoireTests(unittest.TestCase):
    def test_tactical_cells(self):
        raw=board()
        grid=_grid({"Grid":raw})
        self.assertEqual(len(_solid(grid)[1]),1)
        flags=pack("<6I",8,0,0,11,0xffffffff,0)
        data=pack("<II",0,0x38300007)
        source=SimpleNamespace(app="Noire",read=lambda n:flags if "_GridBase" in n else data)
        _board(source,grid,"01_01")
        self.assertEqual(grid["origin"],(1,0))
        scene,images,_=_tiles(source,"01_01",grid)
        self.assertEqual(list(images),["Board_7.png"])
        np.testing.assert_allclose(scene[0][1]["vertices"].mean(0),[.5,1.5,5.5])
        with self.assertRaises(ValueError):_grid({"Grid":raw[:-4]})

    def test_unplaced_is_not_a_fake_position(self):
        grid=dict(origin=(1,0),min=(-1.,5.),size=(2,1),y=np.array([[0,1.5]]),valid=np.array([[False,True]]))
        info=dict(index=923,main="01_01",battle="01")
        points=[("Enemy","Unit",dict(x=0,z=0,face=1),"enemy"),
                ("Stage","Other",dict(x=2,z=20,face=0),"trigger")]
        with patch("donor_noire_layout.quests",return_value={"Battle":info}),\
             patch("donor_noire_layout._stage",return_value=points):
            data,=layouts(None,"01_01",grid,None)
        self.assertEqual(len(data["records"]),2)
        entry,=data["entries"]
        self.assertEqual((entry["x"],entry["y"],entry["z"]),(.5,1.5,5.5))
        self.assertEqual(entry["record"],0)
        self.assertEqual(data["records"][1]["entryKeys"],[])
        self.assertTrue(data["records"][1]["locator"]["type_Stage_"][0]["outsideGrid"])

    def test_same_id_different_area(self):
        for name,expected in [
                ("Model/Map/Main/map13_02.pck/map13_02_mod.mdl#0",("113","002")),
                ("Model/Map/Collision/colmap13_02.pck/colmap13_02_mod.mdl#0",("113","102")),
                ("MapData/MapGrid_13_02.bin",("113","202")),
                ("Model/Map/Battle/btmap13_02.pck/btmap13_02_mod.mdl#0",("13","002"))]:
            self.assertEqual(cells(None,{},name)[:2],expected)


if __name__=="__main__":unittest.main()

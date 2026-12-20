"""Synthetic CPK grouping, instance transforms and PS3 collision semantics."""
from types import SimpleNamespace
import unittest
import numpy as np
from donor_legacy_layout import layout
from donor_legacy_world import map_files,cells,data_rows
from donor_pssg_world import _target,_locators,_island,_physical


def point(name,x,y,z):
    matrix=np.eye(4,dtype=">f4")
    matrix[3,:3]=[x,y,z]
    return "NODE",dict(id=name),b"",[("TRANSFORM",{},matrix.tobytes(),[])]


def fixture():
    folder="3D/Dungeon/0100/0010/"
    edit="3D/Battle/0100/Edit/01/"
    contents={folder+"Model01.PSSG":(35,903),folder+"Collision.PSSG":(36,904),
              folder+"Model001.PSSG":(37,905),edit+"Edit3D.h":(38,906),
              edit+"main.stcm2":(39,907),"3D/Battle/0100/Model01.PSSG":(40,908)}
    return SimpleNamespace(game=14,archives={"object":SimpleNamespace(name="object.cpk")},
            table=lambda k:contents,read=lambda a,k:b'#include "Edit3D.h"\r\r\n setHsFogRange( 0, 3.5);\n')


class PssgWorldTests(unittest.TestCase):
    def test_exact_record_and_variants(self):
        src=fixture()
        self.assertIn(("object.cpk",905),map_files(src))
        self.assertNotIn(("object.cpk",37),map_files(src))
        path="3D/Dungeon/0100/0010/"
        self.assertEqual(cells(src,path+"Collision.PSSG#36")[:2],("0100","0010"))
        self.assertEqual(cells(src,path+"Model001.PSSG#37")[:2],("0100","20010"))
        self.assertEqual(_target(path+"最適化前/Model01.PSSG"),("0100","40010"))
        with self.assertRaises(ValueError):cells(src,path+"Model001.PSSG#905")

    def test_exit_is_trigger(self):
        data=layout(2,"cell")
        v=np.array([[0,1,1],[0,1,5],[2,1,1],[2,1,5]])
        view=dict(vertices=v,parts={"main":np.array([[0,1,2],[2,1,3]])})
        parts=[("",view,{"main":k}) for k in ("collision_exit","collsiion_wall")]
        solids=list(_physical(data,"File",parts))
        self.assertEqual(len(solids),1)
        p,=data["entries"]
        self.assertEqual((p["x"],p["y"],p["z"],p["record"]),(1,1,3,0))

    def test_locator_assembly_does_not_change_source(self):
        data=layout(1,"Locator")
        root=("ROOTNODE",{},b"",[point("locator_A",2,-3,1),point("locator_main",0,0,0)])
        _locators(data,"Locator",{"ROOTNODE":[root]})
        view=dict(vertices=np.array([[1.,2.,3.]]),normals=np.array([[1.,0,0]]))
        obj=[("scene",view,{})]
        main=(obj,{},dict(_logic=[data],sourceFiles=["main"]))
        piece=(obj,{},dict(sourceFiles=["part"]))
        parts,_,meta=_island(main,[piece],"01")
        np.testing.assert_allclose(parts[1][1]["vertices"],[[3.,-1.,4.]])
        np.testing.assert_allclose(view["vertices"],[[1.,2.,3.]])
        self.assertEqual(meta["slotOrder"],["locator_main","locator_A"])
        self.assertTrue(meta["_noVisualCollision"])
        self.assertIsNone(_island(main,[],"01"))

    def test_script_identity_and_links(self):
        src=fixture()
        path="3D/Battle/0100/Edit/01/"
        rows=list(data_rows(src,"object.cpk",path+"main.stcm2#39",907))
        self.assertEqual(rows[1]["link"],path+"Edit3D.h#38")
        self.assertIn("setHsFogRange",rows[2]["text"])
        with self.assertRaises(ValueError):
            data_rows(src,"other.cpk",path+"main.stcm2#39",907)


if __name__=="__main__":unittest.main()

"""Small synthetic CAT grids, markers and mission links."""
from struct import pack
import unittest
from types import SimpleNamespace
import numpy as np

import donor_cat_world as stage
from donor_legacy_layout import layout
import donor_legacy_world


def text(s):
    return bytes([len(s)])+s.encode()


def field(name):
    return text("Ver.")+pack("<II",101,1)+text(name)+bytes(12)


def floor(*triangles):
    n=96+80*len(triangles)
    b=pack("<16I",64,0,1,1,0,0,0,0,0,0,64,n,n,0,0,0)+pack("<I",80)+bytes(12)
    b+=pack("<4I",len(triangles),0,0,0)
    for tri in triangles:
        b+=pack("<4f",0,1,0,0)+b"".join(pack("<4f",*p,1) for p in tri)+bytes(16)
    return b


class StageTests(unittest.TestCase):
    def test_grid_padding_and_duplicate_boundaries(self):
        a,b,c=(0,0,0),(100,0,0),(0,0,100)
        raw=floor((a,b,c),(a,b,c),(a,c,b),(a,a,c))
        self.assertEqual(len(stage._triangles(raw)),4)
        vertices,faces,_=stage._ground(raw)
        self.assertEqual(len(faces),2)
        np.testing.assert_allclose(vertices[faces[0]],[[0,0,0],[1,0,0],[0,0,1]])
        self.assertIsNone(stage._ground(floor()))
        with self.assertRaises(ValueError):stage._ground(raw[0:-1])

    def test_empty_tit_floor(self):
        head=pack("<4sIII7fII",b"TIT\0",131072,16,52,.01,0,0,0,20,100,20,2,0)
        base=head+pack("<ffIII",1e12,1e12,0,0,92)+pack("<ffIII",1,2,2,1,92)
        first,last=list(stage._grid(base+pack("<4H",300,3,0,255)))
        self.assertEqual(first[2],(None,None,0,0))
        self.assertEqual(last[2],(1,2,2,1))
        self.assertEqual(last[-1][0,0].tolist(),[300,3])
        with self.assertRaises(ValueError):list(stage._grid(base))

    def test_dual_enemy_actions(self):
        d=layout(9001,"Mission")
        member=text("en64_01")+text("Noting")+pack("<ii2fiBi",3,1,1,1,5,0,-1)
        args=pack("<IIB",6,0,0)
        raw=pack("<I",1)+text("EnmSolo")+pack("<9f",100,200,300,0,45,0,1,1,1)
        raw+=text("Solo")+member+args+text("Group")+member*5+args
        stage._records(d,9,"ENEMY",raw)
        entry,=d["entries"]
        self.assertEqual((entry["x"],entry["y"],entry["z"],entry["yaw"]),(1,2,3,45))
        self.assertEqual((entry["record"],entry["kind"]),(0,"enemy"))
        actions=d["records"][0]["locator"]["type_EnmSolo_"][0]["actions"]
        self.assertEqual([len(a["variants"]) for a in actions],[1,5])
        with self.assertRaises(ValueError):stage._records(d,9,"ENEMY",raw+b"\0")

    def test_mission_lookup(self):
        self.assertEqual(stage._field(field("bg03"))[0],"bg/bg03_00.cat")
        self.assertEqual(stage._field(field("bg02_01"))[0],"bg/bg02_01.cat")
        with self.assertRaises(ValueError):stage._field(field("../bg02"))
        name="bg/main/a.cat/9#0"
        src=SimpleNamespace(game=8,_legacy_records={11:("bg/main/a.cat",name,22,10)})
        self.assertEqual(donor_legacy_world.map_files(src),{("bg/main/a.cat",11)})
        with self.assertRaises(ValueError):donor_legacy_world.data_rows(src,"bg/main/b.cat",name,11)


if __name__=="__main__":unittest.main()

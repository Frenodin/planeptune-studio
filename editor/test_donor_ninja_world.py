"""Synthetic Ninja Wars geometry and placement checks."""
from struct import pack
from types import SimpleNamespace
import unittest
import numpy as np
from donor_legacy_layout import layout
import donor_ninja_layout as loc
import donor_ninja_world as maps


def tch(version):
    narrow=version==3
    faces=pack("<6H" if narrow else "<6I",1,1,3,0,1,2)
    result=pack("<5IHHII",version,1,3,0,0,1,1,0,len(faces))+faces
    result+=pack("<9f",0,0,0,0,0,1,1,0,0)
    return result+pack("<3f6I",0,0,1,1,1,1,1,0,0)


class NinjaTests(unittest.TestCase):
    def test_tch_width_and_cell(self):
        for version in (2,3):
            source=tch(version)
            xyz,groups,grid=maps._tch(source)
            self.assertEqual(grid["width"],1)
            self.assertEqual(grid["links"],1)
            np.testing.assert_array_equal(xyz,[[0,0,0],[0,0,1],[1,0,0]])
            np.testing.assert_array_equal(groups[0][1],[[0,1,2]])
            with self.assertRaises(ValueError):maps._tch(source[:-4]+pack("<I",2))
            with self.assertRaises(ValueError):maps._tch(source[:-4])

    def test_foreign_object(self):
        raw=pack("<IIII9fIII40H",1,0,0,1,10,20,30,0,np.pi/2,0,1,1,1,1,2,0,2,234,*([0]*38))
        src=SimpleNamespace(_ninja_tables={loc.OBJECTS:pack("<II400s",1,2,b"tsudura_00")})
        data=layout(22,"test")
        loc.placements(src,data,"points",raw)
        entry=data["entries"][0]
        self.assertEqual(entry["kind"],"treasure")
        self.assertEqual(entry["record"],0)
        self.assertAlmostEqual(entry["yaw"],90,places=4)
        self.assertEqual(data["records"][0]["locator"]["type_Object_"][0]["item"],234)

    def test_path_continues_across_groups(self):
        b=pack("<12I",1,0,0,2,1,48,0,0,1,96,0,0)
        b+=b"".join(pack("<5fHH24x",1,2,3,2,-1,1,i) for i in range(2))
        data=layout(21,"test")
        loc.placements(None,data,"bg00_path.bin",b)
        self.assertEqual([r["locator"]["type_Path_"][0]["path"] for r in data["records"]],[1,1])

    def test_unreferenced_placement_stays_unassigned(self):
        def mission(n):return pack("<III16s588x",2,n,4,b"bgm")
        b=pack("<I",1)+mission(1)+mission(2)
        src=SimpleNamespace(_ninja_tables={loc.MISSIONS:b})
        self.assertEqual(list(loc.missions(src)),["binary/Placement/free01.cat"])
        self.assertEqual(loc.missions(src)["binary/Placement/free01.cat"]["stage"],4)

    def test_camera_and_ui(self):
        for name in ("mdl/tch/bg01_00_cam.tch","mdl/tch/touch_kabe.tch","mdl/tch/l_bg05_00_yuka.tch"):
            scene=maps.preview(SimpleNamespace(read=lambda _:tch(2)),{},name)
            self.assertEqual(len(scene["meshes"]),1)
            self.assertEqual(scene["missingDiffuse"],0)


if __name__=="__main__":unittest.main()

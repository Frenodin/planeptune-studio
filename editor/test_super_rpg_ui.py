"""Synthetic checks for Canvas layout and non-colliding menu pages."""
import io
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
import numpy as np

from donor_legacy_layout import add,layout,markers
from super_rpg import SuperRPG
from super_rpg_ui import _quad
import world_collision
import world_project


class CanvasTests(unittest.TestCase):
    def test_sliced_and_pivot(self):
        quad=_quad(np.array([100.,60.]),np.array([.25,.5]),(80,40,4,10,6,3))
        self.assertEqual(len(quad["parts"][0]),18)
        np.testing.assert_allclose(quad["vertices"][[0,5,10,15]],
            [[-25,-30,0],[-21,-20,0],[69,27,0],[75,30,0]])
        np.testing.assert_allclose(quad["uv"][[0,5,10,15]],
            [[0,1],[.05,.75],[.925,.075],[1,0]])

    def test_fill(self):
        for mode,direction,x,y in [(0,0,25.,60.),(0,1,100.,60.),(1,0,100.,15.),(1,1,100.,60.)]:
            quad=_quad(np.array([100.,60.]),np.zeros(2),fill=(mode,direction,.25))
            np.testing.assert_allclose(quad["vertices"][-1],[x,y,0.])
            np.testing.assert_allclose(quad["vertices"][0],
                [75. if direction and not mode else 0.,45. if direction and mode else 0.,0.])

    def test_exact_foreign_markers(self):
        page=layout(22,"entry")
        add(page,20,7,"Camera",[5,4,3],tag="Camera")
        add(page,20,7,"Another",[5,4,3],tag="Button",fields={"active":False})
        a,b=page["entries"]
        self.assertNotEqual(a["id"],b["id"])
        self.assertEqual((a["record"],b["record"]),(0,0))
        self.assertEqual(page["records"][1]["locator"]["type_Button_"],[{"active":False}])
        objects,_=markers(page)
        self.assertEqual(len(objects),2)
        np.testing.assert_allclose(objects[0][1]["vertices"].mean(axis=0),[5,4,3])

    def test_explicit_collider_only(self):
        v=_quad(np.array([100.,60.]),np.zeros(2))
        source=world_collision.collider(v["vertices"],v["parts"][0])
        for explicit,expected in [({},set()),({"ground":[source]},{"ground"}),({"camera":[source]},{"camera"})]:
            meta={"_noVisualCollision":True,"_colliders":explicit}
            with zipfile.ZipFile(io.BytesIO(),"w") as z:
                world_collision.write(z,world_project.put,"000",[("screen",v,{0:"img"})],meta)
                self.assertEqual(set(meta["collision"]),expected)
                for key in expected:
                    self.assertEqual(meta["collision"][key]["mode"],"source")
                    self.assertEqual(meta["collision"][key]["triangles"],2)
                self.assertNotIn("_noVisualCollision",meta)

    @unittest.skipUnless(os.environ.get("SUPER_RPG_ROOT"),"set SUPER_RPG_ROOT to read the installed scenes")
    def test_installed_pages(self):
        source=SuperRPG(Path(os.environ["SUPER_RPG_ROOT"]))
        names=[n for n in source.scenes.values() if n.startswith("data/scenes/")]
        self.assertTrue(names)
        for name in names:
            with self.subTest(scene=name),tempfile.TemporaryDirectory() as out:
                info=world_project.save(source,name,out)
                self.assertTrue(info["objects"])
                self.assertFalse(any(info["ground"]+info["camera"]))
                for cell in info["cells"]:
                    self.assertTrue(world_project.read_cell(info["path"],cell)["meshes"])


if __name__=="__main__":unittest.main()

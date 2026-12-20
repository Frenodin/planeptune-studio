import base64
import unittest
from pathlib import PurePosixPath

from catalog import game_assets
from fitting import resolve_outfit
from model_preview import assembled, local_matrix, np, prefab_transform
from stand import SOURCE


class FittingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = game_assets(SOURCE)
        cls.assets = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)

    def outfit(self, form, weapon=200102, costume=300102, accessory=400016, processors=1, hero=1):
        form_asset = self.assets.equipment_models[form]["asset"]
        return resolve_outfit(self.assets, form_asset, hero, weapon, costume, accessory, processors)

    def test_uni_diffuse_mask_is_not_hair_transparency(self):
        from io import BytesIO
        from PIL import Image
        for model in ("C0600_001", "C0610_001", "C0650_001"):
            with self.subTest(model=model):
                scene = assembled(self.assets, self.assets.equipment_models[model]["asset"], (), materials=True)
                hair = {m["key"] for m in scene["materials"] if m["name"] in ("001_M_hair","001_M_hair_front")}
                layers = [p for mesh in scene["meshes"] for p in mesh["parts"] if p.get("material") in hair]
                self.assertEqual(len(hair), 2)
                self.assertEqual({p["material"] for p in layers}, hair)
                for key in {p["texture"] for p in layers}:
                    image = Image.open(BytesIO(base64.b64decode(scene["textures"][key])))
                    self.assertEqual(image.getchannel("A").getextrema(), (255,255))

    def test_owner_slot_and_costume_rules(self):
        normal = self.outfit("C0100_001")
        self.assertTrue(normal["body"].endswith("/C0150_001.prefab"))
        self.assertEqual([(p["slot"], p["model"]) for p in normal["parts"]], [("weapon", 102), ("accessory", 2)])
        automatic = self.outfit("C0100_001", weapon=0, accessory=-1)
        self.assertEqual([(p["slot"], p["model"]) for p in automatic["parts"]], [("costume", 151)])
        bare = self.outfit("C0110_001", weapon=0, accessory=0, processors=0)
        self.assertEqual(bare["parts"], [])
        self.assertTrue(bare["body"].endswith("/C0110_001.prefab"))
        left = self.outfit("C0800_001", weapon=200801, costume=300801, accessory=0, hero=8)
        self.assertEqual(left["parts"][0]["socket"], "LOC_WL01")
        for key in (dict(weapon=200201), dict(accessory=400002), dict(costume=300202), dict(accessory=200101)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.outfit("C0100_001", **key)
        with self.assertRaises(ValueError):
            self.outfit("C0200_001")

    @staticmethod
    def transform(root, path):
        matrix = local_matrix(root)
        for name in path.split("/"):
            tr, = (c.read() for c in root.m_Children if c.read().m_GameObject.read().m_Name == name)
            matrix = matrix @ local_matrix(tr)
            root = tr
        return matrix

    def test_weapon_and_accessory_rest_positions_on_both_rigs(self):
        for form in ("C0100_001", "C0110_001"):
            outfit = self.outfit(form)
            result = assembled(self.assets, outfit["body"], outfit["parts"], True, outfit=outfit)
            source = result["animation"]
            parts = result["outfit"]["parts"]
            self.assertEqual(sum(p["slot"] == "processor" for p in parts), 9 if form == "C0110_001" else 0)
            self.assertEqual(len(result["meshes"]), len(source["meshes"]))
            self.assertEqual(len(source["mounts"]), len(parts))
            root = prefab_transform(self.assets, outfit["body"])
            for index, (part, binding) in enumerate(zip(parts, source["mounts"], strict=True)):
                self.assertEqual(part["asset"], binding["asset"])
                self.assertIn(binding["bundle"], source["bundles"])
                self.assertIn(f"~{index}/", source["meshes"][part["firstMesh"]])
                with self.subTest(form=form, asset=part["asset"]):
                    anchor = self.transform(root, binding["parent"])
                    if part["bone"]:
                        self.assertEqual((part["socket"], part["bone"]), ("LOC_A01", "Character1_Head"))
                        ref = prefab_transform(self.assets, outfit["socketReference"])
                        def find(tr):
                            if tr.m_GameObject.read().m_Name == "LOC_A01":
                                return tr
                            return next((v for c in tr.m_Children if (v := find(c.read())) is not None), None)
                        anchor = anchor @ local_matrix(find(ref))
                    else:
                        self.assertEqual(PurePosixPath(binding["parent"]).name, part["socket"])
                    original = assembled(self.assets, part["asset"], ())["meshes"][0]
                    def points(mesh):
                        coords = np.frombuffer(base64.b64decode(mesh["positions"]), "<f4").reshape(-1, 3)
                        return coords * [-1, 1, 1]
                    expected = points(original) @ anchor[:3, :3].T + anchor[:3, 3]
                    actual = points(result["meshes"][part["firstMesh"]])
                    np.testing.assert_allclose(actual, expected, atol=1e-5, rtol=1e-5)
            self.assets.bundles.clear()


if __name__ == "__main__":
    unittest.main()

"""Verify rig/controller identity, localized overrides and the mesh order used in playback."""
import unittest
from pathlib import Path

from animation_source import animation_source, controller_for
from catalog import game_assets
from model_preview import assembled
from stand import SOURCE


class AnimationSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = game_assets(SOURCE)
        cls.assets = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)

    def test_controller_for_every_character_and_form(self):
        assets = self.assets
        models = set()
        forms = []
        for kind, table in (("hero","DbCharaPlayer"),("enemy","DbCharaEnemy")):
            source, rows = assets.rows(table)
            for index, row in enumerate(rows):
                record = assets.character(kind,source,index,row)
                options = [record["prefab"], *record["prefabVariants"]]
                models.update(asset["asset"] for asset in options)
                forms.extend((row["id_"],asset["modelId"]) for asset in options if asset.get("role")=="hdd")
        self.assertEqual(len(models),223)
        self.assertEqual(forms,[(i,i*100+10) for i in range(1,9)])
        for model in models:
            controller = controller_for(assets,model)
            self.assertIsNotNone(controller,model)
            self.assertTrue((SOURCE / controller["bundle"]).is_file())
            if "/Language/" in model:
                self.assertEqual(model.split("/Language/")[1].split("/")[0],controller["asset"].split("/Language/")[1].split("/")[0])

    def test_override_uses_base_bundle_and_stable_surfaces(self):
        prefab = self.assets.character_prefabs["C5002_001"][0]["asset"]
        scene = assembled(self.assets,prefab,(),True)
        source = scene["animation"]
        self.assertEqual(source["meshes"], ["s:C5001/Model"])
        self.assertEqual(len(scene["meshes"]),len(source["meshes"]))
        self.assertTrue(source["controller"].endswith("C5002.overrideController"))
        self.assertEqual([Path(p).name for p in source["bundles"]],
                         ["chara_c5001_assets_all.bundle","chara_c5002_assets_all.bundle"])
        self.assertEqual(source["floorY"],0)
        self.assertNotIn("animation",assembled(self.assets,prefab,()))

    def test_weapon_preview_has_no_actor_controller(self):
        asset = self.assets.equipment_models["W0101_001"]["asset"]
        self.assertIsNone(animation_source(self.assets,asset,[]))


if __name__=="__main__":
    unittest.main()

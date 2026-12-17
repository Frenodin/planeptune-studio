"""Verify inventory cards, original assets and typed references in the indexed PC build."""
import base64
import io
import hashlib
import json
import re
import unittest
from collections import Counter

from catalog import game_assets
from item_catalog import add_items, item_tables
from model_preview import assembled
from PIL import Image
from stand import SOURCE


def field_value(row, path):
    for key in re.findall(r"\w+", path):
        row = row[int(key)] if key.isdigit() else row[key]
    return row


class InventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = game_assets(SOURCE)
        cls.assets = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)
        actors = [{"id":row["id_"], "kind":"enemy"} for row in cls.assets.rows("DbCharaEnemy")[1]]
        cls.catalog = {"records": actors.copy()}
        add_items(cls.assets, cls.catalog)
        cls.drops = {r["id"]: r.get("drops",[]) for r in actors}
        cls.items = {r["id"]: r for r in cls.catalog["records"] if "item" in r}
        cls.actors = {f"{kind}/{row['id_']}": row for kind, table in
                      (("hero", "DbCharaPlayer"), ("enemy", "DbCharaEnemy")) for row in cls.assets.rows(table)[1]}

    def test_inventory_tables_and_icons(self):
        self.assertEqual(len(self.items)+len(self.drops), len(self.catalog["records"]))
        expected = {r["id_"]: (source, idx, r) for source, rows in item_tables(self.assets)
                    for idx, r in enumerate(rows)}
        self.assertEqual(self.items.keys(), expected.keys())
        self.assertEqual(self.assets.clone_options.item_ids, sorted(expected))
        self.assertEqual(Counter(r["kind"] for r in self.items.values()), {"weapon":278, "gear":333, "item":112})
        for number, (source, index, raw) in expected.items():
            record = self.items[number]
            self.assertEqual((record["source"], record["rowIndex"]), (source, index))
            self.assertEqual(json.loads(record["item"]["data"]), raw)
            self.assertIn(record["name"], record["aliases"])
            self.assertIn(record["en"], record["aliases"])
        icon_keys = {r["item"]["icon"] for r in self.items.values()}
        self.assertEqual(icon_keys, self.catalog["itemIcons"].keys())
        self.assertEqual(len(icon_keys), 41)
        for png in self.catalog["itemIcons"].values():
            with Image.open(io.BytesIO(base64.b64decode(png))) as sprite:
                self.assertEqual(sprite.size, (128,128))
                sprite.verify()
        self.assertTrue((SOURCE / self.catalog["itemAtlas"]["bundle"]).is_file())
        self.assertEqual(self.items[99601]["name"], "Без названия")
        self.assertIn("/Additional/", self.items[300102]["source"]["asset"])

    def test_native_static_models(self):
        self.assertEqual(sum(r["prefab"] is not None for r in self.items.values()), 567)
        for record in self.items.values():
            if record["prefab"] is None:
                self.assertNotIn(record["item"]["category"], (1,3,4))
                continue
            for model in [record["prefab"], *record["prefabVariants"]]:
                self.assertTrue((SOURCE / model["bundle"]).is_file())
                self.assertTrue(model["asset"].endswith(".prefab"))
                self.assertGreater(model["modelId"], 0)
        sword = self.items[200101]
        self.assertEqual([(v["role"],v["modelId"]) for v in [sword["prefab"], *sword["prefabVariants"]]],
                         [("normal",101), ("hdd",201)])
        for model in (sword["prefab"], sword["prefabVariants"][0], self.items[300102]["prefab"], self.items[400001]["prefab"]):
            preview = assembled(self.assets, model["asset"], ())
            self.assertTrue(preview["meshes"])
            self.assertTrue(preview["textures"])

    def test_weapon_portraits_use_each_model_and_color(self):
        from enemy_portraits import render
        from weapon_portraits import weapon_view
        weapons = [r for r in self.items.values() if r["kind"] == "weapon"]
        hashes = set()
        for r in weapons:
            with Image.open(io.BytesIO(base64.b64decode(r["portrait"]))) as sprite:
                self.assertEqual(sprite.size, (112,112))
                self.assertEqual(sprite.getchannel("A").getextrema(), (0,255))
                hashes.add(hashlib.sha256(sprite.tobytes()).digest())
        self.assertEqual(len(hashes),278)
        self.assertEqual(self.items[200501]["item"]["icon"],self.items[200502]["item"]["icon"])
        for number, model_key in ((200501,"W0901_001"),(200502,"W0901_002"),(200506,"W0902_001")):
            record = self.items[number]
            self.assertEqual(record["modelKey"], model_key)
            model = assembled(self.assets, record["prefab"]["asset"], ())
            with Image.open(io.BytesIO(base64.b64decode(record["portrait"]))) as sprite:
                self.assertEqual(sprite.tobytes(), render(model,weapon_view(model)).tobytes())

    def test_every_reference_points_to_the_correct_item_or_effect(self):
        native = self.catalog["referenceRows"]
        rows = {}
        for key, entry in native.items():
            source, table = self.assets.rows(entry["table"])
            self.assertEqual(self.catalog["referenceSources"][entry["table"]], source)
            raw = table[entry["rowIndex"]]
            self.assertEqual(entry["id"], raw["id_"])
            self.assertEqual(json.loads(entry["data"]), raw)
            rows[key] = raw
        rows.update(self.actors)
        roles = Counter()
        for number, item in self.items.items():
            details = item["item"]
            for ref in details["uses"]:
                row = rows[ref["target"]]
                self.assertEqual(field_value(row,ref["field"]),number)
                roles[ref["relation"]] += 1
                if ref["relation"] == "lottery":
                    self.assertEqual(row["data_type_"],0)
                if ref["relation"] == "objective":
                    self.assertIn(row["order_type_"],(0,2))
                if ref["relation"] in ("drop","dropRoll"):
                    self.assertIn(dict(ref,target=f"DbItem/{number}"),self.drops[row["id_"]])
            for ref in details["related"]:
                self.assertEqual(field_value(json.loads(details["data"]),ref["field"]),rows[ref["target"]]["id_"])
        self.assertEqual(roles, {"dropRoll":436,"chest":295,"shop":260,"lottery":214,"floor":93,"arenaReward":88,
                                 "drop":69,"orderReward":63,"equipped":30,"objective":26})

    def test_neptune_and_dogoo_cards(self):
        sword = self.items[200101]
        self.assertEqual((sword["name"],sword["en"],sword["jp"]), ("Деревянный меч","Wooden Sword","木刀"))
        self.assertEqual(sword["stats"]["str"],50)
        self.assertIn({"target":"hero/1","relation":"equipped","field":"equip_weapon_"},sword["item"]["uses"])
        self.assertIn({"target":"hero/1","relation":"wearer","field":"custom_[0]"},sword["item"]["related"])
        grass = self.items[100001]["item"]
        self.assertEqual(len(grass["uses"]), 96)
        self.assertEqual([(r["slot"],r["ratio"]) for r in grass["uses"] if r["target"]=="enemy/110"],[(1,85),(2,70)])
        self.assertIn({"target":"DbSkill/70001","relation":"effect","field":"custom_[0]"},grass["related"])


if __name__ == "__main__":
    unittest.main()

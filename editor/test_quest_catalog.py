import csv
import io
import json
import unittest
from collections import Counter

from catalog import character_catalog, game_assets
from quest_catalog import TABLES, read_scene
from stand import SOURCE


class QuestCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = game_assets(SOURCE)
        cls.assets = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)
        catalog = character_catalog(SOURCE, include_items=True, include_quests=True)
        cls.quests = {r["id"]: r for r in catalog["records"] if r["kind"] == "quest"}
        cls.items = {r["id"]: r for r in catalog["records"] if r.get("item")}

    def test_native_rows_and_scene_availability(self):
        counts = Counter()
        for table in TABLES:
            source, rows = self.assets.rows(table)
            for index, row in enumerate(rows):
                record = self.quests[row["id_"]]
                self.assertEqual((record["source"], record["rowIndex"]), (source, index))
                self.assertEqual(json.loads(record["quest"]["data"]), row)
                self.assertTrue(record["name"] and record["en"] and record["aliases"])
                counts[table] += 1
        self.assertEqual([counts[t] for t in TABLES], [302, 43, 105, 47])
        self.assertEqual(len(self.quests), sum(counts.values()))
        unavailable = [r["id"] for r in self.quests.values() if r["quest"]["sceneId"] and not r["quest"]["sceneRu"]]
        self.assertEqual(unavailable, [31203])
        missing = self.quests[31203]["quest"]
        self.assertEqual(missing["sceneId"], 2120030)
        self.assertFalse(missing["sceneEn"])
        with self.assertRaisesRegex(ValueError, "2120030"):
            read_scene(self.assets, 31203, False)
        for quest, battle in ((3141, 3033), (3142, 3032)):
            self.assertEqual(self.quests[quest]["quest"]["sceneId"], 0)
            self.assertIn(f"#{battle}", self.quests[quest]["quest"]["en"]["finish"])

    def test_source_scene_and_languages(self):
        record = self.quests[1230]
        self.assertEqual(set(record["aliases"]), {"Глава 01 — Приказ?", "Chapter01: Orders?", "Chapter01　命令？"})
        summary = record["quest"]["ru"]
        for condition in ("#1220", "#103002", "№3"):
            self.assertIn(condition, summary["start"])
        self.assertIn("#10230", summary["finish"])
        for english, speaker, text in ((False, "Рам", "монстры"), (True, "Ram", "The monsters are ignoring us.")):
            scene = read_scene(self.assets, 1230, english)
            self.assertEqual(scene["id"], 10230)
            self.assertEqual("/Language/EN/" in scene["source"]["asset"], english)
            self.assertEqual(scene["lines"][0]["speaker"], speaker)
            self.assertIn(text, scene["lines"][0]["text"])
            self.assertEqual(len(scene["lines"]), 10)
            self.assertFalse(scene["awards"])
            self.assertEqual(scene["source"], self.assets.asset(scene["source"]["asset"], "TextAsset", decode=False))
            self.assertEqual(scene["script"].strip().splitlines()[-1].strip(",;"), "eEND")

    def test_scripted_reward_and_order_rewards(self):
        scene = read_scene(self.assets, 1100, False)
        reward, = scene["awards"]
        self.assertEqual((reward["kind"], reward["id"], reward["count"]), ("item", 99601, 1))
        commands = list(csv.reader(io.StringIO(scene["script"])))
        self.assertEqual(commands[reward["line"]-1][:3], ["DATABASE_ITEM_ADD", "99601", "1"])
        entry = self.quests[2030001]["quest"]
        self.assertIn("#170 × 10", entry["ru"]["finish"])
        self.assertEqual(entry["ru"]["reward"], self.items[100001]["name"] + " #100001 × 5")
        self.assertFalse(entry["sceneRu"])
        self.assertIn("#900001 / #901001", self.quests[3040001]["quest"]["ru"]["finish"])

    def test_skit_uses_header_and_retains_source_text(self):
        self.assertIn("Не завершён квест", self.quests[20001]["quest"]["ru"]["start"])
        for english, speaker in ((False, "Юни"), (True, "Uni")):
            skit = read_scene(self.assets, 20001, english)
            self.assertTrue(skit["source"]["asset"].endswith("/Skit/Talk/talk_01000010.csv"))
            self.assertEqual(skit["lines"][0]["speaker"], speaker)
            self.assertTrue(skit["lines"][0]["text"])
            self.assertIn("WIPE_TALK", skit["script"])

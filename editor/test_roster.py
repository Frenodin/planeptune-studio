"""Verify roster migration, validation and package contents against the indexed PC game."""
import json
import tempfile
import unittest
import zipfile
from copy import deepcopy
from pathlib import Path

from editor import build, game_assets, occupied, prepare_document, prepare_roster, read_encounter, draft, forest_encounter
from locations import find_encounter, location_choices, overview
from stand import MANAGER, SOURCE


def example(name):
    return json.loads((Path(__file__).parent / (name + ".svsproject.json")).read_text("utf-8-sig"))


class ForestRosterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = game_assets(SOURCE)
        cls.assets = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)

    def setUp(self):
        self.project = example("Нептун и Ноар")

    def test_map_object_identity_and_world_positions(self):
        for map_id, locator_count in ((102001, 87), (101001, 30)):
            scene = overview(self.assets, map_id)
            objects = scene["objects"]
            by_key = {row["key"]: row for row in objects}
            self.assertEqual(len(objects), len(by_key))
            locators = [o for o in objects if o["kind"] == "locator"]
            self.assertEqual(len(locators), locator_count)
            same_number = {o["name"]: o for o in locators if o["id"] == "1"}
            entrance, door = (same_number["MapLocator_" + kind + "_1"] for kind in ("IN", "DOOR"))
            self.assertNotEqual(entrance["key"], door["key"])
            self.assertNotEqual(entrance["z"], door["z"])
            self.assertTrue(door["asset"].endswith("/Locator/Locator.asset"))
            for entry in objects + [s["owner"] for s in scene["surfaces"]]:
                self.assertTrue((SOURCE / entry["bundle"]).is_file())
                self.assertTrue(int(entry["pathID"]))
            for actor in (o for o in objects if o["kind"] == "stock"):
                self.assertEqual(by_key[actor["parent"]]["kind"], "battle")
                self.assertEqual(actor["sourceId"], int(actor["id"]))
        battle = by_key["battle/13"]
        left, right = by_key["battle/13/1"], by_key["battle/13/2"]
        self.assertEqual((left["sourceId"], right["sourceId"]), (110, 110))
        self.assertEqual((left["x"]-battle["x"], right["x"]-battle["x"]), (3, -3))
        self.assertEqual((left["z"]-battle["z"], right["z"]-battle["z"]), (6, 6))

    def test_existing_projects(self):
        old = example("Нептун")
        restored, _ = prepare_roster(self.assets, old)
        self.assertEqual(restored["format"], 3)
        first, = restored["enemies"]
        self.assertEqual(first["stats"]["hp"], old["hp"])
        for key in ("id", "name", "x", "z", "prototype"):
            self.assertEqual(first[key], old[key])
        single = example("Ноар")
        restored, _ = prepare_roster(self.assets, single)
        self.assertEqual(restored["enemies"], [{k: v for k, v in single.items() if k not in restored}])

    def test_independent_spawn_facing_and_legacy_default(self):
        project = example("Две встречи — Слайну")
        first, second = project["encounters"]
        second["enemies"].append(dict(second["enemies"][0], id=7399, yaw=0))
        first["enemies"][0]["yaw"] = None
        second["enemies"][0]["yaw"] = 279
        restored, _ = prepare_document(self.assets, project)
        self.assertNotIn("yaw", restored["encounters"][0]["enemies"][0])
        self.assertEqual([e["yaw"] for e in restored["encounters"][1]["enemies"]], [279, 0])
        with tempfile.TemporaryDirectory() as work:
            packages = build(restored, SOURCE, Path(work), MANAGER/"gui/bin")
            with zipfile.ZipFile(packages[-1]) as archive:
                root = "payload/BepInEx/plugins/SvsEditorEncounter/Resources/encounters/"
                self.assertNotIn("yaw", json.loads(archive.read(root+str(first["battle"])+".json"))["creatures"][0]["spawn"])
                rows = json.loads(archive.read(root+str(second["battle"])+".json"))["creatures"]
                self.assertEqual([(r["id"], r["spawn"]["yaw"]) for r in rows], [(7302,279),(7399,0)])
        for value in (360, -1, 0.1, True, "90"):
            second["enemies"][0]["yaw"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                prepare_document(self.assets, project)

    def test_city_uses_each_native_formation_and_pin(self):
        rows = overview(self.assets, 107001)["objects"]
        anchor = next(o for o in rows if o.get("name")=="MapLocator_ENEMY_1")
        occupants = [o for o in rows if o.get("parent")==anchor["key"] and o["kind"]=="field"]
        self.assertEqual({e["variant"] for e in occupants}, {1,2,3,4,5})
        first = [e for e in occupants if e["variant"]==1]
        self.assertEqual([e["sourceId"] for e in first], [131]*5)
        self.assertAlmostEqual(first[0]["x"]-anchor["x"], 3, places=4)
        self.assertAlmostEqual(first[0]["z"]-anchor["z"], 4, places=4)
        self.assertEqual([e["sourceId"] for e in occupants if e["variant"]==2], [240,240,250,250])
        self.assertEqual(len({e["key"] for e in occupants}), len(occupants))

    def test_native_slots_and_invalid_members(self):
        first, second = self.project["enemies"]
        full = [dict(first, id=7601 + i) for i in range(5)]
        restored, cards = prepare_roster(self.assets, dict(self.project, enemies=full))
        self.assertEqual(restored["enemies"], full)
        self.assertEqual([card["slot"] for card in cards], [1, 2, 3, 4, 5])
        self.assertEqual(cards[0]["stock"]["enemy_id_"], 4100)
        for invalid in ([], full + [dict(first, id=7606)], [first, first], [first, dict(second, id=4100)],
                        [first, dict(second, prototype=3001)], [first, dict(second, attacks=[999999])],
                        [first, dict(second, reward=dict(second["reward"], money=-1))], [first, dict(second, x=14)]):
            with self.subTest(enemies=invalid), self.assertRaises(ValueError):
                prepare_roster(self.assets, dict(self.project, enemies=invalid))

    def test_export_reordered_sources(self):
        mob, _ = read_encounter(self.assets, forest_encounter(self.assets), kind="enemy", source_id=110)
        enemy = dict(draft(mob, 7400), prototype=111, attacks=[28], x=1, z=2)
        neptune, noire = self.project["enemies"]
        project = dict(self.project, enemies=[noire, enemy, neptune])
        untouched = deepcopy(project)
        with tempfile.TemporaryDirectory() as work:
            packages = build(project, SOURCE, Path(work), MANAGER / "gui/bin")
            with zipfile.ZipFile(packages[-1]) as archive:
                wrapped = json.loads(archive.read("payload/BepInEx/plugins/SvsEditorEncounter/Resources/creature.json"))
        self.assertEqual(project, untouched)
        self.assertEqual(set(wrapped), {"creatures"})
        self.assertEqual([c["id"] for c in wrapped["creatures"]], [7302, 7400, 7301])
        for slot, (row, exported) in enumerate(zip(project["enemies"], wrapped["creatures"], strict=True), 1):
            self.assertEqual(exported["ai"]["source"], row["prototype"])
            self.assertEqual(exported["spawn"], dict(slot=slot, map=103001, battle=1021, locator=24, x=row["x"], z=row["z"]))
            for key in ("name", "level", "stats", "attacks", "reward"):
                self.assertEqual(exported[key], row[key])
            if row["sourceKind"] == "hero":
                self.assertEqual(exported["heroSource"], row["sourceId"])
            else:
                self.assertNotIn("heroSource", exported)
                self.assertEqual(exported["prototype"], row["sourceId"])

    def test_selected_map_locator_capacity_and_export(self):
        project = example("Слайну — пост наблюдения")
        choices = location_choices(self.assets)
        self.assertTrue(any(e["map"] == 101001 and e["battle"] == 11 and e["en"] for e in choices))
        second = find_encounter(self.assets, 101001, 12)
        moved = dict(project, battle=12, locator=second["locator"])
        checked, cards = prepare_roster(self.assets, moved)
        self.assertEqual(checked, moved)
        self.assertEqual(cards[0]["slot"], 2)
        with tempfile.TemporaryDirectory() as work:
            packages = build(moved, SOURCE, Path(work), MANAGER / "gui/bin")
            with zipfile.ZipFile(packages[-1]) as archive:
                wrapped = json.loads(archive.read("payload/BepInEx/plugins/SvsEditorEncounter/Resources/creature.json"))
        row = moved["enemies"][0]
        self.assertEqual(wrapped["creatures"][0]["spawn"], dict(slot=2, map=101001, battle=12, locator=2, x=row["x"], z=row["z"]))
        for invalid in (dict(moved, map=103001), dict(moved, locator=1),
                        dict(moved, enemies=[dict(row, id=7600+i) for i in range(5)]),
                        dict(moved, enemies=[dict(row, x=9, z=9)])):
            with self.subTest(project=invalid), self.assertRaises(ValueError):
                prepare_roster(self.assets, invalid)

    def test_installed_group_reserves_all_ids(self):
        with tempfile.TemporaryDirectory() as game:
            plugin = Path(game) / "BepInEx/plugins/SvsEditorEncounter"
            resources = plugin / "Resources"
            resources.mkdir(parents=True)
            (plugin / "SvsEditorEncounter.dll").touch()
            path = resources / "creature.json"
            path.write_text('{"creatures":[{"id":7301},{"id":7302}]}', encoding="utf-8")
            self.assertEqual(occupied(Path(game)), {7301, 7302})
            path.write_text('{"id":7302}', encoding="utf-8")
            self.assertEqual(occupied(Path(game)), {7302})

    def test_authored_encounter_on_the_monitor_room_floor(self):
        project = example("Слайну — пост наблюдения")
        center = {"x":0, "y":0, "z":6.34}
        project.update(format=4, battle=1600000, locator=700000, custom=dict(center=center, radius=12))
        first = dict(project["enemies"][0], x=1.91, z=-.8)
        project["enemies"] = [dict(first, id=7601+i, x=.1*i, z=0) for i in range(6)]
        checked, cards = prepare_roster(self.assets, project)
        self.assertEqual(checked, project)
        self.assertEqual([card["slot"] for card in cards], list(range(6)))
        self.assertFalse(cards[0]["stockRows"])
        with tempfile.TemporaryDirectory() as work:
            packages = build(project, SOURCE, Path(work), MANAGER / "gui/bin")
            with zipfile.ZipFile(packages[-1]) as archive:
                definition = json.loads(archive.read("payload/BepInEx/plugins/SvsEditorEncounter/Resources/creature.json"))
            self.assertEqual(definition["encounter"]["center"], center)
            self.assertIsInstance(definition["encounter"]["bgm"], int)
            self.assertEqual([row["spawn"]["slot"] for row in definition["creatures"]], list(range(6)))
        for invalid in (dict(project, battle=11), dict(project, locator=1),
                        dict(project, custom=dict(center=dict(center,y=100), radius=12)),
                        dict(project, custom=dict(center=dict(center,x=1e7), radius=12)),
                        dict(project, custom=dict(center=center, radius=0)),
                        dict(project, enemies=project["enemies"]+[first])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                prepare_roster(self.assets, invalid)

    def test_story_event_conditions(self):
        events = self.assets.story_events
        self.assertEqual(len(events), 300)
        self.assertEqual((events[1150]["sceneId"], events[1150]["name"], events[1150]["en"]),
                         (10150, "Глава 01 — Анри на связи", "Chapter01: Operator Anri"))
        project = example("Две встречи — Слайну")
        for area, state in zip(project["encounters"], ("incomplete", "completed"), strict=True):
            area["custom"]["condition"] = dict(questId=1150, state=state)
        self.assertEqual(prepare_document(self.assets, project)[0], project)
        with tempfile.TemporaryDirectory() as work:
            packages = build(project, SOURCE, Path(work), MANAGER/"gui/bin")
            with zipfile.ZipFile(packages[-1]) as archive:
                root = "payload/BepInEx/plugins/SvsEditorEncounter/Resources/encounters/"
                for area in project["encounters"]:
                    data = json.loads(archive.read(root+str(area["battle"])+".json"))
                    self.assertEqual(data["encounter"]["condition"], area["custom"]["condition"])
        single = example("Своя встреча — Слайну на посту наблюдения")
        self.assertEqual(prepare_roster(self.assets, single)[0], single)
        for rule in (None, {}, dict(state="anything", questId=1150), dict(state="completed", questId=True),
                     dict(state="completed", questId="1150"), dict(state="completed", questId=999999),
                     dict(state="completed", questId=1150, sceneId=10150)):
            single["custom"]["condition"] = rule
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                prepare_roster(self.assets, single)
        stock = example("Нептун и Ноар")
        stock["condition"] = dict(questId=1150, state="completed")
        with self.assertRaises(ValueError):
            prepare_roster(self.assets, stock)

    def test_collection_roundtrip_and_package(self):
        project = example("Две встречи — Слайну")
        restored, cards = prepare_document(self.assets, json.loads(json.dumps(project)))
        self.assertEqual(restored, project)
        self.assertEqual([len(c) for c in cards], [1, 1])
        self.assertEqual([g["map"] for g in restored["encounters"]], [102001, 101001])
        root = "payload/BepInEx/plugins/SvsEditorEncounter/Resources/"
        with tempfile.TemporaryDirectory() as work:
            packages = build(restored, SOURCE, Path(work), MANAGER / "gui/bin")
            with zipfile.ZipFile(packages[-1]) as archive:
                index = json.loads(archive.read(root + "encounters.json"))["battles"]
                self.assertEqual(index, [g["battle"] for g in project["encounters"]])
                for g in project["encounters"]:
                    data = json.loads(archive.read(root + f"encounters/{g['battle']}.json"))
                    self.assertEqual(len(data["creatures"]), 1)
                    enemy, = g["enemies"]
                    copy, = data["creatures"]
                    self.assertEqual((copy["id"], copy["prototype"], copy["hp"], copy["level"]), (enemy["id"], 110, 288, 1))
                    self.assertEqual(copy["ai"]["source"], 110)
                    self.assertEqual(copy["spawn"], dict(slot=0, map=g["map"], battle=g["battle"], locator=g["locator"], x=enemy["x"], z=enemy["z"]))
                    self.assertEqual(data["encounter"]["center"], g["custom"]["center"])
                    self.assertEqual(data["encounter"]["radius"], g["custom"]["radius"])
                    self.assertNotIn("condition", data["encounter"])
                    for field in ("attacks","reward","stats"): self.assertEqual(copy[field], enemy[field])
                archive.extractall(work)
            self.assertEqual(occupied(Path(work)/"payload"), {7301, 7302})

    def test_collection_conflicts_and_independent_changes(self):
        project = example("Две встречи — Слайну")
        first, second = project["encounters"]
        second["enemies"][0].update(prototype=111, attacks=[28])
        second["enemies"][0]["reward"]["money"] += 1
        self.assertEqual(prepare_document(self.assets, project)[0], project)
        for invalid in (dict(second, battle=first["battle"]), dict(first, enemies=second["enemies"], battle=second["battle"]),
                        dict(second, enemies=[dict(second["enemies"][0], id=first["enemies"][0]["id"])])):
            with self.subTest(encounter=invalid), self.assertRaises(ValueError):
                prepare_document(self.assets, dict(project, encounters=[first,invalid]))
        same_map = dict(first, battle=second["battle"], locator=second["locator"], enemies=second["enemies"])
        self.assertEqual(len(prepare_document(self.assets, dict(project, encounters=[first,same_map]))[1]), 2)


if __name__ == "__main__":
    unittest.main()

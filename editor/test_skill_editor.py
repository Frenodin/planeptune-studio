import json
import tempfile
import unittest
from pathlib import Path

from catalog import game_assets, sha
from skill_editor import add_skills, checked_values, export_skills, native_values, save_skill, skill_rows, snapshot
from skill_unlocks import UnlockTable
from stand import SOURCE


class SkillEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = game_assets(SOURCE)
        cls.assets = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)

    def test_project_merges_independent_skills_and_detects_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "skills.json"
            for number, edits in ((1011, {"skill_power_": 115}), (1051, {"skill_power_": 520})):
                self.assertEqual(snapshot(self.assets, path, number)["edits"], {})
                save_skill(self.assets, path, number, dict(expected={}, edits=edits))
            with self.assertRaises(ValueError):
                save_skill(self.assets, path, 1011, dict(expected={}, edits={"skill_power_": 130}))
            save_skill(self.assets, path, 1051, dict(expected={"skill_power_": 520}, edits={"skill_power_": 500}))
            self.assertEqual(json.loads(path.read_text())["skills"], {"1011": {"skill_power_": 115}})

    def test_invalid_values_and_status_slot(self):
        rows = skill_rows(self.assets)
        states = {r["id_"] for r in self.assets.rows("DbUnusual")[1]}
        for field, value in (("hit_count_", 0), ("cost_", -1), ("skill_power_", 2**32), ("skill_power_", 2.5),
                             ("unusual_id_[0]", 8000), ("skill_effect_", 9), ("scope_", float("nan")), ("id_", 1)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                checked_values(rows[1011], {field: value}, states)
        self.assertEqual(checked_values(rows[1044], {"unusual_id_[1]": 4}, states), {"unusual_id_[1]": 4})

    def test_entire_skill_table_and_unlocks(self):
        catalog = {"records": []}
        add_skills(self.assets, catalog)
        rows = skill_rows(self.assets)
        states = {c["id"] for c in catalog["skillChoices"]["status"]}
        self.assertEqual(len(catalog["records"]), len(rows))
        unlocks = {u["id_"]: u for u in self.assets.rows("DbUnlock")[1] if u["type_"] == 0}
        linked = set()
        for record in catalog["records"]:
            number, info = record["id"], record["skill"]
            self.assertTrue(record["name"] and record["en"] and record["aliases"])
            self.assertEqual(record["kind"] == "exe", rows[number]["skill_type_"] == 4)
            self.assertEqual(checked_values(rows[number], native_values(rows[number]), states), {})
            for u in info["nativeUnlocks"]:
                raw = unlocks[u["id"]]
                self.assertEqual((number, u["hero"], u["level"]), (raw["data_id_"], raw["key_chara_id_"], raw["key_level_"]))
                linked.add(u["id"])
        self.assertEqual(linked, unlocks.keys())

    def test_assignment_limits_legacy_projects_and_conflicts(self):
        table, skills = UnlockTable(self.assets), skill_rows(self.assets)
        stock = table.grants(skills[2011], {})
        self.assertEqual(stock, [dict(id=2004, hero=2, level=1)])
        self.assertEqual(table.checked(skills[2011], {"1":0, "2":1}), {})
        for change in ({"1":100},{"1":-2},{"1":False},{"01":1},{"11":1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                table.checked(skills[2011], change)
        with self.assertRaises(ValueError):
            table.checked(skills[70001], {"1":1})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "skills.json"
            from stand import BUILD
            path.write_text(json.dumps(dict(format=1, build=BUILD, skills={"1011":{"skill_power_":115}})), "utf-8")
            empty = snapshot(self.assets, path, 2011)
            self.assertEqual((empty["unlocks"],empty["assignments"]), (stock,{}))
            delta = {"1":31, "2":9}
            result = save_skill(self.assets,path,2011,dict(expected={},edits={},expectedAssignments={},assignments=delta))
            self.assertEqual(result["unlocks"], [dict(hero=1,id=1020111,level=31),dict(hero=2,id=2004,level=9)])
            with self.assertRaises(ValueError):
                save_skill(self.assets,path,2011,dict(expected={},edits={},expectedAssignments={},assignments={"1":32}))
            save_skill(self.assets,path,2011,dict(expected={},edits={"cost_":7}))
            self.assertEqual(snapshot(self.assets,path,2011)["assignments"],delta)
            removed = save_skill(self.assets,path,2011,dict(expected={"cost_":7},edits={},expectedAssignments=delta,assignments={"2":0}))
            self.assertEqual(removed["unlocks"], [])
            tree = {"datas_":self.assets.rows("DbUnlock")[1].copy()}
            table.apply(tree,skills,{"2011":{"2":0}})
            old = next(r for r in tree["datas_"] if r["id_"]==2004)
            self.assertEqual((old["data_id_"],old["key_chara_id_"],old["key_level_"]), (2011,2,max(table.levels[2])+1))
            reset = save_skill(self.assets,path,2011,dict(expected={},edits={},expectedAssignments={"2":0},assignments={}))
            self.assertEqual((reset["unlocks"],reset["total"]), (stock,1))
            self.assertEqual(json.loads(path.read_text())["skills"], {"1011":{"skill_power_":115}})

    def test_combined_skill_and_unlock_bundle_preserves_all_other_rows(self):
        import UnityPy
        assets = self.assets
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "skills.json"
            for number, level, edits in ((2011,31,{"skill_power_":127}), (2051,32,{})):
                save_skill(assets,path,number,dict(expected={},edits=edits,expectedAssignments={},assignments={"1":level}))
            result = export_skills(assets,path)
            self.assertEqual(result["total"], 2)
            self.assertTrue(result["adapter"])
            plugin = Path(result["path"])/"BepInEx/plugins/StudioSkillAssignments"
            bindings = json.loads((plugin/"assignments.json").read_bytes())
            self.assertEqual(bindings, [dict(hero=1,skill=2011,unlock=1020111,exe=False,originals=[1011]),
                                        dict(hero=1,skill=2051,unlock=1020511,exe=True,originals=[1051])])
            self.assertTrue((plugin/"StudioSkillAssignments.dll").is_file())
            bundle, = UnityPy.load((Path(result["path"]) / result["bundle"]).read_bytes()).files.values()
            source, native = assets.rows("DbUnlock")
            objects = list(bundle.files.values())[source["member"]].objects
            exported = objects[int(source["pathID"])].read_typetree()["datas_"]
            original_ids = {r["id_"] for r in native}
            self.assertEqual([r for r in exported if r["id_"] in original_ids], native)
            self.assertEqual([(r["id_"],r["key_chara_id_"],r["key_level_"],r["data_id_"]) for r in exported if r["id_"] not in original_ids],
                             [(1020111,1,31,2011),(1020511,1,32,2051)])
            skills = objects[int(assets.rows("DbSkill")[0]["pathID"])].read_typetree()["datas_"]
            self.assertEqual(next(r for r in skills if r["id_"]==2011)["skill_power_"],127)

    def test_exe_status_and_fractional_radius_in_export(self):
        import UnityPy
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "skills.json"
            changes = {"unusual_id_[3]": 5, "scope_": 1.125, "attribute_power_": -3}
            save_skill(self.assets, path, 1051, dict(expected={}, edits=changes))
            result = export_skills(self.assets, path)
            source, _ = self.assets.rows("DbSkill")
            outer, = UnityPy.load((Path(result["path"]) / result["bundle"]).read_bytes()).files.values()
            obj = list(outer.files.values())[source["member"]].objects[int(source["pathID"])]
            row = next(r for r in obj.read_typetree()["datas_"] if r["id_"] == 1051)
            self.assertEqual((row["skill_type_"], row["scope_"], row["attribute_power_"]), (4, 1.125, -3))
            self.assertEqual(row["unusual_id_"], [0, 0, 0, 5, 0, 0, 0, 0, 0, 0])

    def test_export_changes_only_the_selected_game_row(self):
        import UnityPy
        assets = self.assets
        source, obj = assets.asset("DbSkill.asset", "MonoBehaviour")
        original = obj.read_typetree()
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "skills.json"
            save_skill(assets, project, 1011, dict(expected={}, edits={"skill_power_": 115}))
            result = export_skills(assets, project)
            outer, = UnityPy.load((Path(result["path"]) / result["bundle"]).read_bytes()).files.values()
            member = list(outer.files.values())[source["member"]]
            pid = int(source["pathID"])
            exported = member.objects[pid].read_typetree()
            self.assertEqual([r["id_"] for r in exported["datas_"] if r["id_"] == 1011], [1011])
            row = next(r for r in exported["datas_"] if r["id_"] == 1011)
            self.assertEqual(row["skill_power_"], 115)
            row["skill_power_"] = 100
            self.assertEqual(exported, original)
            self.assertEqual(member.objects.keys(), obj.assets_file.objects.keys())
            self.assertTrue(all(o.get_raw_data() == member.objects[k].get_raw_data()
                                for k, o in obj.assets_file.objects.items() if k != pid))
            self.assertEqual(sha(SOURCE / source["bundle"]), source["sha256"])

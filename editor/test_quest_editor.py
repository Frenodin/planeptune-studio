import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from catalog import game_assets, sha
from dialogue_editor import load_scene
from quest_catalog import TABLES, add_quests, find_quest, quest_scene_source
from quest_editor import document, export_quests, project_file, save_quest, snapshot
from stand import SOURCE


TARGET = "event_.occur_.require_[0].target_"
SCENE = "event_.event_id_"


def verify_previous_quest(assets, filename):
    """Reopen the exported Unity file and independently compare every native object and quest row."""
    import UnityPy
    src, stock = assets.asset("DbQuestMain.asset", "MonoBehaviour")
    bundle, = UnityPy.load(filename.read_bytes()).files.values()
    before_members = stock.assets_file.parent.files
    if before_members.keys() != bundle.files.keys():
        raise ValueError("Bundle member names differ")
    expected = stock.read_typetree()
    row_index, = (i for i, row in enumerate(expected["datas_"]) if row["id_"] == 1230)
    row = expected["datas_"][row_index]
    original_rule = row["event_"]["occur_"]["require_"][0].copy()
    if (original_rule != dict(type_=5,func_=1,target_=1220,data_=1) or row["event_"]["event_id_"] != 10230 or
            row["event_"]["locate_"] != dict(timing_=1,data_=[103002,3])):
        raise ValueError("Unexpected native quest source")
    row["event_"]["occur_"]["require_"][0]["target_"] = 1210
    unchanged_objects = 0
    byte_changes = None
    for member_index, (name, before) in enumerate(before_members.items()):
        after = bundle.files[name]
        if not hasattr(before, "objects"):
            if before.bytes != after.bytes:
                raise ValueError("An external resource changed")
            continue
        if before.objects.keys() != after.objects.keys():
            raise ValueError("Serialized object identities differ")
        for pid, original in before.objects.items():
            obj = after.objects[pid]
            old_bytes, new_bytes = original.get_raw_data(), obj.get_raw_data()
            if member_index == src["member"] and pid == int(src["pathID"]):
                if obj.read_typetree() != expected or old_bytes == new_bytes:
                    raise ValueError("Expected exactly one changed field in DbQuestMain")
                if len(old_bytes) == len(new_bytes):
                    byte_changes = sum(a != b for a,b in zip(old_bytes,new_bytes))
            else:
                if old_bytes != new_bytes:
                    raise ValueError(f"Unrelated Unity object changed: {name} / {pid}")
                unchanged_objects += 1
    if sha(assets.game / src["bundle"]) != src["sha256"]:
        raise ValueError("The installed source bundle changed")
    return dict(quest=1230, table="DbQuestMain", rowIndex=row_index, mainQuestRows=len(expected["datas_"]),
                questRows=sum(len(assets.rows(t)[1]) for t in TABLES), pathID=src["pathID"], field=TARGET,
                nativeRule=original_rule, exportedRule=row["event_"]["occur_"]["require_"][0],
                startMap=103002, startLocator=3, completionScene=10230, changedFields=1,
                changedObjectBytes=byte_changes, unchangedOtherObjects=unchanged_objects,
                sourceBundle=str(assets.game / src["bundle"]), bundle=str(filename),
                sourceSHA256=src["sha256"], exportedSHA256=sha(filename))


class QuestEditingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = game_assets(SOURCE)
        cls.assets = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"quests.json"
        self.stock = snapshot(self.assets,self.path,1230)

    def request(self, number, view, sections):
        source, _ = find_quest(self.assets,number)
        changes = {}
        for key, fields in sections.items():
            grp = next(g for g in view["groups"] if g["key"] == key)
            saved = {f["key"]:f["value"] for f in grp["fields"]}
            changes[key] = dict(expected=saved, values={**saved, **fields})
        return dict(source={k:source[k] for k in ("asset","pathID","sha256")}, changes=changes)

    def save(self, number, view, sections):
        return save_quest(self.assets,self.path,number,self.request(number,view,sections))

    def test_native_previous_quest_changes_only_one_field(self):
        saved = self.save(1230,self.stock,{"require1":{TARGET:1210}})
        self.assertIn("Вспышка Базур!", saved["detail"]["ru"]["start"])
        self.assertIn("Trendi Outbreak!", saved["detail"]["en"]["start"])
        self.assertEqual(saved, snapshot(self.assets,self.path,1230))
        self.assertEqual(document(self.path)["quests"]["1230"]["fields"], {TARGET:1210})
        result = export_quests(self.assets,self.path)
        file, = result["bundles"]
        report = verify_previous_quest(self.assets,Path(result["path"]) / file)
        self.assertEqual((report["mainQuestRows"],report["questRows"],report["rowIndex"]), (302,497,37))
        projected = dict(records=[])
        add_quests(self.assets,projected,self.path)
        row, = (r for r in projected["records"] if r["id"]==1230)
        self.assertEqual(row["quest"]["ru"],saved["detail"]["ru"])

    def test_completion_updates_linked_scene_and_exports_several_tables(self):
        data = self.save(1230,self.stock,{"scene":{SCENE:10220}})
        self.assertEqual(data["detail"]["en"]["finish"],"Complete scene #10220")
        with patch.dict(os.environ,SVS_EDITOR_QUEST_PROJECT=str(self.path)):
            self.assertEqual(load_scene(self.assets,self.path.parent/"lines.json",1230,False)["id"],10220)
            self.assertEqual(quest_scene_source(self.assets,1230,True,project_file())[0],10220)
        order = snapshot(self.assets,self.path,2030001)
        self.save(2030001,order,{"goal":{"target_.target_count_":11}, "end":{"end_timing_require_.data_":0}})
        sub = snapshot(self.assets,self.path,91000001)
        self.save(91000001,sub,{"require1":{"event_.occur_.require_[0].type_":5,TARGET:1210,
                                          "event_.occur_.require_[0].func_":1,"event_.occur_.require_[0].data_":1}})
        skit = snapshot(self.assets,self.path,20001)
        self.save(20001,skit,{"scene":{SCENE:0}})
        pack = export_quests(self.assets,self.path)
        self.assertEqual((pack["total"],len(pack["bundles"])), (4,1))
        import UnityPy
        bundle, = UnityPy.load((Path(pack["path"])/pack["bundles"][0]).read_bytes()).files.values()
        members = list(bundle.files.values())
        for number in (1230,2030001,91000001,20001):
            source, _ = find_quest(self.assets,number)
            tree = members[source["member"]].objects[int(source["pathID"])].read_typetree()
            row, = (r for r in tree["datas_"] if r["id_"]==number)
            if number==2030001:
                self.assertEqual((row["target_"]["target_count_"],row["end_timing_require_"]["data_"]), (11,0))
            elif number==91000001:
                self.assertEqual(row["event_"]["occur_"]["require_"][0]["target_"],1210)
            else:
                self.assertEqual(row["event_"]["event_id_"], 10220 if number==1230 else 0)

    def test_guard_invalid_references_and_preserve_unmodified_native_exceptions(self):
        unknown_map = max(row["id_"] for row in self.assets.rows("DbDungeon")[1]) + 1
        for group,field,value in (("require1",TARGET,1230),("require1",TARGET,987654321),("require1",TARGET,True),
                ("require1",TARGET,2**32),("scene",SCENE,111111112),("trigger","event_.locate_.data_[0]",unknown_map),
                ("require1","event_.occur_.require_[0].func_",7),("require1","event_.occur_.require_[0].data_",2**63)):
            with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                self.save(1230,self.stock,{group:{field:value}})
        self.assertFalse(self.path.exists())
        # This native request has an out-of-catalog expiry reference. Editing its objective must preserve it.
        original = snapshot(self.assets,self.path,2041001)
        self.save(2041001,original,{"point1":{"target_.target_one_[0].locate_":7}})
        after = json.loads(snapshot(self.assets,self.path,2041001)["detail"]["data"])
        self.assertEqual(after["end_timing_require_"]["target_"],2041002)
        doc=document(self.path)
        doc["quests"]["2041001"]["sha256"]="0"*64
        self.path.write_text(json.dumps(doc),encoding="utf-8")
        with self.assertRaises(ValueError):
            export_quests(self.assets,self.path)
        self.assertFalse((self.path.parent/"Экспорт").exists())

    def test_atomic_group_conflicts_and_reset(self):
        first = self.save(1230,self.stock,{"require1":{TARGET:1210}})
        self.save(1230,self.stock,{"require1":{TARGET:1210}})
        self.save(1230,self.stock,{"scene":{SCENE:10220}})
        before=self.path.read_bytes()
        with self.assertRaises(ValueError):
            self.save(1230,self.stock,{"trigger":{"event_.locate_.data_[1]":4},"require1":{TARGET:1200}})
        self.assertEqual(self.path.read_bytes(),before)
        invalid=self.request(1230,first,{"require1":{TARGET:1220}})
        invalid["source"]["pathID"]="1"
        with self.assertRaises(ValueError):
            save_quest(self.assets,self.path,1230,invalid)
        self.assertEqual(self.path.read_bytes(),before)
        latest=snapshot(self.assets,self.path,1230)
        cleared=self.save(1230,latest,{"require1":{TARGET:1220},"scene":{SCENE:10230}})
        self.assertEqual(cleared["total"],0)
        self.assertEqual(cleared["detail"],self.stock["detail"])
        with self.assertRaises(ValueError):
            export_quests(self.assets,self.path)

    def test_native_battle_trigger_targets_actor_and_request_uses_english_item_names(self):
        skit = snapshot(self.assets,self.path,30001)
        data = self.save(30001,skit,{"trigger":{"event_.locate_.data_[0]":110}})
        self.assertIn("Dogoo #110",data["detail"]["en"]["start"])
        order = snapshot(self.assets,self.path,2010001)
        self.assertIn("Healing Grass #100001",order["detail"]["en"]["finish"])

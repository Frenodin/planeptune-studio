import io
import json
import tempfile
import unittest
from pathlib import Path

from catalog import game_assets, sha
from dialogue_editor import document, export_dialogues, load_scene, save_scene
from quest_catalog import scene_data
from stand import SOURCE


RAM_TEXT = "Эй, чего это все монстры\nидут мимо, будто нас тут нет?"


def check_ram_bundle(assets, filename, expected=RAM_TEXT, pause=False):
    """Compare the exported TextAsset with the installed one independently of the editor's renderer."""
    import UnityPy
    asset = "Assets/Project/AppData/Game/Event/Scenario/scenario_00010230.csv"
    source, obj = assets.asset(asset, "TextAsset")
    raw = obj.read().m_Script
    bundle, = UnityPy.load(filename.read_bytes()).files.values()
    member = list(bundle.files.values())[source["member"]]
    changed = member.objects[int(source["pathID"])].read()
    before = list(io.StringIO(raw, newline=""))
    after = list(io.StringIO(changed.m_Script, newline=""))
    target = 14 if pause else 12
    insert = ["eWAIT_TIME,0.5,\r\n", "eRUN,\r\n"] if pause else []
    if after[:12] != before[:12] or after[12:target] != insert or after[target+1:] != before[13:]:
        raise ValueError("Unrelated script content changed or the pause is not immediately before Ram")
    original, edited = before[12].split(","), after[target].split(",")
    if (original[:5] != ["eTALK_SET_ALL", "800", "0", "000010230080001", "Рам"] or
            original[:8] != edited[:8] or original[9:] != edited[9:] or
            edited[8] != expected.replace(",", "，").replace("\n", "\\n")):
        raise ValueError("The exported edit must change only Ram's Russian message")
    if (set(member.objects) != set(obj.assets_file.objects) or changed.m_Name != obj.read().m_Name or
            any(entry.get_raw_data() != member.objects[pid].get_raw_data() for pid, entry in obj.assets_file.objects.items()
                if pid != obj.path_id)):
        raise ValueError("The export changed a different Unity object")
    if sha(assets.game / source["bundle"]) != source["sha256"]:
        raise ValueError("The installed source bundle changed")
    return dict(scene=10230, quest=1230, row=target+1, sourceRow=13, column=8, voiceID=edited[3], speaker=edited[4],
                scriptRows=len(after), dialogueLines=sum(row.startswith("eTALK_SET_ALL,") for row in after),
                insertedCommands=[cmd.rstrip("\r\n") for cmd in insert], changedCells=int(original[8]!=edited[8]),
                sameOtherObjects=True, text=expected, sourceSHA256=source["sha256"],
                exportedSHA256=sha(filename), bundle=str(filename))


class DialogueEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = game_assets(SOURCE)
        cls.assets = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name) / "dialogues.json"
        self.ram = load_scene(self.assets, self.project, 1230, False)

    def save(self, data, changes, quest=1230, english=False):
        request = dict(asset=data["source"]["asset"], sha256=data["source"]["sha256"],
                       changes={str(line["line"]): dict(expected=line["text"], text=value) for line, value in changes})
        return save_scene(self.assets, self.project, quest, english, request)

    def save_block(self, data, block, text, english=False, extra=None):
        request = dict(asset=data["source"]["asset"], sha256=data["source"]["sha256"],
                       commands={str(block["anchor"]): dict(expected=block["text"], text=text)})
        if extra:
            request.update(extra)
        return save_scene(self.assets, self.project, 1230, english, request)

    def test_existing_dialogue_project_with_a_pause_exports_both_edits(self):
        first = self.ram["lines"][0]
        self.save(self.ram, [(first, RAM_TEXT)])
        self.assertEqual(document(self.project)["format"], 1)
        block = self.ram["blocks"][0]
        self.assertEqual(block["anchor"], first["line"])
        text = block["text"] + "\r\neWAIT_TIME,0.5,\r\neRUN,"
        self.save_block(self.ram, block, text)
        self.save_block(self.ram, block, text)  # Retry after losing a save response.
        reopened = load_scene(self.assets, self.project, 1230, False)
        self.assertEqual(document(self.project)["format"], 2)
        self.assertEqual((reopened["total"], reopened["lines"][0]["scriptLine"], reopened["lines"][0]["text"]), (2, 15, RAM_TEXT))
        revised = self.save(reopened, [(reopened["lines"][1], "П-почему?")])
        self.assertEqual(revised["lines"][1]["scriptLine"], self.ram["lines"][1]["line"]+2)
        self.save(revised, [(revised["lines"][1], revised["lines"][1]["original"])])
        pack = export_dialogues(self.assets, self.project)
        report = check_ram_bundle(self.assets, Path(pack["path"])/pack["bundles"][0], pause=True)
        self.assertEqual((report["scriptRows"], report["row"], report["dialogueLines"]), (74, 15, 10))
        self.assertEqual(load_scene(self.assets, self.project, 1230, True)["lines"][0]["scriptLine"], 13)

    def test_command_edits_merge_and_validate_atomically(self):
        first, second = self.ram["blocks"][:2]
        music = first["text"].replace("eSOUND_BGM_PLAY,43,", "eSOUND_BGM_PLAY,42,")
        self.save_block(self.ram, first, music)
        reward = second["text"] + "\nDATABASE_ITEM_ADD,99601,1,0,"
        changed = self.save_block(self.ram, second, reward)
        award, = changed["awards"]
        self.assertEqual(changed["script"].splitlines()[award["line"]-1], "DATABASE_ITEM_ADD,99601,1,0,")
        before = self.project.read_bytes()
        for invalid in ("eWAIT_TIME,-1,", "eWAIT_TIME,inf,", "eWAIT_TIME,0,5,", "eUNKNOWN,", "eEND,", "eTALK_SET_ALL,"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.save_block(changed, changed["blocks"][0], music+"\n"+invalid,
                                extra={"changes": {"13": dict(expected=self.ram["lines"][0]["original"], text="Черновик")}})
            self.assertEqual(self.project.read_bytes(), before)
        with self.assertRaises(ValueError):
            self.save_block(self.ram, first, first["text"]+"\neRUN,")
        self.assertEqual(self.project.read_bytes(), before)
        self.save_block(changed, changed["blocks"][0], first["original"])
        reset = self.save_block(changed, changed["blocks"][1], second["original"])
        self.assertEqual(reset["script"], self.ram["script"])
        self.assertFalse(document(self.project)["scenes"])

    def test_command_only_english_export_and_native_line_endings(self):
        import UnityPy
        data = load_scene(self.assets, self.project, 1230, True)
        block = data["blocks"][0]
        self.save_block(data, block, block["text"]+"\neWAIT_TIME;0.5;\neRUN;", english=True)
        pack = export_dialogues(self.assets, self.project)
        src = data["source"]
        self.assertEqual(pack["bundles"], [src["bundle"]])
        native = self.assets.asset(src["asset"], "TextAsset")[1].read().m_Script
        imported, = UnityPy.load((Path(pack["path"])/src["bundle"]).read_bytes()).files.values()
        script = list(imported.files.values())[src["member"]].objects[int(src["pathID"])].read().m_Script
        anchor = "eTALK_SET_ALL;800;0;000010230080001;"
        self.assertEqual(script, native.replace(anchor, "eWAIT_TIME;0.5;\r\neRUN;\r\n"+anchor))
        self.assertEqual(load_scene(self.assets,self.project,1230,False)["script"], self.ram["script"])
        mixed = "\ufeffeSTART,\r\neSOUND_BGM_PLAY,43,\neRUN,\r\neEND,"
        updated = scene_data(mixed, False, commands={"4": "eSOUND_BGM_PLAY,43,\neWAIT_TIME,0.5,\neRUN,"})
        self.assertEqual(updated["script"], "eSTART,\r\neSOUND_BGM_PLAY,43,\neWAIT_TIME,0.5,\r\neRUN,\r\neEND,")
        skit = load_scene(self.assets,self.project,20001,False)
        self.assertEqual(skit["blocks"], [])
        with self.assertRaises(ValueError):
            scene_data(skit["script"],False,commands={"2":"eRUN,"})

    def test_native_export_changes_one_cell_and_survives_reopen(self):
        self.save(self.ram, [(self.ram["lines"][0], RAM_TEXT.replace("\n", "\r\n"))])
        reopened = load_scene(self.assets, self.project, 1230, False)
        self.assertEqual((reopened["total"], reopened["lines"][0]["text"]), (1, RAM_TEXT))
        result = export_dialogues(self.assets, self.project)
        relative, = result["bundles"]
        report = check_ram_bundle(self.assets, Path(result["path"]) / relative)
        self.assertEqual((report["scriptRows"], report["dialogueLines"]), (72, 10))
        self.assertNotEqual(report["exportedSHA256"], report["sourceSHA256"])

    def test_stale_windows_merge_distinct_rows_and_reject_a_conflicting_batch(self):
        first, second = self.ram["lines"][:2]
        self.save(self.ram, [(first, RAM_TEXT)])
        self.save(self.ram, [(second, "Почему?")])
        self.save(self.ram, [(first, RAM_TEXT)])  # Retrying the same save is safe.
        original_bytes = self.project.read_bytes()
        with self.assertRaises(ValueError):
            self.save(self.ram, [(self.ram["lines"][2], "Другая строка"), (first, "Устаревшая правка")])
        self.assertEqual(self.project.read_bytes(), original_bytes)
        updated = load_scene(self.assets, self.project, 1230, False)
        self.save(updated, [(updated["lines"][0], first["original"])])
        self.assertEqual(document(self.project)["scenes"][self.ram["source"]["asset"]]["lines"], {str(second["line"]): "Почему?"})

    def test_language_and_skit_exports_are_isolated(self):
        self.save(self.ram, [(self.ram["lines"][0], RAM_TEXT)])
        en = load_scene(self.assets, self.project, 1230, True)
        self.assertEqual(en["lines"][0]["text"], "Huh?\nThe monsters are ignoring us.")
        changed = self.save(en, [(en["lines"][0], 'Huh? "Monsters"; there they go.')], english=True)
        self.assertIn('Huh? "Monsters"； there they go.', changed["script"])
        skit = load_scene(self.assets, self.project, 20001, True)
        self.save(skit, [(skit["lines"][0], "Over here.\nCome on!")], quest=20001, english=True)
        result = export_dialogues(self.assets, self.project)
        self.assertEqual((result["total"], len(result["bundles"])), (3, 3))
        self.assertEqual(load_scene(self.assets, self.project, 20001, True)["lines"][0]["text"], "Over here.\nCome on!")

    def test_literal_quotes_and_control_markers(self):
        raw = '\ufeffeSTART;\r\neTALK_SET_ALL;1;2;0001;JP;EN;C;S;K;jp;"Hello;-;-;-;;\r\neEND;\r\n'
        scene = scene_data(raw, True, {"2": '"Hi,"'})
        self.assertEqual(scene["lines"][0]["original"], '"Hello')
        self.assertEqual(scene["script"], raw.removeprefix("\ufeff").replace('"Hello;', '"Hi,";'))
        tagged = raw.replace('"Hello;', '<b>{0}</b> #NAME;')
        with self.assertRaises(ValueError):
            scene_data(tagged, True, {"2": "Lost markers"})
        with self.assertRaises(ValueError):
            scene_data(raw, True, {"3": "eEND cannot be edited"})

    def test_wrong_source_cannot_export_partial_package(self):
        self.save(self.ram, [(self.ram["lines"][0], RAM_TEXT)])
        doc = document(self.project)
        doc["scenes"][self.ram["source"]["asset"]]["sha256"] = "0"*64
        self.project.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(ValueError):
            export_dialogues(self.assets, self.project)
        self.assertEqual(list((self.project.parent / "Экспорт").iterdir()), [])

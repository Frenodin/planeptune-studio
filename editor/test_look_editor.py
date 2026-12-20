"""Use SVS_LOOK_GAME for build 11797782 and SVS_TEST_RUNTIME for the staged Studio directory."""
from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest

import look_editor as look
import workspace as ws
import project_versions
from catalog import game_assets


def studio_template():
    root = os.environ.get("SVS_TEST_RUNTIME")
    editor = Path(root) / "Tools/ModManager/editor" if root else Path(__file__).parent
    return editor / "Rebirth/studio_template.bundle"


class LookTests(unittest.TestCase):
    def test_transition(self):
        cue = dict(ms=400, count=24, shape="none", color="89FFab",
                   keys=[[1, 0, -180, 40, 0, -720], [99, 65, 180, 180, 230, 720]])
        for shape in ("none", "petals", "nova", "halo"):
            look.check_transition(dict(cue, shape=shape))
        for invalid in (None, {}, dict(cue, count=True), dict(cue, ms=3001),
                        dict(cue, keys=[]), dict(cue, keys=cue["keys"][::-1]),
                        dict(cue, shape="file"), dict(cue, shader="x"), dict(cue, color="invalid")):
            with self.assertRaises(ValueError):
                look.check_transition(invalid)
        for column, value in enumerate((100, 66, -181, 39, 231, 721)):
            invalid = deepcopy(cue)
            invalid["keys"][1][column] = value
            with self.assertRaises(ValueError):
                look.check_transition(invalid)

    def test_head_limits(self):
        from look_head import validate
        hair = dict(mode="style", slot="hair", front=.75, back=1.30, tint="")
        face = dict(mode="style", slot="face", tint="00E5AF", symbol="star", ink="FFE900")
        for edit in (hair, face, dict(hair, front=1.15, back=.5), dict(face, symbol="none")):
            validate(edit)
        for edit in (dict(hair, back=True), dict(hair, front=float("nan")), dict(hair, back=1.301),
                     dict(face, ink="#FF2200"), dict(face, symbol="unknown"), dict(face, socket="LOC_T01")):
            with self.assertRaises(ValueError):
                validate(edit)

    @unittest.skipUnless(os.environ.get("SVS_LOOK_GAME"), "SVS_LOOK_GAME")
    def test_head_anchors(self):
        import base64
        import numpy as np
        from look_head import hair_rig
        with game_assets(Path(os.environ["SVS_LOOK_GAME"])) as a:
            for hero in range(1,9):
                prefab = a.character_prefabs[f"C0{hero}10_001"][0]["asset"]
                target, slots = look.target_for(a, hero, "HDD", prefab)
                rig = hair_rig(a, target, slots)
                self.assertEqual(len(rig["head"]), 16)
                weights = np.frombuffer(base64.b64decode(rig["anchors"]), "<f4").reshape(-1,8)
                self.assertTrue(np.all(weights[:,3]+weights[:,7] <= 1.001))
                self.assertGreater(min(weights[:,3].sum(), weights[:,7].sum()), 0)

    @unittest.skipUnless(os.environ.get("SVS_LOOK_GAME"), "SVS_LOOK_GAME")
    def test_processor_transfer_matrix(self):
        import json
        from processor_library import unity_kind
        from look_glow import has_mask
        tables = Path(__file__).resolve().parents[1] / "src/library"
        stock = json.loads((tables/"looks-11797782.json").read_bytes())
        mounts = json.loads((tables/"processors-11797782.json").read_bytes())
        count = rejected = 0
        with game_assets(Path(os.environ["SVS_LOOK_GAME"])) as a:
            cache = {}
            for hero in range(1,9):
                prefab = a.character_prefabs[f"C0{hero}10_001"][0]["asset"]
                target, slots = look.target_for(a, hero, "HDD", prefab)
                self.assertEqual(target, stock[str(hero)])
                self.assertEqual(mounts[str(hero)], {
                    s["slot"]: dict(model=Path(s["asset"]).stem, emission=has_mask(a,s["asset"]), side=s.get("side",0),
                                    kind=unity_kind(s["slot"]), parent=s["parent"].split("/")[-2])
                    for s in slots if s["slot"].startswith("LOC_T")})
                cache[hero] = target, slots
            for hero,(target,slots) in cache.items():
                for donor,items in mounts.items():
                    if str(hero)==donor:
                        continue
                    for key,source in items.items():
                        expected, = [slot for slot,info in mounts[str(hero)].items()
                                     if info["kind"]==source["kind"] and info["side"]==source["side"]]
                        args = (a,target,slots,int(donor),key,cache)
                        if mounts[str(hero)][expected]["parent"] != source["parent"]:
                            with self.assertRaises(ValueError):
                                look.resolve_processor(*args)
                            rejected += 1
                        else:
                            dest, address, mesh = look.resolve_processor(*args)
                            self.assertEqual(dest, expected)
                            self.assertEqual(Path(mesh).stem, source["model"])
                            self.assertEqual(address.split("/")[-1], stock[donor]["skeleton"])
                            count += 1
        self.assertEqual((count,rejected),(410,94))

    def test_bad_paths(self):
        for key in ["../other", "con", "com1", "C:test", "a/b", "1", "a" * 49]:
            with self.assertRaises(ValueError):
                look.path_for(Path.cwd(), key)

    def test_glow(self):
        from look_glow import check
        glow = dict(mask="both",color="00F4C2",power=2.3)
        edit = dict(address="studio.prism",slot="LOC_T08",socket="LOC_T08",glow=glow)
        check(None,edit,None)
        for change in (dict(color="xx0000"),dict(color="#12"),dict(power=True),
                       dict(power=-1),dict(power=8.01),dict(power=float("nan")),dict(mask="native")):
            with self.assertRaises(ValueError):
                check(None,dict(edit,glow=dict(glow,**change)),None)
        with self.assertRaises(ValueError):
            check(None,dict(edit,socket="LOC_T02"),None)
        check(None,dict(edit,socket="LOC_T02",glow=dict(glow,mask="lines",power=0)),None)

    def test_bundle(self):
        part = look.inspect_part(studio_template().read_bytes())
        self.assertEqual(len(part["scene"]["meshes"]), 1)
        with self.assertRaises(ValueError):
            look.inspect_part(b"invalid")

    @unittest.skipUnless(os.environ.get("SVS_LOOK_GAME"), "SVS_LOOK_GAME")
    def test_project(self):
        game = Path(os.environ["SVS_LOOK_GAME"])
        with tempfile.TemporaryDirectory() as work:
            base = Path(work)
            def call(cmd, **kw):
                return ws.command(game, None, dict(cmd=cmd, **kw), base)
            project = call("create", name="Контроль HDD")
            key = project["key"]
            root = Path(project["folder"])
            self.assertEqual(ws.contents(root)["files"], {})
            with game_assets(game) as a:
                for h in a.rows("DbCharaPlayer")[1]:
                    stem = f"C{h['trans_model_num_']:04}_{h['trans_color_num_']:03}"
                    asset = a.character_prefabs[stem][0]["asset"]
                    if h["id_"] <= 8:
                        _, slots = look.target_for(a, h["id_"], "HDD", asset)
                        self.assertEqual(sum(s["slot"].startswith("LOC_T") for s in slots), 9)
                        self.assertEqual([s["slot"] for s in slots[:3]], ["body", "face", "hair"])
                        by_id = {s["slot"]: s for s in slots}
                        self.assertEqual(len(by_id), 14)
                        self.assertEqual(by_id["body"]["bone"], "Character1_Spine2")
                        self.assertEqual(by_id["gloveR"]["bone"], "Character1_RightHand")
                        self.assertEqual(by_id["gloveL"]["bone"], "Character1_LeftHand")
                        pairs = [s for s in slots if s.get("pair")]
                        self.assertEqual(len(pairs), 10)
                        for s in pairs:
                            opposite = by_id[s["pair"]]
                            self.assertEqual(s["slot"], opposite["pair"])
                            self.assertEqual(s["side"] * opposite["side"], -1)
                    else:
                        with self.assertRaises(ValueError):
                            look.target_for(a, h["id_"], "HDD", asset)
                prefab = a.character_prefabs["C0110_001"][0]["asset"]
                with self.assertRaises(ValueError):
                    look.target_for(a, 1, "NEXT", prefab)
                with self.assertRaises(ValueError):
                    look.target_for(a, 2, "HDD", prefab)
            args = dict(key=key, hero=1, form="HDD", prefab=prefab, id="first")
            opened = call("look-open", **args)
            data = opened["data"]
            self.assertEqual(data["target"]["attachment"], 250101)
            first = call("look-save", **args, data=data, expected=None)
            kit = deepcopy(data)
            kit["parts"] = [dict(mode="replace", slot=s["slot"], socket=s["slot"],
                                 address="studio.prism", offset=[0,0,0], rotation=[0,0,0], scale=[1,1,1])
                            for s in opened["slots"] if s["slot"] not in ("face","hair")]
            self.assertEqual(len(kit["parts"]), 12)
            look.checked(root, Path(first["path"]), kit, data["target"], opened["slots"])
            for slot, change in [("body",dict(address="marker.diamond")), ("gloveR",dict(socket="gloveL")),
                                 ("gloveL",dict(address="stock")), ("body",dict(mode="hide"))]:
                bad = deepcopy(kit)
                next(s for s in bad["parts"] if s["slot"] == slot).update(change)
                with self.assertRaises(ValueError):
                    look.checked(root, Path(first["path"]), bad, data["target"], opened["slots"])
            source = studio_template()
            part = call("look-import", key=key, path=str(source))["resources"][0]
            self.assertEqual(call("look-import", key=key, path=str(source))["added"], 0)
            data["parts"] = [dict(mode="replace", slot="LOC_T01", socket="LOC_T01",
                                  sha=part["sha"], address=part["address"], offset=[0,.15,0],
                                  scale=[1,1,1], rotation=[0,90,0])]
            data["marks"] = [dict(slot="LOC_T01", clip="idle", seconds=.25, camera=[0,0,1,0], note="Точка")]
            for change in (dict(socket="LOC_T99"), dict(scale=[1,0,1]), dict(slot="body"),
                           dict(offset=[0,float("nan"),0]), dict(address="../other.prefab")):
                bad = deepcopy(data)
                bad["parts"][0].update(change)
                with self.assertRaises(ValueError):
                    look.checked(root, Path(first["path"]), bad, data["target"], opened["slots"])
            second = call("look-save", **args, data=data, expected=first["revision"])
            self.assertNotEqual(first["revision"], second["revision"])
            with self.assertRaises(ValueError):
                call("look-save", **args, data=data, expected=first["revision"])
            history = call("list")
            for cmd, expected in [("undo", first), ("redo", second)]:
                history = call(cmd, key=key, cursor=history["cursor"], revision=history["revision"])
                self.assertEqual(ws.current(Path(first["path"])), expected["revision"])
            self.assertEqual(call("look-open", **args)["data"], data)
            self.assertEqual(call("compare", key=key)["errors"], 0)
            if os.environ.get("SVS_LOOK_BIN"):
                result = ws.command(game, Path(os.environ["SVS_LOOK_BIN"]), dict(cmd="preflight", key=key), base)
                self.assertEqual(result["errors"], 0, result["lines"])
            version = project_versions.capture(root, ws.contents(root), "Облик")
            entry = project_versions.read(root, version)
            self.assertEqual(len(entry["assets"]), 1)
            other = project_versions.restore(root, entry, "После переноса")
            call("activate", key=other["key"])
            with self.assertRaises(ValueError):
                call("look-open", **args)
            args["key"] = other["key"]
            moved = call("look-open", **args)
            self.assertEqual(moved["data"], data)
            self.assertEqual(moved["resources"], second["resources"])
            self.assertNotEqual(moved["path"], first["path"])
            asset = look.resource(Path(moved["path"]).parents[1], part["sha"])
            ws.save(asset, {})
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                call("look-open", **args)


if __name__ == "__main__":
    unittest.main()

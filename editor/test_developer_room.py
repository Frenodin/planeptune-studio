import base64
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from catalog import game_assets
from developer_room import room
from editor import build_room
from model_preview import assembled
from room_install import install
from stand import DATA, MANAGER, SOURCE


class DeveloperRoomTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        context = game_assets(SOURCE)
        cls.assets = context.__enter__()
        cls.addClassCleanup(context.__exit__, None, None, None)
        cls.catalog = room(cls.assets)
        cls.stands = cls.catalog["stands"]

    def test_native_coverage_and_equipment(self):
        def ids(kind):
            return {r["id"] for r in self.stands if r["kind"] == kind}
        self.assertEqual(ids("enemy"), {r["id_"] for r in self.assets.rows("DbCharaEnemy")[1]})
        self.assertEqual(ids("normal"), set(range(1,9)))
        self.assertEqual(ids("hdd"), ids("normal"))
        self.assertEqual(ids("guest"), {9,10})
        self.assertEqual(len(ids("weapon")),278)
        self.assertEqual(len(ids("part")),72)
        weapons = {r["id"]:r for r in self.stands if r["kind"] == "weapon"}
        for actor in self.stands:
            if "defaultWeapon" in actor:
                w = weapons[actor["defaultWeapon"]]
                self.assertEqual(w["owner"], actor["id"])
                self.assertTrue(w["transformed"] if actor["kind"] == "hdd" else w["parts"])
        self.assertNotEqual(weapons[200101]["parts"], weapons[200101]["transformed"])
        self.assertEqual(weapons[200801]["parts"][0]["socket"], "LOC_WL01")

    def test_addressable_keys_and_source_bundles(self):
        files = [SOURCE/DATA/"StreamingAssets/aa/catalog.json", *(SOURCE/"dlc").glob("*/aa/catalog.json")]
        catalogs = [base64.b64decode(json.loads(p.read_bytes())["m_KeyDataString"]) for p in files]
        paths = {r["asset"] for r in self.stands}
        paths.update(p["asset"] for r in self.stands for k in ("parts","transformed") for p in r.get(k,[]))
        for path in sorted(paths):
            with self.subTest(path=path):
                key = path.encode("ascii")
                token = b"\0" + struct.pack("<i",len(key)) + key
                self.assertTrue(any(token in catalog for catalog in catalogs))
                self.assertEqual(self.assets.asset(path,"GameObject",False)["asset"], path)

    def test_showroom_package(self):
        with tempfile.TemporaryDirectory() as work:
            result = build_room(SOURCE, MANAGER/"gui/bin", Path(work))
            with zipfile.ZipFile(result["path"]) as archive:
                self.assertEqual(json.loads(archive.read("payload/BepInEx/plugins/SvsDeveloperRoom/Resources/room.json")), self.catalog)
                self.assertEqual(json.loads(archive.read("manifest.json"))["id"], "local.svs.editor.devroom")

    def test_room_installs_and_preserves_existing_plugins(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            game = root/"game"
            runtime = game/"BepInEx/core/BepInEx.Unity.IL2CPP.dll"
            runtime.parent.mkdir(parents=True)
            runtime.touch()
            packages = build_room(SOURCE, MANAGER/"gui/bin", root/"packages")["files"]
            plugins = game/"BepInEx/plugins"
            shared = plugins/"SvsExtender/SvsExtender.dll"
            shared.parent.mkdir(parents=True)
            shared.write_bytes(b"custom build")
            with self.assertRaises(ValueError):
                install(game, packages, MANAGER/"gui/bin")
            self.assertEqual(shared.read_bytes(), b"custom build")
            self.assertFalse((plugins/"SvsDeveloperRoom").exists())
            with zipfile.ZipFile(packages[0]) as archive:
                shared.write_bytes(archive.read("payload/BepInEx/plugins/SvsExtender/SvsExtender.dll"))
            installed = install(game, packages, MANAGER/"gui/bin")
            self.assertNotIn(str(shared), installed["changed"])
            with zipfile.ZipFile(packages[1]) as archive:
                for name in archive.namelist():
                    if name.startswith("payload/"):
                        self.assertEqual((game/name.removeprefix("payload/")).read_bytes(), archive.read(name))
            self.assertEqual(install(game, packages, MANAGER/"gui/bin")["changed"], [])

    def test_native_sockets_on_both_forms(self):
        weapons = {r["id"]:r for r in self.stands if r["kind"] == "weapon"}
        for actor in (r for r in self.stands if "defaultWeapon" in r):
            with self.subTest(form=actor["kind"], hero=actor["id"]):
                weapon = weapons[actor["defaultWeapon"]]
                parts = actor["parts"] + weapon["transformed" if actor["kind"] == "hdd" else "parts"]
                result = assembled(self.assets,actor["asset"],[(p["socket"],p["asset"]) for p in parts])
                self.assertTrue(result["meshes"])
                self.assertTrue(result["textures"])
                self.assets.bundles.clear()


if __name__ == "__main__":
    unittest.main()

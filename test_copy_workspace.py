"""Exercise portable data import without real user data, games or executables."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("transfer", Path(__file__).with_name("Copy-Workspace.py"))
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)


class TransferTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.old=self.root/"Версия 1"
        self.new=self.root/"Версия 2"
        self.third=self.root/"Версия 3"
        for root in (self.old,self.new,self.third):
            root.mkdir()
            (root/"Planeptune.portable").write_text(t.BUILD,"ascii")
            (root/"Planeptune Studio.exe").touch()
        self.pref=self.old/"UserData"
        self.pref.mkdir()
        self.config={"format":"1","language":"ru","Game":str(self.root/"Game"),"theme":"dark"}
        self.settings()
        for key,rel in t.DEFAULTS.items():
            f=self.old/rel/".hidden"/"file"
            f.parent.mkdir(parents=True)
            f.write_bytes(key.encode())
        (self.old/t.DEFAULTS["Profiles"]/"profiles.json").write_text('{"format":1,"profiles":[]}',"ascii")
        self.stand=self.old/t.CLIENTS["Shared"]
        self.stand.mkdir(parents=True)
        (self.stand/"GameAssembly.dll").write_bytes(b"client")

    def settings(self):
        (self.pref/t.SETTINGS).write_text(json.dumps(self.config),"utf8")

    def run_copy(self, old=None,new=None,apply=True,external=False):
        with contextlib.redirect_stdout(io.StringIO()):
            t.transfer(old or self.old,new or self.new,apply,external)

    def test_preview_copy_twice(self):
        self.run_copy(apply=False)
        self.assertFalse((self.new/"UserData").exists())
        self.run_copy()
        self.run_copy(self.new,self.third)
        for folder in (self.new,self.third):
            user=folder/"UserData"
            data=json.loads((user/t.SETTINGS).read_bytes())
            self.assertEqual(data["theme"],"dark")
            self.assertEqual(Path(data["Shared"]),self.stand)
            self.assertEqual(data["Game"],self.config["Game"])
            self.assertFalse(list(user.rglob("GameAssembly.dll")))
            for key in t.DEFAULTS:
                self.assertEqual(Path(data[key]),user/"Workspace"/key)
                self.assertEqual((Path(data[key])/".hidden/file").read_bytes(),key.encode())
            self.assertEqual(len([f for f in user.rglob("*") if f.is_file()]),6)
        with self.assertRaises(ValueError):self.run_copy()

    def test_current_workspace_without_saved_path_overrides(self):
        for key, rel in t.DEFAULTS.items():
            dest=self.pref/"Workspace"/key
            dest.parent.mkdir(exist_ok=True)
            (self.old/rel).rename(dest)
        new_client=self.pref/"Workspace/Shared/client"
        new_client.parent.mkdir()
        self.stand.rename(new_client)
        (self.pref/"Cache").mkdir()
        (self.pref/"Cache/index.sqlite").write_bytes(b"rebuild")
        self.run_copy()
        user=self.new/"UserData"
        result=json.loads((user/t.SETTINGS).read_bytes())
        self.assertEqual(Path(result["Shared"]),new_client)
        self.assertFalse((user/"Cache").exists())
        self.assertFalse(list(user.rglob("GameAssembly.dll")))
        for key in t.DEFAULTS:
            self.assertEqual(Path(result[key]),user/"Workspace"/key)
            self.assertEqual((Path(result[key])/".hidden/file").read_bytes(),key.encode())

    def test_missing_default_paths_remain_automatic(self):
        for rel in t.DEFAULTS.values():
            folder=self.old/rel
            folder.rename(folder.with_name(folder.name+"-other"))
        # The previous utility could have saved a path that was never created.
        self.config["Profiles"]=str(self.pref/"Workspace/Profiles")
        self.settings()
        self.run_copy()
        self.run_copy(self.new,self.third)
        for folder in (self.new,self.third):
            doc=json.loads((folder/"UserData"/t.SETTINGS).read_bytes())
            self.assertTrue(t.DEFAULTS.keys().isdisjoint(doc))

    def test_empty_legacy_profile_folder(self):
        loc=self.pref/"Workspace/Profiles"
        loc.mkdir(parents=True)
        self.config["Profiles"]=str(loc)
        self.settings()
        self.run_copy()
        self.assertNotIn("Profiles",json.loads((self.new/"UserData"/t.SETTINGS).read_bytes()))
        self.assertFalse((self.new/"UserData/Workspace/Profiles").exists())

    def test_incomplete_profiles_stop_before_copy(self):
        folder=self.old/t.DEFAULTS["Profiles"]
        for raw in ('{}','{"format":2,"profiles":[]}'):
            (folder/"profiles.json").write_text(raw,"ascii")
            with self.assertRaisesRegex(ValueError,"profile catalog"):self.run_copy()
            self.assertFalse((self.new/"UserData").exists())

    def test_never_overwrite(self):
        for folder in ("UserData",*t.DEFAULTS.values()):
            with self.subTest(folder=folder):
                dest=self.new/folder
                dest.mkdir(parents=True)
                sentinel=dest/"existing"
                sentinel.write_text("unchanged")
                with self.assertRaises(ValueError):self.run_copy()
                self.assertEqual(sentinel.read_text(),"unchanged")
                sentinel.unlink()
                dest.rmdir()

    def test_external_only_by_request(self):
        external=self.root/"external"
        external.mkdir()
        (external/"doc").write_text("private")
        self.config["Projects"]=str(external)
        self.settings()
        with self.assertRaisesRegex(ValueError,"External"):self.run_copy()
        self.run_copy(external=True)
        self.assertEqual((self.new/"UserData/Workspace/Projects/doc").read_text(),"private")

    def test_game_and_overlap(self):
        with self.assertRaises(ValueError):self.run_copy(self.old,self.old)
        self.config["Projects"]=str(self.stand)
        self.settings()
        with self.assertRaisesRegex(ValueError,"Overlapping"):self.run_copy()
        self.config["Projects"]=str(self.root)
        self.settings()
        with self.assertRaisesRegex(ValueError,"Overlapping"):self.run_copy(external=True)
        self.config.pop("Projects")
        self.settings()
        (self.old/t.DEFAULTS["Library"]/"GameAssembly.dll").touch()
        with self.assertRaisesRegex(ValueError,"Unexpected game"):self.run_copy()

    def test_changed_during_copy(self):
        copy=t.shutil.copy2
        def mutate(src,dest):
            copy(src,dest)
            self.config["language"]="en"
            self.settings()
        with patch.object(t.shutil,"copy2",mutate),self.assertRaisesRegex(ValueError,"Source changed"):
            self.run_copy()
        self.assertFalse((self.new/"UserData").exists())
        self.assertFalse(list(self.new.glob(".studio-import-*")))

    def test_corrupt_copy(self):
        def corrupt(src,dest): dest.write_bytes(b"bad")
        with patch.object(t.shutil,"copy2",corrupt),self.assertRaisesRegex(ValueError,"SHA-256"):
            self.run_copy()
        self.assertFalse((self.new/"UserData").exists())

    def test_old_media_not_reused(self):
        self.config["Media"]=str(self.old/"EditorRuntime/Media")
        self.settings()
        self.run_copy()
        self.assertNotIn("Media",json.loads((self.new/"UserData"/t.SETTINGS).read_bytes()))

    def test_bad_settings(self):
        for raw in ('{}','{"format":"1","language":"ru","language":"en"}','{"format":"2","language":"ru"}'):
            (self.pref/t.SETTINGS).write_text(raw,"utf8")
            with self.assertRaises(ValueError):self.run_copy()

    def test_disappeared_folder(self):
        self.config["Export"]=str(self.old/"unavailable")
        self.settings()
        with self.assertRaisesRegex(ValueError,"Unavailable"):self.run_copy()

    def test_no_move_of_versioned_setup(self):
        (self.root/"active-version.txt").write_text("test")
        with self.assertRaisesRegex(ValueError,"portable"):self.run_copy()


if __name__=="__main__":
    unittest.main()

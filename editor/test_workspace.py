import tempfile
import json
from pathlib import Path
import unittest
from stand import MANAGER,SOURCE
from workspace import command,checkpoint,contents,FILE


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base=Path(folder.name)
        info=self.run_cmd("create",name="Река")
        self.key=info["key"]
        self.root=Path(info["folder"])

    def run_cmd(self,cmd,**kw):
        return command(SOURCE,MANAGER/"gui/bin",dict(cmd=cmd,**kw),self.base)

    def test_isolation(self):
        names=["Trial.svsproject.json","Maps/102001.svsmap.json","Heroes/15.svshero.json","Media/Media.svsmedia.json",
              "Материалы/Test.svsmaterials.json","Квесты/Test.svsquests.json","Диалоги/Test.svsdialogue.json",
              "Навыки/Test.svsskills.json","Records.svsdata.json",
              "Materials/Test.svsmaterials.json","Quests/Test.svsquests.json",
              "Dialogue/Test.svsdialogue.json","Skills/Test.svsskills.json"]
        for name in names:
            f=self.root/name
            f.parent.mkdir(exist_ok=True)
            f.write_bytes(b"{}")
        got=self.run_cmd("list")
        self.assertEqual(len(got["files"]),len(names))
        self.assertEqual(len(list((self.root/".history").iterdir())),1)
        self.assertEqual(self.run_cmd("create",name="Пост")["files"],[])
        self.assertEqual(self.run_cmd("activate",key=self.key)["files"],got["files"])
        self.assertEqual(self.run_cmd("activate",key="")["files"],[])
        with self.assertRaises(ValueError):self.run_cmd("activate",key="../")
        self.assertTrue((self.root/FILE).exists())

    def test_history(self):
        f=self.root/"Trial.svsproject.json"
        def back(cursor):self.run_cmd("undo",cursor=cursor,key=self.key)
        def redo(cursor):self.run_cmd("redo",cursor=cursor,key=self.key)
        for data in (b"{}",b'{"v":1}'):
            f.write_bytes(data)
            checkpoint(self.root)
        back(2)
        self.assertEqual(f.read_bytes(),b"{}")
        back(1)
        self.assertFalse(f.exists())
        redo(0)
        redo(1)
        self.assertEqual(f.read_bytes(),b'{"v":1}')
        f.write_bytes(b'{"external":true}')
        with self.assertRaises(ValueError):back(2)
        self.assertEqual(json.loads(f.read_bytes()),{"external":True})
        checkpoint(self.root)
        back(3)
        f.write_bytes(b'{"new":true}')
        checkpoint(self.root)
        with self.assertRaises(ValueError):redo(3)
        self.assertEqual(contents(self.root)["cursor"],3)

    def test_world_group_checks_all_siblings_before_undo(self):
        folder=self.root/"Imports"/"World"
        folder.mkdir(parents=True)
        paths=[folder/("map"+suffix) for suffix in (".svsworld",".001.svsnav",".001.svsterrain.json",".001.svsobjects.json")]
        for f in paths:f.write_bytes(b"first")
        checkpoint(self.root)
        for f in paths[1:3]:f.write_bytes(b"next")
        checkpoint(self.root)
        paths[1].write_bytes(b"external")
        with self.assertRaises(ValueError):self.run_cmd("undo",cursor=6,key=self.key)
        self.assertEqual(paths[2].read_bytes(),b"next")
        paths[1].write_bytes(b"next")
        self.assertEqual(self.run_cmd("undo",cursor=6,key=self.key)["cursor"],4)
        self.assertTrue(all(f.read_bytes()==b"first" for f in paths))
        self.assertEqual(self.run_cmd("redo",cursor=4,key=self.key)["cursor"],6)
        self.assertTrue(all(f.read_bytes()==b"next" for f in paths[1:3]))

    def test_recovery_refuses_external_changes(self):
        from unittest.mock import patch
        from workspace import TRANSACTION
        file=self.root/"Trial.svsproject.json"
        for value in (b"old",b"new"):
            file.write_bytes(value)
            checkpoint(self.root)
        with patch("workspace.restore_version",side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):self.run_cmd("undo",cursor=2,key=self.key)
        file.write_bytes(b"external")
        with self.assertRaises(ValueError):self.run_cmd("list")
        self.assertEqual(file.read_bytes(),b"external")
        self.assertTrue((self.root/TRANSACTION).exists())
        file.write_bytes(b"new")
        self.assertEqual(self.run_cmd("list")["cursor"],2)
        self.assertFalse((self.root/TRANSACTION).exists())

    def test_bad_neighbor_and_bad_selector(self):
        bad=self.root.parent/("f"*32)
        bad.mkdir()
        (bad/FILE).write_text("[]")
        self.assertEqual(self.run_cmd("list")["key"],self.key)
        (bad.parent/"active.txt").write_bytes(b"\xff")
        self.assertTrue(self.run_cmd("list")["error"])
        self.assertEqual(self.run_cmd("activate",key=self.key)["key"],self.key)

    def test_history_revision_after_branch(self):
        file=self.root/"Trial.svsproject.json"
        file.write_bytes(b"1")
        earlier=self.run_cmd("list")
        self.run_cmd("undo",cursor=1,key=self.key)
        file.write_bytes(b"2")
        checkpoint(self.root)
        with self.assertRaises(ValueError):
            self.run_cmd("undo",cursor=1,key=self.key,revision=earlier.get("revision"))
        self.assertEqual(file.read_bytes(),b"2")

    def test_damaged_snapshot_does_not_destroy_current(self):
        file=self.root/"Trial.svsproject.json"
        file.write_bytes(b"1")
        self.run_cmd("list")
        next((self.root/".history").iterdir()).write_bytes(b"corrupt")
        file.write_bytes(b"2")
        self.run_cmd("list")
        with self.assertRaises(ValueError):self.run_cmd("undo",key=self.key,cursor=2)
        self.assertEqual(file.read_bytes(),b"2")


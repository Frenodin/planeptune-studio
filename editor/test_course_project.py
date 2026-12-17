import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from uuid import uuid4

import course_project as project


class CourseProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.attempt=uuid4().hex
        self.folder=self.root/"Neptune"/self.attempt
        env=patch.dict(os.environ,SVS_STUDIO_COURSE=str(self.root))
        env.start()
        self.addCleanup(env.stop)
        db=MagicMock()
        db.rows.return_value=(None,[{"id_":1,"param_":{"str_":17}}])
        assets=patch.object(project,"game_assets")
        assets.start().return_value.__enter__.return_value=db
        self.addCleanup(assets.stop)

    def call(self,action="read",value=22):
        return project.command(None,self.root,dict(attempt=self.attempt,action=action,value=value))

    def test_isolated_paths(self):
        for self.attempt in ("",None,"../outside","a"*33,"z"*32):
            self.assertRaises(ValueError,self.call)
        self.assertFalse(any(self.root.iterdir()))

    def test_out_of_order(self):
        self.call()
        self.assertRaises(ValueError,self.call,"export")
        self.assertRaises(ValueError,self.call,"rollback")
        for value in (True,22.0,"22",23,None):
            self.assertRaises(ValueError,self.call,"edit",value)
        self.assertEqual(self.call()["completed"],0)
        self.assertFalse((self.folder/"Export").exists())

    def test_saved_copy_and_external_edit(self):
        self.call()
        for action,value in zip(project.ACTIONS,[22,22,17,22,22]):
            step=self.call(action)
            self.assertEqual(step["value"],value)
            self.assertEqual(step,self.call())
        f=self.folder/"Neptune.svsfield.json"
        doc=json.loads(f.read_bytes())
        self.assertEqual(doc["original"],17)
        doc["value"]=43
        f.write_text(json.dumps(doc))
        self.assertRaises(ValueError,self.call,"export")
        self.assertEqual(json.loads(f.read_bytes())["value"],43)
        self.assertFalse((self.folder/"Export").exists())

    def test_changed_package_blocks_import(self):
        self.call()
        for action in project.ACTIONS[:5]:
            self.call(action)
        with patch.object(project,"build_packages",return_value=["x","y"]):
            self.call("export")
        exports=self.folder/"Export"
        exports.mkdir()
        for name in project.FILES:
            (exports/name).write_bytes(b"edited")
        with patch.object(project,"manager") as manager:
            self.assertRaises(ValueError,self.call,"connect")
            manager.assert_not_called()

    def test_interrupted_rollback(self):
        adapter=dict(id=project.ADAPTER,sha256="a",active=True)
        def profile(packages):
            return dict(profile=project.PROFILE,error="",unresolved=0,packages=packages,fields=[],order=[])
        with patch.object(project,"manager",side_effect=[profile([adapter]),{},profile([])]) as manager:
            store=self.root/"Library"
            store.mkdir()
            (store/"library.json").touch()
            self.assertEqual(project.profile(None,self.root,["a","b"],"rollback",{}),0)
            self.assertEqual(manager.call_args_list[1].args[2:],("remove","a"))

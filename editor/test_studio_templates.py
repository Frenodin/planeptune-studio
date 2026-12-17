"""Template regressions. Use the indexed game read-only and a temporary project."""
import json
import tempfile
import unittest
from pathlib import Path
import workspace
from studio_templates import builtins, free
from stand import MANAGER, SOURCE


class TemplateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.state = self.call("create", name="Templates")
        self.path = Path(self.state["folder"])

    def call(self, cmd, **fields):
        return workspace.command(SOURCE, MANAGER/"gui/bin", dict(cmd=cmd, **fields), self.base)

    def update(self, cmd, **fields):
        self.state = self.call(cmd, key=self.state["key"], cursor=self.state["cursor"],
                               revision=self.state["revision"], **fields)
        return self.state

    def test_bad_key_no_overwrite(self):
        self.update("use-template", template="hero", title="Pip")
        self.update("save-template", template="hero/15", title="Preset")
        key = self.state["selectedTemplate"]
        template = self.path/"Templates"/(key+".svstemplate.json")
        template.write_bytes(b"{}")
        self.assertIn(template.name,self.update("templates")["invalidTemplates"])
        for bad in (key, "../hero", ""):
            with self.assertRaises(ValueError):
                self.update("use-template", template=bad)
        with self.assertRaises(ValueError):
            self.update("save-template", template="hero/15", title="Preset")
        self.assertEqual(template.read_bytes(),b"{}")
        self.assertEqual(len(workspace.contents(self.path)["files"]),1)

    def test_stale_and_switched_project(self):
        self.update("use-template", template="story")
        path = self.path/"Records.svsdata.json"
        external = path.read_bytes()+b"\n"
        path.write_bytes(external)
        with self.assertRaises(ValueError):
            self.update("use-template", template="fork")
        self.assertEqual(path.read_bytes(), external)
        other = self.call("create",name="Other")
        with self.assertRaises(ValueError):
            self.update("use-template", template="forest")
        self.assertFalse(workspace.contents(Path(other["folder"]))["files"])

    def test_source_can_be_edited_and_undone(self):
        self.update("use-template",template="hero",title="Original")
        self.update("save-template",template="hero/15",title="My hero")
        key = self.state["selectedTemplate"]
        path = self.path/"Heroes/15.svshero.json"
        doc = json.loads(path.read_bytes())
        doc.update(name="Changed",metal="CCCCCC")
        workspace.save(path,doc)
        self.update("templates")
        self.update("use-template",template=key)
        target = self.path/"Heroes/16.svshero.json"
        saved = target.read_bytes()
        new = json.loads(saved)
        self.assertEqual(new["name"],"Original")
        self.assertNotEqual(new["metal"],doc["metal"])
        self.update("undo")
        self.assertFalse(target.exists())
        self.update("redo")
        self.assertEqual(target.read_bytes(),saved)
        self.assertEqual(json.loads(path.read_bytes()),doc)

    def test_default_name_and_centres(self):
        original = builtins()
        for i in range(2):
            self.update("use-template", template="forest")
        a,b = json.loads((self.path/"Encounters.svsproject.json").read_bytes())["encounters"]
        self.assertNotEqual(a["custom"]["center"],b["custom"]["center"])
        self.assertNotEqual(a["locator"],b["locator"])
        self.assertNotEqual(a["battle"],b["battle"])
        self.assertNotEqual(a["enemies"][0]["id"],b["enemies"][0]["id"])
        self.assertTrue(a["enemies"][0]["name"].startswith(("Слайну","Dogoo")))
        self.assertEqual(original,builtins())

    def test_finite_range(self):
        taken = {15,16,18}
        self.assertEqual(free(taken,15,18),17)
        with self.assertRaises(ValueError):
            free(taken,15,18)

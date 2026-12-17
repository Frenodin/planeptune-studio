"""Regression tests for named versions. Only temporary workspaces are touched."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import workspace as ws
import project_versions as v


class VersionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.info = ws.command(None, None, dict(cmd="create", name="Main"), self.base)
        self.root = Path(self.info["folder"])
        self.file = self.root/"Heroes/15.svshero.json"
        self.file.parent.mkdir()

    def call(self, cmd, **kw):
        self.info = ws.command(None, None, dict(cmd=cmd, key=self.info["key"],
            cursor=self.info["cursor"], revision=self.info["revision"], **kw), self.base)
        return self.info

    def asset(self, data, ext="bundle", kind="Heroes"):
        key = ws.fingerprint(data)
        f = self.root/kind/"Assets"/(key+"."+ext)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        return key

    def version(self, name):
        self.call("versions")
        return self.call("save-version", versionName=name)["savedVersion"]

    def test_links_survive_branch_and_asset_removal(self):
        rig = self.asset(b"model")
        clip = self.asset(b"clip","svsanim")
        effect = self.asset(b"fx")
        portrait = self.asset(b"portrait","png")
        voice = self.asset(b"voice","hca","Media")
        ignored = self.asset(b"unused")
        doc = dict(normalRig=dict(sha=rig, motion=clip), extraRigs=[dict(sha=rig,
            moves=[dict(motion=clip, fx=dict(sha=effect))])], media=dict(normal=portrait))
        self.file.write_text(json.dumps(doc))
        (self.root/"Media/Media.svsmedia.json").write_text(json.dumps(dict(files={"test/foo.hca":voice})))
        first = self.version("Original")
        self.file.write_text('{"name":"new"}')
        second = self.version("New")
        self.call("undo")
        self.file.write_text('{"name":"branch"}')
        self.call("versions")
        self.assertEqual(len(self.info["namedVersions"]),2)
        for f in (self.root/"Heroes/Assets").iterdir():
            f.unlink()
        source_before = (self.root/ws.FILE).read_bytes()
        copy = self.call("restore-version", versionA=first, copyName="Copy")["restoredProject"]
        self.assertEqual(source_before, (self.root/ws.FILE).read_bytes())
        self.assertEqual((self.base/"Studio/active.txt").read_text(),self.root.name)
        dest = ws.home(self.base,copy["key"])
        self.assertEqual(json.loads((dest/"Heroes/15.svshero.json").read_bytes()),doc)
        self.assertEqual({f.stem for f in dest.glob("*/Assets/*")},{rig,clip,effect,portrait,voice})
        self.assertFalse(any(dest.rglob(ignored+"*")))
        self.assertEqual(ws.contents(dest)["history"],[])
        diff = self.call("compare-versions", versionA=first, versionB=second)["differences"]
        self.assertEqual(len(diff),5)
        self.assertIn("/normalRig",str(diff))
        self.assertEqual(self.call("compare-versions", versionA=first, versionB=first)["differences"],[])

    def test_reject_stale_duplicate_or_switched(self):
        with self.assertRaises(ValueError):self.version("Empty")
        self.file.write_text("{}")
        with self.assertRaises(ValueError):self.call("save-version",versionName="stale")
        first = self.version("Name")
        for bad in (" NAME ", "", "x"*71):
            with self.assertRaises(ValueError):self.version(bad)
        with self.assertRaises(ValueError):self.call("restore-version",versionA=first,copyName="main")
        with self.assertRaises(ValueError):self.call("restore-version",versionA="../",copyName="copy")
        ws.command(None,None,dict(cmd="create",name="Next"),self.base)
        with self.assertRaises(ValueError):self.call("restore-version",versionA=first,copyName="copy")

    def test_restore_when_working_file_is_missing(self):
        self.file.write_bytes(b'{"name":"Pip"}')
        saved = self.version("Model")
        self.file.unlink()
        state = self.call("restore-version",versionA=saved,copyName="Pip")
        copy = ws.home(self.base,state["restoredProject"]["key"])
        self.assertEqual((copy/"Heroes/15.svshero.json").read_bytes(),b'{"name":"Pip"}')
        self.assertFalse(self.file.exists())
        self.assertEqual(len(state["choices"]),3)

    def test_world_and_template(self):
        key = self.asset(b"template")
        raw = json.dumps(dict(kind="hero",data=dict(hddRig=dict(sha=key)))).encode()
        template = self.root/"Templates"/(ws.fingerprint(raw)+".svstemplate.json")
        template.parent.mkdir()
        template.write_bytes(raw)
        world = self.root/"Imports/World"
        world.mkdir(parents=True)
        for suffix in (".svsworld",".001.svsnav",".001.svsterrain.json",".001.svsobjects.json"):
            (world/("test"+suffix)).write_bytes(b"world")
        with patch("project_versions.os.link",side_effect=OSError("unsupported")):
            saved = self.version("World")
            template.unlink()
            result = self.call("restore-version",versionA=saved,copyName="Copy")
        dest = ws.home(self.base,result["restoredProject"]["key"])
        self.assertEqual(len(ws.contents(dest)["files"]),4)
        self.assertEqual((dest/"Templates"/template.name).read_bytes(),raw)
        self.assertEqual((dest/"Heroes/Assets"/(key+".bundle")).read_bytes(),b"template")

    def test_corruption_blocks_publication(self):
        key = self.asset(b"model")
        self.file.write_text(json.dumps(dict(normalRig=dict(sha=key))))
        first = self.version("A")
        folder = self.root/".versions"
        manifest = folder/(first+".json")
        before = list(self.root.parent.iterdir())
        for path in (folder/"objects"/key, self.root/".history"/ws.current(self.file), manifest):
            original = path.read_bytes()
            path.write_bytes(b"bad")
            with self.assertRaises(ValueError):self.call("restore-version",versionA=first,copyName="copy")
            self.assertCountEqual(before,list(self.root.parent.iterdir()))
            if path==manifest:
                info=self.call("versions")
                self.assertEqual(info["invalidVersions"],[manifest.name])
            path.write_bytes(original)

    def test_missing_resource_and_independent_edit(self):
        self.file.write_text(json.dumps(dict(normalRig=dict(sha="0"*64))))
        with self.assertRaises(ValueError):self.version("bad")
        self.file.write_text('{"name":"One"}')
        saved=self.version("A")
        copy=self.call("restore-version",versionA=saved,copyName="copy")["restoredProject"]
        dest=ws.home(self.base,copy["key"])
        f=dest/"Heroes/15.svshero.json"
        f.write_text('{"name":"two"}')
        ws.checkpoint(dest)
        self.assertEqual(self.file.read_bytes(),b'{"name":"One"}')
        with ws.lock(dest):ws.travel(dest,ws.contents(dest),False)
        self.assertEqual(f.read_bytes(), self.file.read_bytes())

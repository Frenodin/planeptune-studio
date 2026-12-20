import tempfile
import json
import sqlite3
import unittest
from pathlib import Path
from catalog import sha
from stand import SOURCE,MANAGER,BUILD,DATA
from studio_health import verify,diagnostic
from project_review import review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_change_and_repair(self):
        game=self.root/"game"
        metadata=game/DATA/"il2cpp_data/Metadata/global-metadata.dat"
        metadata.parent.mkdir(parents=True)
        module=game/"GameAssembly.dll"
        file=game/"data.bundle"
        for p in (metadata,module,file):p.write_bytes(b"original")
        sdk=self.root/"SDK/1.0.0/Core/supported-build.json"
        sdk.parent.mkdir(parents=True)
        sdk.write_text(json.dumps(dict(build=BUILD,gameAssembly=sha(module),metadata=sha(metadata))))
        path=self.root/"Распаковка"/BUILD/"index.sqlite"
        path.parent.mkdir(parents=True)
        db=sqlite3.connect(path)
        db.execute("create table containers(path text,sha256 text,status text)")
        db.execute("insert into containers values(?,?,'ok')",(file.name,sha(file)))
        db.commit()
        db.close()
        check=lambda:verify(game,self.root,False,self.root)["errors"]
        self.assertEqual(check(),0)
        file.write_bytes(b"patched")
        self.assertEqual(check(),1)
        self.assertEqual(check(),1)
        file.write_bytes(b"original")
        self.assertEqual(check(),0)
        module.write_bytes(b"patch")
        self.assertEqual(check(),1)
        self.assertEqual(diagnostic(self.root)["errors"],3)

    def test_damaged_cache(self):
        folder=self.root/"Diagnostics"
        folder.mkdir()
        (folder/"compatibility.json").write_text("[]")
        report=verify(SOURCE,self.root)
        self.assertFalse(report["errors"])
        (folder/"studio.jsonl").write_text('{"error":false,"utc":1}\n{\n')
        self.assertEqual(diagnostic(self.root)["errors"],2)

    def test_preflight(self):
        path=self.root/"Records.svsdata.json"
        check=lambda cmd:review(SOURCE,MANAGER/"gui/bin",self.root,dict(cmd=cmd,target="200502"))
        data=dict(build=BUILD,format=1,changes={"item/200502":dict(prototype=200502,fields={"buy":"600"})})
        path.write_text(json.dumps(data))
        self.assertIn("750  →  600",check("compare")["lines"][0])
        self.assertTrue(any("DbShop.asset #91017" in x for x in check("references")["lines"]))
        self.assertEqual(check("preflight")["errors"],0)
        data["changes"]["item/200502"]["fields"]["buy"]="-1"
        path.write_text(json.dumps(data))
        self.assertEqual(check("preflight")["errors"],1)
        self.assertEqual(list(self.root.iterdir()),[path])

    def test_reset_media_with_active_records(self):
        media=self.root/"Media.svsmedia.json"
        check=lambda:review(SOURCE,MANAGER/"gui/bin",self.root,dict(cmd="preflight"))["errors"]
        media.write_text(json.dumps(dict(build=BUILD,format=1,files={})))
        self.assertEqual(check(),1)
        records=self.root/"Records.svsdata.json"
        records.write_text(json.dumps(dict(build=BUILD,format=1,changes={
            "item/200502":dict(prototype=200502,fields={"buy":"600"})})))
        self.assertEqual(check(),0)
        media.write_text(json.dumps(dict(build=BUILD,format=1,files=[])))
        self.assertEqual(check(),1)

    def test_conflicting_targets_with_different_archive_names(self):
        from unittest.mock import patch
        from editor import package
        for key in ("first","second"):
            (self.root/(key+".svsdata.json")).write_text(json.dumps(dict(build=BUILD,format=1,changes={"x":1})))
        def build(a,bin_dir,path,doc,temp,*,claim):
            self.assertFalse(claim)
            first=path.name.startswith("first")
            package(temp,"local."+path.stem,"1.0.0",[],{"Maps/Zone.json" if first else "maps/zone.json":path.name.encode()})
        with patch("project_review.rehearsal",build):
            report=review(SOURCE,MANAGER/"gui/bin",self.root,dict(cmd="preflight"))
        self.assertEqual(report["errors"],1)
        self.assertIn("maps/zone.json",report["lines"][-1])

    def test_reset_map_with_active_records(self):
        from map_detail import scene_source
        from catalog import game_assets
        with game_assets(SOURCE) as assets:
            source=scene_source(assets,108001)[1]
        path=self.root/"108001.svsmap.json"
        records=self.root/"Records.svsdata.json"
        records.write_text(json.dumps(dict(build=BUILD,format=1,changes={
            "item/200502":dict(prototype=200502,fields={"buy":"600"})})))
        doc=dict(build=BUILD,format=1,map=108001,source=source,changes={},environment=None)
        for changes,expected in [({},0),({"source":"bad"},1),({"added":[]},1)]:
            path.write_text(json.dumps(dict(doc,**changes)))
            self.assertEqual(review(SOURCE,MANAGER/"gui/bin",self.root,dict(cmd="preflight"))["errors"],expected)

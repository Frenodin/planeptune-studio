import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import audit_release as audit
import runtime_audit as ra


class InventoryTests(unittest.TestCase):
    def make(self, rows, sums=None):
        data = io.BytesIO()
        with zipfile.ZipFile(data,"w") as z:
            for path,body in rows.items():
                z.writestr("App/"+path,body)
            if sums is None:
                sums = "".join(audit.sha(body)+"  "+path+"\n" for path,body in rows.items())
            z.writestr("App/SHA256SUMS.txt",sums)
        with zipfile.ZipFile(data) as z:
            return audit.index(z,"App/")

    def test_external_media(self):
        from unittest.mock import patch
        external="EditorRuntime/Media/External.json"
        valid={external:audit.rn.EXTERNAL_MEDIA,"Quickstart.ru.md":b"Core ffmpeg.exe ffprobe.exe",
               "Quickstart.en.md":b"Core ffmpeg.exe ffprobe.exe"}
        with patch.object(audit.rn,"media",side_effect=AssertionError("unexpected local tool lookup")):
            issues=[]
            self.assertFalse(audit.media(valid,valid.__getitem__,issues)["bundled"])
            self.assertEqual(issues,[])
            for name in ("FFMpeg.EXE","plugins/avcodec-63.dll","EditorRuntime/Media/extra.txt",
                         "EditorRuntime/Media/External.json","Quickstart.en.md"):
                sample={**valid,name:b"unexpected"}
                with self.subTest(path=name),self.assertRaises(ValueError):
                    audit.media(sample,sample.__getitem__,[])

    def test_unity_portable_subset(self):
        unity = audit.unity
        required = {unity.NOTICE, *(unity.SITE + name for name in unity.ORIGINALS)}
        unity.check_subset(required)
        for missing in required:
            with self.subTest(path=missing), self.assertRaises(ValueError):
                unity.check_subset(required - {missing})
        for unexpected in ("Plugins/FMOD.DLL", "fmodstudio64.dll", "fmod_toolkit/__init__.py",
                           "pyfmodex-0.7.2.dist-info/METADATA","pyfmodex/system.py"):
            with self.subTest(path=unexpected), self.assertRaises(ValueError):
                unity.check_subset(required | {unexpected})

    def test_unreviewed_unity_files(self):
        for path in audit.unity.ORIGINALS:
            with self.subTest(path=path), self.assertRaises(ValueError):
                audit.unity.transform(path, b"changed dependency")

    def test_resource_baseline(self):
        import json
        expected=json.loads((audit.HERE/"release_resources.json").read_bytes())["files"]
        issues=[]
        self.assertEqual(audit.resource_comparison(expected,issues)["matches"],129)
        self.assertEqual(issues,[])
        actual=expected.copy()
        del actual["AnimationPlayer/UnityPlayer.dll"]
        nested=next(k for k in actual if k.endswith("/studio-fsr.bundle"))
        actual[nested]="0"*64
        actual["extra.PNG"]="1"*64
        self.assertTrue(audit.is_resource("extra.PNG"))
        diff=audit.resource_comparison(actual,issues)
        self.assertEqual(diff["missing"],["AnimationPlayer/UnityPlayer.dll"])
        self.assertEqual(diff["changed"],[nested])
        self.assertEqual(diff["added"],["extra.PNG"])
        self.assertEqual(issues,["RESOURCE_BASELINE_DIFFERENCE"])

    def test_exact(self):
        self.assertEqual(self.make({"x":b"hello"}),{"x":audit.sha(b"hello")})

    def test_changed(self):
        with self.assertRaises(ValueError):
            self.make({"x":b"x"},audit.sha(b"y")+"  x\n")

    def test_unlisted(self):
        with self.assertRaises(ValueError):
            self.make({"x":b"x"},"")

    def test_unsafe_or_ambiguous_path(self):
        for path in ["../y","A","/x","x\\y","x:y"]:
            with self.subTest(path=path),self.assertRaises(ValueError):
                self.make({"a":b"a",path:b"b"})

    def test_duplicate_line(self):
        with self.assertRaises(ValueError):
            self.make({"x":b"x"},(audit.sha(b"x")+"  x\n")*2)


class WheelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dist = "sample-1.dist-info"
        self.record = self.root / self.dist / "RECORD"
        self.record.parent.mkdir()
        self.metadata = self.dist + "/METADATA"
        self.sums = {ra.SITE+self.metadata:audit.sha(b"meta"), ra.SITE+"sample.py":audit.sha(b"original")}
        self.rows = "".join(f"{key[len(ra.SITE):]},sha256={base64.urlsafe_b64encode(bytes.fromhex(value)).decode().rstrip('=')},\n"
                            for key,value in self.sums.items()) + self.dist + "/RECORD,,\n"
        self.record.write_bytes(self.rows.encode())
        self.pins = self.root / "pins.json"
        self.pins.write_text(json.dumps({self.dist:audit.sha(self.record.read_bytes())}))
        mock = patch.object(ra,"RECORDS",self.pins)
        mock.start()
        self.addCleanup(mock.stop)

    def verify(self, transforms=None):
        self.issues = []
        return ra.check_distributions(self.sums,lambda k: self.fail(k),[self.root],self.issues,transforms or {})

    def test_exact_and_changed(self):
        self.assertEqual(self.verify()["matches"],2)
        self.assertFalse(self.issues)
        self.sums.pop(ra.SITE+self.metadata)
        self.sums[ra.SITE+"sample.py"] = audit.sha(b"edited")
        self.sums[ra.SITE+"hidden.py"] = audit.sha(b"added")
        diff = self.verify()
        self.assertEqual(diff["missing"],[self.metadata])
        self.assertEqual(diff["added"],["hidden.py"])
        self.assertEqual(diff["changed"],["sample.py"])
        self.assertIn("PYTHON_WHEEL_DIFFERENCE",self.issues)

    def test_pinned_input_and_output(self):
        pair = (audit.sha(b"original"),audit.sha(b"output"))
        self.sums[ra.SITE+"sample.py"] = pair[1]
        self.assertEqual(self.verify({"sample.py":pair})["matches"],2)
        self.assertFalse(self.issues)
        with self.assertRaises(ValueError):
            self.verify({"sample.py":pair[::-1]})
        self.assertEqual(self.verify({"sample.py":(pair[0],pair[0])})["changed"],["sample.py"])

    def test_untrusted_or_missing_record(self):
        self.record.write_bytes(b"edited")
        for missing in (False,True):
            if missing:
                self.record.unlink()
            self.assertFalse(self.verify()["records"][self.dist]["verified"])
            self.assertIn("PYTHON_WHEEL_REFERENCE "+self.dist,self.issues)

    def test_record_safety(self):
        for path in ("../escape","SAMPLE.py","C:/other","a//b","a\\b"):
            with self.subTest(path=path),self.assertRaisesRegex(ValueError,"Invalid wheel record path"):
                ra._record_entries(self.dist,(self.rows+path+",,\n").encode())
        with self.assertRaisesRegex(ValueError,"Missing SHA-256"):
            ra._record_entries(self.dist,(self.rows+"added.py,,\n").encode())


class BundledModTests(unittest.TestCase):
    @staticmethod
    def package(name, extra=False, **changes):
        buf = io.BytesIO()
        data = b"fixture"
        manifest = dict(format=1,sdk_api=1,game_build="11797782",id=name,version="1",
                        files=[dict(path="demo.txt",size=len(data),sha256=audit.sha(data))])
        manifest.update(changes)
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("manifest.json",json.dumps(manifest))
            z.writestr("payload/demo.txt",data)
            if extra:
                z.writestr("extra.dll",b"unlisted")
        return buf.getvalue()

    def test_embedded_mods(self):
        ids = ["local.svs."+s for s in ("studio.lua","graphics","heroes","extender")]
        files = {i+"-1.svsmod":self.package(i) for i in ids}
        def verify():
            return audit.packages({k:audit.sha(v) for k,v in files.items()},files.__getitem__,[],{})
        self.assertEqual(len(verify()),4)
        for changes in (dict(extra=True),dict(sdk_api=True),dict(game_build="other"),dict(format=0)):
            files[ids[0]+"-1.svsmod"] = self.package(ids[0],**changes)
            with self.subTest(change=changes),self.assertRaises(ValueError):
                verify()
        files[ids[0]+"-1.svsmod"] = self.package(ids[0])
        files["extra.SVSMOD"] = self.package(ids[0].upper())
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            verify()

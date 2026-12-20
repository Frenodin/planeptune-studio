import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from hero_editor import command,definition
from catalog import game_assets,sha
from stand import SOURCE,MANAGER,BUILD

HERO=dict(format=1,build=BUILD,id=15,prototype=1,name="Ирис",description="Проверка героя",
          crystal="#65CEEC",metal="#99AADD",decorateModel=True)

class HeroProjects(unittest.TestCase):
    def test_version_follows_packaged_content(self):
        from hero_editor import hero_version
        dep=[("local.svs.studio.heroes",">=1.17.1 <2.0.0")]
        data={"normal.svsanim":b"walk","hero15.json":b"{}"}
        auto=hero_version({},dep,data)
        self.assertRegex(auto,r"^1\.[1-9]\d{0,5}\.(?:0|[1-9]\d{0,5})$")
        self.assertEqual(auto,hero_version({"packageVersion":"","revision":"xxx"},dep,data))
        self.assertNotEqual(auto,hero_version({},dep,dict(data,**{"normal.svsanim":b"run"})))
        self.assertNotEqual(auto,hero_version({},[],data))
        self.assertEqual(hero_version({"packageVersion":"1.0.2"},dep,data),"1.0.2")
        for value in ("1.0", "1.00.0", "-1.0.0", "1.0.0/../../", "1.1000000.1", "v1.0.0", [], True, 0):
            with self.assertRaises(ValueError):
                hero_version({"packageVersion":value},dep,data)

    def test_form_routes(self):
        from hero_assets import check_routes
        from rebirth_rig import MAP
        joints=["Character1_"+k for k in MAP.values()]
        refs={k:dict(sha=k,address="a") for k in ("normalRig","hddRig","nextRig","extraRig0","extraRig1")}
        reports={k:dict(compatibility={"a":dict(joints=joints.copy())}) for k in refs}
        links=[dict(source=1,back=0),dict(source=2,back=2)]
        check_routes(links,refs,reports)
        check_routes([dict(source=-1,back=-1),dict(source=0,back=0)],refs,reports)
        for edit in (dict(source=3),dict(back=3),dict(source=-1),dict(back=True),dict(source=9)):
            with self.assertRaises(ValueError):
                check_routes([dict(links[0],**edit),links[1]],refs,reports)
        reports["extraRig0"]["compatibility"]["a"]["joints"].remove("Character1_LeftHand")
        with self.assertRaisesRegex(ValueError,"Character1_LeftHand"):check_routes(links,refs,reports)

    def test_lip_sync(self):
        import hashlib,io,wave
        from hero_media import lip_sync
        buf=io.BytesIO()
        with wave.open(buf,"wb") as w:
            w.setparams((1,2,22050,0,"NONE",""))
            w.writeframes(bytes(44100))
        data=buf.getvalue()
        slot="voice-0-302"
        media={slot:data}
        cue=dict(start=320,duration=180,level=3)
        tap=dict(start=500,duration=20,level=0)
        track=dict(sha=hashlib.sha256(data).hexdigest(),cues=[cue,tap])
        self.assertEqual(lip_sync(None,media),{})
        self.assertEqual(lip_sync({slot:track},media),{slot:track})
        for edit in (dict(level=False),dict(level=5),dict(duration=0),dict(start=519),
                     dict(start=480),dict(duration=520),dict(start=-20)):
            with self.assertRaises(ValueError):
                lip_sync({slot:dict(track,cues=[cue,dict(tap,**edit)])},media)
        with self.assertRaises(ValueError):lip_sync({slot:track},{slot:data+b"?"})
        with self.assertRaises(ValueError):lip_sync({slot:track},{})

    def test_definitions(self):
        with game_assets(SOURCE) as assets:
            for n in range(1,9):
                src,hero=definition(assets,dict(HERO,prototype=n))
                self.assertEqual(len(hero["prototypeUnlocks"]),27)
                self.assertNotEqual(src["base_model_num_"],src["trans_model_num_"])
            for edit in [dict(id=14),dict(id=100),dict(id=True),dict(name="  "),dict(prototype=9),dict(metal="11"),dict(build="0")]:
                with self.assertRaises(ValueError):
                    definition(assets,dict(HERO,**edit))
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            def run(verb,d=None):
                return command("hero-"+verb,SOURCE,MANAGER/"gui/bin",d,folder,folder/"out")
            self.assertFalse(run("list")["entries"])
            saved=run("save",HERO)
            with self.assertRaises(ValueError):
                run("save",dict(HERO,name="Another"))
            record=run("list")["entries"][0]
            self.assertEqual(record["revision"],saved["revision"])
            result=run("export",record)
            self.assertEqual(result["revision"],saved["revision"])
            self.assertEqual(len(result["files"]),4)
            with ZipFile(result["archive"]) as z:
                self.assertFalse(any(n.endswith(".dll") for n in z.namelist()))
                hero=json.loads(z.read("payload/BepInEx/plugins/StudioHeroes/Resources/hero15.json"))
                self.assertEqual(hero["name"],"Ирис")
                self.assertEqual(len(hero["prototypeUnlocks"]),27)
                self.assertNotEqual(z.read("payload/BepInEx/plugins/StudioHeroes/Resources/hero15-normal.png"),
                                    z.read("payload/BepInEx/plugins/StudioHeroes/Resources/hero15-hdd.png"))
            other=run("export",dict(HERO,id=16,prototype=2))
            self.assertEqual([sha(Path(p)) for p in result["files"][:3]],[sha(Path(p)) for p in other["files"][:3]])
            self.assertEqual(len(run("list")["entries"]),2)
    def test_import(self):
        from stand import MOD
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            def run(verb,d=None):
                return command("hero-"+verb,SOURCE,MANAGER/"gui/bin",d,folder,folder/"out")
            sets={}
            for name in ("Rouge","Shinku"):
                source=MOD/f"New Character/{name}/Playable/Output/Svs{name}/Resources/{name.lower()}.bundle"
                info=run("import",dict(path=str(source)))
                self.assertEqual(info["added"],source.stat().st_size)
                self.assertEqual(run("import",dict(path=str(source)))["added"],0)
                self.assertEqual(info["clips"],278 if name=="Rouge" else 0)
                self.assertEqual(info["sha"],sha(source))
                sets[name]=[]
                for m in info["models"]:
                    ref=dict(sha=info["sha"],address=m["address"],scale=1)
                    self.assertGreater(m["bones"],90)
                    scene=run("preview",ref)
                    self.assertTrue(scene["textures"] and scene["meshes"])
                    sets[name].append(ref)
            normal,hdd=sets["Rouge"]
            for edit in [dict(scale=5),dict(sha="../"),dict(address="missing")]:
                with self.assertRaises(ValueError):run("save",dict(HERO,normalRig=dict(normal,**edit)))
            result=run("export",dict(HERO,normalRig=normal,hddRig=dict(hdd,scale=1.3)))
            self.assertEqual(len(result["files"]),5)
            self.assertLess(result["size"],1000000)
            saved=run("list")["entries"][0]
            self.assertEqual(saved["hddRig"]["scale"],1.3)
            self.assertEqual(len(saved["rigs"]),1)
            with ZipFile(result["files"][3]) as z:
                self.assertIn(normal["sha"]+".bundle",z.namelist()[1])
            other=run("export",dict(saved,normalRig=sets["Shinku"][0]))
            self.assertEqual(len(other["files"]),6)
            self.assertEqual(len(list((folder/"Heroes/Assets").glob("*.bundle"))),2)
            (folder/"Heroes/Assets"/(normal["sha"]+".bundle")).write_bytes(b"bad")
            with self.assertRaises(ValueError):run("export",run("list")["entries"][0])
    def test_media(self):
        from stand import MOD
        import wave
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            def run(verb,d=None):
                return command("hero-"+verb,SOURCE,MANAGER/"gui/bin",d,folder,folder/"out")
            self.assertIn("302 DUNGEON_JUMP",run("list")["categories"])
            root=MOD/"New Character/Rouge/Playable/Output/SvsRouge/Resources"
            media={}
            for suffix in ("normal","hdd","card","hdd-card","damage","hdd-damage","dead","hdd-dead"):
                img=root/("rouge"+("-"+suffix if suffix!="normal" else "")+".png")
                media[suffix]=run("media",dict(path=str(img),slot=suffix))["sha"]
            audio=folder/"sample.wav"
            with wave.open(str(audio),"wb") as w:
                w.setparams((1,2,16000,0,"NONE",""))
                w.writeframes(bytes(3200))
            for bad in ("voice-1-000","voice-2-302","../normal"):
                with self.assertRaises(ValueError):run("media",dict(path=str(audio),slot=bad))
            slot="voice-1-302"
            media[slot]=run("media",dict(path=str(audio),slot=slot))["sha"]
            result=run("export",dict(HERO,media=media))
            self.assertEqual(run("list")["entries"][0]["media"],media)
            with ZipFile(result["archive"]) as z:
                leaf="payload/BepInEx/plugins/StudioHeroes/Resources/hero15"
                self.assertEqual(z.read(leaf+"-"+slot+".wav"),audio.read_bytes())
                self.assertEqual(z.read(leaf+"-hdd-dead.png"),(root/"rouge-hdd-dead.png").read_bytes())
                self.assertEqual(json.loads(z.read(leaf+".json"))["voices"],[dict(hdd=True,category=302)])


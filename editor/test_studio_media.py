import unittest
import tempfile
import json
from pathlib import Path
from zipfile import ZipFile

import studio_media as media
from catalog import game_assets
from stand import SOURCE,MANAGER


class MediaTests(unittest.TestCase):
    def setUp(self):
        session=game_assets(SOURCE)
        self.a=session.__enter__()
        self.addCleanup(session.__exit__,None,None,None)
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home=Path(folder.name)
        self.cue="000010230080001"

    def run_media(self,cmd,**options):
        request=dict(voice=self.cue,cmd=cmd)
        request.update(options)
        return media.command(self.a,MANAGER/"gui/bin",request,self.home,self.home/"output")

    def test_voice(self):
        first=self.run_media("play")
        self.assertAlmostEqual(first["seconds"],5.141,places=3)
        self.assertEqual(self.run_media("play")["path"],first["path"])
        self.assertFalse(first["changed"])
        self.assertEqual(self.run_media("play",english=True)["sha"],first["sha"])
        with self.assertRaises(ValueError):self.run_media("play",voice="0")
        with self.assertRaises(ValueError):self.run_media("import",path=first["path"])
        other=media.voice(self.a,"000010230080002",False)
        file=self.home/"new.hca"
        file.write_bytes(media.original(self.a,other))
        self.assertTrue(self.run_media("import",path=str(file))["changed"])
        self.assertEqual(self.run_media("play")["sha"],other[5])
        self.assertEqual(self.run_media("play",original=True)["sha"],first["sha"])
        result=self.run_media("export")
        with ZipFile(result["path"]) as z:
            folder="payload/BepInEx/plugins/StudioMedia/Resources/"
            paths=json.loads(z.read(folder+"paths.json"))
            self.assertEqual(paths,[first["inner"]])
            cpk=self.home/"copy.cpk"
            cpk.write_bytes(z.read(folder+"media.cpk"))
            self.assertEqual(media.Cpk(cpk).read(paths[0]),file.read_bytes())
        self.assertFalse(self.run_media("reset")["changed"])
        self.assertEqual(self.run_media("play")["sha"],first["sha"])
    def test_audio(self):
        rows=self.run_media("catalog")["rows"]
        bgm=[r for r in rows if r["kind"]=="music"]
        self.assertEqual(len(bgm),53)
        self.assertEqual(sum(r["kind"]=="sfx" for r in rows),444)
        self.assertGreater(self.run_media("play",inner=bgm[0]["inner"])["seconds"],1)
        bank=next(r["inner"] for r in rows if r["title"]=="SystemSE")
        clips=self.run_media("bank",inner=bank)["clips"]
        self.assertEqual(len(clips),43)
        self.assertIn("chainalert",next(r["title"] for r in clips if r["id"]==2))
        self.assertGreater(self.run_media("play",inner=bank,clip=2)["seconds"],.5)
        with self.assertRaises(ValueError):self.run_media("play",inner=bank,clip=9999)

    def test_movies(self):
        rows=[r for r in self.run_media("catalog")["rows"] if r["kind"]=="movie"]
        self.assertEqual(len(rows),12)
        def file(row):
            r=self.a.db.execute(media.QUERY+"where p.inner_path=?",(row["inner"],)).fetchone()
            return media.get_usm(self.a,r,self.home)
        original=rows[0]["inner"]
        with self.assertRaises(ValueError):self.run_media("import",inner=original,path=str(file(rows[1])))
        other=next(r for r in rows if "/EN/" in r["inner"] and r["inner"].endswith("/0001.usm"))
        path=file(other)
        self.assertTrue(self.run_media("import",inner=original,path=str(path))["changed"])
        target=self.run_media("play",inner=original)
        self.assertTrue(Path(target["path"]).stat().st_size>100000)
        self.assertTrue(target["changed"])
        result=self.run_media("export")
        with ZipFile(result["path"]) as z:
            self.assertGreater(z.getinfo("payload/BepInEx/plugins/StudioMedia/Resources/media.cpk").file_size,path.stat().st_size)
        self.assertFalse(self.run_media("reset",inner=original)["changed"])



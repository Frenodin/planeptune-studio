"""Media selection tests with inert files only."""
from pathlib import Path
import tempfile
import os
import unittest
from unittest.mock import patch
import studio_media


class ToolSelection(unittest.TestCase):
    def setUp(self):
        stack=tempfile.TemporaryDirectory()
        self.addCleanup(stack.cleanup)
        self.root=Path(stack.name).resolve()
        self.external=self.root/"Внешний комплект"
        self.bundled=self.root/"EditorRuntime"/"Media"
        for folder in (self.external,self.bundled):
            folder.mkdir(parents=True)
        for obj in (patch.object(studio_media,"MOD",self.root),
                    patch.dict(os.environ,{"PATH":str(self.external)},clear=True)):
            obj.start()
            self.addCleanup(obj.stop)

    def pair(self,folder):
        for name in ("ffmpeg.exe","ffprobe.exe"):
            (folder/name).touch()

    def both(self,folder):
        for name in ("ffmpeg","ffprobe"):
            self.assertEqual(studio_media.media_tool(name),str(folder/(name+".exe")))

    def test_priority(self):
        self.pair(self.external)
        self.both(self.external)
        self.pair(self.bundled)
        self.both(self.bundled)
        os.environ["SVS_EDITOR_MEDIA"]=str(self.external)
        self.both(self.external)

    def test_no_mixing(self):
        (self.bundled/"ffmpeg.exe").touch()
        (self.external/"ffprobe.exe").touch()
        with self.assertRaisesRegex(ValueError,"настройках"):studio_media.media_tool("ffmpeg")
        self.pair(self.external)
        self.both(self.external)

    def test_stale_explicit_directory(self):
        self.pair(self.external)
        os.environ["SVS_EDITOR_MEDIA"]=str(self.root/"missing")
        os.environ["SVS_EDITOR_LANG"]="en"
        with self.assertRaisesRegex(ValueError,"path settings"):studio_media.media_tool("ffprobe")

    def test_missing_tools(self):
        self.pair(self.external)
        os.environ["SVS_EDITOR_MEDIA"]=""
        with patch("studio_media.subprocess.run") as launch:
            with self.assertRaisesRegex(ValueError,"ffprobe.exe"):studio_media.ffmpeg([])
            launch.assert_not_called()

    def test_relative_path_is_ineligible(self):
        self.pair(self.external)
        os.environ["PATH"]=os.pathsep.join([".",self.external.name])
        with self.assertRaisesRegex(ValueError,"настройках"):studio_media.media_tool("ffmpeg")

    def test_reject_other_executable(self):
        self.pair(self.external)
        with self.assertRaises(ValueError):studio_media.media_tool("../example")

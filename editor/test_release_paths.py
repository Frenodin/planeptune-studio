"""Exercise an extracted portable and installed data tree without a game or an executable."""
import importlib.util
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch


class ReleasePaths(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.package = self.root / "Studio"
        self.script = self.package / "Tools/ModManager/editor/stand.py"
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(Path(__file__).with_name("stand.py"), self.script)
        (self.package / "Planeptune.portable").write_text("11797782", "ascii")

    def load(self, **env):
        spec = importlib.util.spec_from_file_location("stand_fixture", self.script)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, env, clear=True):
            spec.loader.exec_module(module)
        return module

    def test_english_defaults_both_languages(self):
        for installed in (False, True):
            data = (self.root if installed else self.package) / "UserData"
            for language in ("ru", "en"):
                env = {"SVS_STUDIO_INSTALL_DATA":str(data)} if installed else {}
                module = self.load(SVS_EDITOR_LANG=language, **env)
                self.assertEqual(module.RESOURCE_CACHE, data / "Cache/11797782")
                self.assertEqual(module.PROJECTS, data / "Workspace/Projects")
                self.assertEqual(module.CLIENT, data / "Workspace/Shared/client")
                self.assertEqual(module.SOURCE, data / "Workspace/Stand/client")
                doc = module.project_document(module.PROJECTS, "Skills", "Навыки", ".svsskills.json")
                self.assertEqual(doc, module.PROJECTS / "Skills/Skills.svsskills.json")
                with patch.dict(os.environ, env, clear=True):
                    self.assertEqual(module.export_folder(doc.parent / "Экспорт", "Skills"),
                                     data / "Workspace/Export/Skills")

    def test_keep_existing_workspace_and_custom_paths(self):
        for installed in (False, True):
            base = self.root / "UserData" if installed else self.package
            env = {"SVS_STUDIO_INSTALL_DATA":str(base)} if installed else {}
            projects = base / "Эксперименты/11797782/Редактор Нептун/Проекты"
            old = projects / "Навыки/Навыки.svsskills.json"
            old.parent.mkdir(parents=True)
            old.write_bytes(b"old")
            module = self.load(**env)
            self.assertEqual(module.PROJECTS, projects)
            self.assertEqual(module.project_document(projects,"Skills","Навыки",".svsskills.json"),old)
            custom = self.root / "External"
            self.assertEqual(self.load(SVS_EDITOR_PROJECTS=str(custom), **env).PROJECTS, custom)
            self.assertEqual(old.read_bytes(),b"old")
            self.assertFalse((projects / "Skills").exists())


if __name__ == "__main__":
    unittest.main()

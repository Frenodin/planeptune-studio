"""Tests of the unattended build gate. All inputs are local test data."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import build_project as runner
import workspace as ws


class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.dest = self.root / "Run-test"
        self.report = dict(project="Project.svsstudio.json", stage="verify", errors=[], output=None)
        self.sources = {"Heroes/15.svshero.json": "1"*64}

    def test_bad_output_has_document(self):
        (self.root / "hero.svsmod").write_bytes(b"damaged")
        entry = dict(path="hero.svsmod", sha256="0"*64, documents=list(self.sources))
        data = dict(format=1, build=ws.BUILD, sources=self.sources, files=[entry])
        (self.root / "project-output.json").write_text(json.dumps(data), "utf-8")
        problems = []
        runner.verify_output(self.root, self.sources, self.report, None,
                             lambda keys,msg:problems.append((keys,msg)))
        self.assertEqual(problems, [(list(self.sources), "SHA-256 · hero.svsmod")])

    def test_late_failure_leaves_only_report(self):
        def fail(project, game, work, report):
            (work / "Build").mkdir()
            self.assertFalse(self.dest.exists())
            raise ValueError("late error")
        with patch.object(runner, "build", fail):
            self.assertEqual(runner.run(None,None,self.dest,self.report,time.monotonic()),1)
        self.assertEqual(list(self.dest.iterdir()),[self.dest / "report.json"])
        self.assertEqual(json.loads((self.dest / "report.json").read_bytes())["exit_code"],1)

    def test_report_write_failure_does_not_publish(self):
        def build(project, game, work, report):
            (work / "Build").mkdir()
            return 0
        with patch.object(runner, "build", build), patch.object(json, "dump", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                runner.run(None,None,self.dest,self.report,time.monotonic())
        self.assertEqual(list(self.root.iterdir()),[])

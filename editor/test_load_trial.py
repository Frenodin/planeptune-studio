from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import load_trial as trial


class LoadTrialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.leg = Path(temp.name)
        self.log = self.leg/"quest-events.tsv"
        self.frames = self.leg/"frames-ms.txt"
        self.frames.write_text("16\n"*59+"80\n")
        (self.leg/"formation.png").touch()
        lines = ["event\tvalue", "battle.start\t1011", "load.plan\tstock=6|group=6|id=110|hp=288|level=1"]
        for i, point in enumerate(trial.points(6)):
            pos = ",".join(map(str, point))
            lines += [
                f"creature.arena\tbattle=1011|map=102001|locator=1|index={i}|unit={i}|local={pos}|world={pos}|convert={pos}|char=110|hp=288",
                f"creature.init\tunit={i}|char=110|position={pos}|body={10+i}",
                f"load.actor\tunit={i}|body={10+i}|root={20+i}|mesh=True|visible={i!=5}",
            ]
        lines += ["load.sample\tcount=6|ready=6|visible=5|frames=60", "load.end\t6"]
        self.log.write_text("\n".join(lines))

    def test_allowed_groups(self):
        for size in (1, 6, 12, 30):
            self.assertEqual(len(set(map(tuple, trial.points(size)))), size)
        for size in (True, 1.0, "30", 0, 7, 31):
            self.assertRaises(ValueError, trial.points, size)

    def test_visibility_distinct_from_loaded(self):
        result = trial.inspect_trial(self.leg,6)
        self.assertEqual((result["ready"],result["visible"],result["maxError"]), (6,5,0))
        self.assertEqual((result["median"],result["p95"],result["worst"]), (16,16,80))
        self.assertFalse(result["confirmed"])

    def test_drift(self):
        self.log.write_text(self.log.read_text().replace("position=-4.0,", "position=-5.0,"))
        self.assertEqual(trial.inspect_trial(self.leg,6)["maxError"],1.0)

    def test_missing_or_mismatched_event(self):
        source = self.log.read_text()
        for a,b in (("root=21","root=20"),("load.end","lost"),("hp=288","hp=300"),("count=6","count=1")):
            self.log.write_text(source.replace(a,b))
            self.assertRaises(ValueError,trial.inspect_trial,self.leg,6)

    def test_bad_frames(self):
        for sample in ("nan","inf","0","-1",""):
            self.frames.write_text("16\n"*59+sample)
            self.assertRaises(ValueError,trial.inspect_trial,self.leg,6)

    def test_retry_only_before_launch(self):
        with patch.object(trial,"CLIENT",self.leg), patch.object(trial,"install_trial",side_effect=[PermissionError(),None]) as install, patch.object(trial,"restore_trial") as restore:
            trial.install_observer(self.leg,self.log,None)
            self.assertEqual(install.call_count,2)
            restore.assert_called_once()

    def test_refuse_external_edit_and_skip_identical(self):
        with patch.object(trial,"CLIENT",self.leg), patch.object(trial,"OBSERVER",self.log.name), patch.object(trial,"install_trial",side_effect=PermissionError()) as install, patch.object(trial,"restore_trial"):
            trial.install_observer(self.leg,self.log,trial.sha(self.log))
            install.assert_not_called()
            self.assertRaises(ValueError,trial.install_observer,self.leg,self.frames,None)
            install.assert_called_once()

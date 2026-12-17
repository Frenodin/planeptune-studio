import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import skill_battle as battle
from catalog import game_assets
from skill_editor import save_skill
from stand import SOURCE


class SkillBattleTests(unittest.TestCase):
    def test_only_saved_grants_at_a_valid_level_can_enter(self):
        with game_assets(SOURCE) as assets, tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"skills.json"
            for skill,level in ((2011,31),(2051,32)):
                with self.assertRaises(ValueError):
                    battle.plan(assets,path,skill,dict(hero=1,level=99))
                save_skill(assets,path,skill,dict(expected={},edits={},expectedAssignments={},assignments={"1":level}))
                trial = battle.plan(assets,path,skill,dict(hero=1,level=level))
                self.assertEqual((trial["learnLevel"],trial["type"],trial["opponent"]),(level,1 if skill==2011 else 4,110))
                self.assertEqual(battle.plan(assets,path,skill,dict(hero=2,level=1))["learnLevel"],1)
                for bad in (level-1,100,False,31.5):
                    with self.subTest(level=bad), self.assertRaises(ValueError):
                        battle.plan(assets,path,skill,dict(hero=1,level=bad))

    def test_evidence_requires_the_exact_hero_skill_target_and_first_real_effect(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"quest-events.tsv"
            def write(events):
                with path.open("w",encoding="utf-8",newline="") as out:
                    csv_out=csv.writer(out,delimiter="\t")
                    csv_out.writerow(("frame","event","value"))
                    for frame,(name,values) in enumerate(events):
                        csv_out.writerow((frame,"assigned."+name,"|".join(f"{k}={v}" for k,v in values.items())))
            for skill,typ in ((2011,1),(2051,4)):
                wanted=dict(hero=1,skill=skill,level=32,learnLevel=32,unlock=1_000_001+10*skill,type=typ,effect=0,targetType=2,opponent=110)
                cast=dict(unit=7,hero=1,skill=skill)
                actual=dict(**cast,level=32,target=110,victim=9,hp0=288,hp1=0,kind="hit",count=1)
                start=[("learned",{k:wanted[k] for k in ("hero","level","skill","unlock","learnLevel")}),
                       ("arena",dict(hero=1,level=32,unit=7,equipped=skill,enemy=110,victim=9,enemyLevel=1,hp=288,enemies=1)),
                       ("command",dict(**cast,type=typ)),("selected",dict(**cast,action="native"))]
                write(start+[("applied",actual)])
                self.assertEqual(battle.verify(path,wanted)["targetInstance"],9)
                for key,value in (("unit",8),("hero",2),("level",31),("skill",1011),("target",111),("victim",8),("hp1",288),("hp0",200),("count",2)):
                    write(start+[("applied",{**actual,key:value})])
                    with self.subTest(skill=skill,key=key), self.assertRaises(ValueError):
                        battle.verify(path,wanted)
                for invalid in (start, start+[("applied",actual)]*2, start[:2]+[start[3],start[2],("applied",actual)]):
                    write(invalid)
                    with self.assertRaises(ValueError):
                        battle.verify(path,wanted)

    def test_recovery_keeps_unexpected_files_and_journal_until_reviewed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run = root/"Runs/20261204T000000Z-000001"
            journal = root/"journal.json"
            plugin = root/"input.dll"
            plugin.write_bytes(b"trial")
            with patch.multiple(battle, WORK=root, CLIENT=root/"client", JOURNAL=journal):
                battle.install_trial(run,{battle.ADAPTER+"StudioSkillAssignments.dll":plugin})
                extra = battle.CLIENT/battle.ADAPTER/"Name clash.dll"
                extra.write_bytes(b"unknown")
                with self.assertRaisesRegex(ValueError,"Name clash"):
                    battle.restore_trial()
                self.assertTrue(journal.exists())
                self.assertEqual(extra.read_bytes(),b"unknown")
                extra.rename(root/extra.name)
                battle.restore_trial()
                self.assertFalse(journal.exists())
                self.assertFalse(extra.parent.exists())

    def test_interrupted_install_restores_the_original_bundle_and_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            client = root/"client"
            journal = root/"skill-trial-install.json"
            run = root/"Runs/20261204T000000Z-000001"
            sources = {}
            for rel in battle.TRIAL_FILES:
                src=root/"incoming"/rel
                src.parent.mkdir(parents=True,exist_ok=True)
                src.write_bytes(("trial "+rel).encode())
                sources[rel]=src
            for rel in (battle.DATABASE,battle.OBSERVER):
                dst=client/rel
                dst.parent.mkdir(parents=True,exist_ok=True)
                dst.write_bytes(("old "+rel).encode())
            with patch.multiple(battle, WORK=root, CLIENT=client, JOURNAL=journal):
                battle.install_trial(run,sources)
                self.assertTrue(journal.is_file())
                with self.assertRaises(ValueError):battle.install_trial(run,sources)
                for rel in sources:
                    self.assertEqual((client/rel).read_bytes(),sources[rel].read_bytes())
                # Recovery also succeeds if a previous recovery already restored one file.
                (client/battle.OBSERVER).write_bytes((run/"before"/battle.OBSERVER).read_bytes())
                battle.restore_trial()
                battle.restore_trial()
                self.assertFalse((client/battle.ADAPTER).exists() or journal.exists())
                for rel in (battle.DATABASE,battle.OBSERVER):
                    self.assertEqual((client/rel).read_bytes(),("old "+rel).encode())

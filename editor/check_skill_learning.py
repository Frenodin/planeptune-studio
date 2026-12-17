"""Verify exported DbUnlock thresholds with the PC game's own level-up code, outside combat."""
import csv
import json
import msvcrt
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from battle import files, recover_slot, run_client
from catalog import game_assets, sha
from editor import atomic, json_bytes
from skill_editor import export_skills, save_skill
from stand import BUILD, CLIENT, FIXTURE, MANAGER, MOD, SOURCE, WORK, prepare


def check():
    with (WORK / "battle.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        prepare()
        recover_slot()
        run = WORK / "Runs" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:6])
        run.mkdir(parents=True)
        fixture = json.loads((FIXTURE / "Sources/stock-slot.json").read_text("utf-8-sig"))
        plugins = CLIENT / "BepInEx/plugins"
        redirect = next(p["sha256"] for p in fixture["plugins"] if p["file"] == "SvsStandSaves.dll")
        if sha(plugins / "SvsStandSaves.dll") != redirect:
            raise ValueError("Isolated profile is unavailable")
        project = run / "Навыки.svsskills.json"
        with game_assets(SOURCE) as assets:
            for number, level in ((2011,31),(2051,32)):
                save_skill(assets, project, number, dict(expected={}, edits={}, expectedAssignments={}, assignments={"1":level}))
            exported = export_skills(assets, project)
        library = CLIENT / exported["bundle"]
        added = plugins / "StudioLearningProbe.dll"
        if sha(library) != sha(SOURCE / exported["bundle"]) or added.exists():
            raise ValueError("The test client's database or probe is already in use")
        compile_probe = ("& $args[0] -Client $args[1] -Output $args[2] -PackageSource $args[3] "
                         "-Name StudioLearningProbe -CoreDll $args[4] -AdditionalReference @($args[5],$args[6])")
        subprocess.run([shutil.which("pwsh") or "pwsh", "-NoProfile", "-CommandWithArgs", compile_probe,
                        MOD / "SDK/1.0.0/Build.ps1", CLIENT, run, MANAGER / "fixtures/SkillLearning",
                        FIXTURE / "Packages/SvsExtender/SvsExtender.dll", CLIENT / "BepInEx/interop/Assembly-CSharp.dll",
                        CLIENT / "dotnet/System.IO.FileSystem.dll"], check=True)
        def player_data():
            cloud = Path(fixture["remote_path"])
            return files(Path(fixture["real_root"]), "*.sav"), sha(cloud) if cloud.exists() else None
        before = player_data()
        original = library.read_bytes()
        log = run / "Уровни.tsv"
        try:
            atomic(library, (Path(exported["path"]) / exported["bundle"]).read_bytes())
            atomic(added, (run / added.name).read_bytes())
            run_client(run, "mod", fixture, dict(SVS_AUDIT_QUEST="load", SVS_STAND_FOREST_TASK="",
                                                  SVS_EDITOR_LEARNING_LOG=str(log)), 100)
        finally:
            atomic(library, original)
            added.unlink(missing_ok=True)
        with log.open(encoding="utf-8-sig") as src:
            observed = list(csv.DictReader(src, delimiter="\t"))
        neptune = [r for r in observed if r["hero"] == "1"]
        assert [int(r["level"]) for r in neptune] == list(range(1,33))
        assert all((r["uppercut"] == "True") == (int(r["level"]) >= 31) and
                   (r["exe"] == "True") == (int(r["level"]) >= 32) for r in neptune)
        assert observed[0] == dict(hero="2", level="1", uppercut="True", exe="True")
        assert before == player_data() and sha(library) == sha(SOURCE / exported["bundle"]) and not added.exists()
        report = run / "Проверка уровня.json"
        atomic(report, json_bytes(dict(build=BUILD, nativeMethod="DbCharaSaveAccessor.LevelUpUnlock", uppercut=2011,
                                       exe=2051, levels=observed, repeatedLevelWithoutDuplicates=True,
                                       recruitmentLevel=30, learnedAfterRecruitmentAt=31,
                                       battleStarted=False, privateClientRestored=True, playerSavesIntact=True)))
        return report


if __name__ == "__main__":
    print(check())

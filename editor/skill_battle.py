"""Run one assigned skill through the private game's battle input, collision and effect pipeline."""
import csv
import json
import msvcrt
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from battle import files, progress, recover_slot, run_client
from catalog import game_assets, sha
from editor import atomic, json_bytes
from editor_text import tr
from skill_editor import document, export_skills, skill_rows, snapshot
from skill_unlocks import assignable
from stand import BUILD, CLIENT, FIXTURE, SOURCE, WORK, prepare

JOURNAL = WORK / "skill-trial-install.json"
DATABASE = "neptunia-sisters-vs-sisters_Data/StreamingAssets/aa/StandaloneWindows64/database_object_assets_all.bundle"
OBSERVER = "BepInEx/plugins/SvsRouteAudit.dll"
ADAPTER = "BepInEx/plugins/StudioSkillAssignments/"
TRIAL_FILES = {DATABASE, OBSERVER, ADAPTER+"StudioSkillAssignments.dll", ADAPTER+"assignments.json"}


def plan(assets, project, number, request):
    rows = skill_rows(assets)
    if number not in rows or not assignable(rows[number]):
        raise ValueError(tr("Эту запись нельзя применить в бою.", "This record cannot be used in battle."))
    hero, level = request.get("hero"), request.get("level")
    state = snapshot(assets, project, number)
    grant = next((g for g in state["unlocks"] if type(hero) is int and g["hero"]==hero), None)
    if grant is None:
        raise ValueError(tr("Сначала сохраните назначение навыка этому герою.", "Save this hero's skill assignment first."))
    character = next(r for r in assets.rows("DbCharaPlayer")[1] if r["id_"]==hero)
    levels = {r["id_"] for r in assets.rows(f"DbCharaLevelUp_{character['status_table_id_']:05}")[1]}
    if type(level) is not int or level not in levels or level < grant["level"]:
        raise ValueError(tr("Допустимый уровень героя", "Valid hero level") + f" · {grant['level']}–{max(levels)}")
    row = {**rows[number], **state["edits"]}
    return dict(hero=hero, level=level, skill=number, unlock=grant["id"], learnLevel=grant["level"],
                type=row["skill_type_"], effect=row["skill_effect_"], targetType=row["skill_effect_target_"], opponent=110)


def restore_trial():
    if not JOURNAL.exists():
        return
    data = json.loads(JOURNAL.read_bytes())
    if not re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{6}", data["run"]) or not set(data["files"]) <= TRIAL_FILES:
        raise ValueError("Invalid skill trial journal")
    saved = WORK / "Runs" / data["run"] / "before"
    for rel, hashes in data["files"].items():
        target = CLIENT / rel
        current = sha(target) if target.is_file() else None
        if current == hashes["before"]:
            continue
        if current != hashes["trial"]:
            raise ValueError(tr("Во время проверки изменился файл стенда", "A test client file changed during the run") + f" · {rel}")
        if hashes["before"] is None:
            target.unlink()
        else:
            backup = saved / rel
            if sha(backup) != hashes["before"]:
                raise ValueError(f"Trial backup · {rel}")
            atomic(target, backup.read_bytes())
            if sha(target)!=hashes["before"]:
                raise OSError(f"Trial file restoration · {rel}")
    if data["newAdapterDirectory"]:
        folder = CLIENT / ADAPTER
        if folder.is_dir():
            extra = next(folder.iterdir(), None)
            if extra is not None:
                raise ValueError(tr("После проверки в папке плагина остался посторонний файл. Проверьте его и повторите восстановление",
                                    "Unexpected file in the trial plugin folder. Review it and retry recovery") + f" · {extra}")
            folder.rmdir()
    JOURNAL.unlink()


def install_trial(run, sources):
    if JOURNAL.exists():
        raise ValueError(tr("Восстановите предыдущую проверку стенда.", "Recover the previous stand trial first."))
    records = {}
    for rel, src in sources.items():
        if rel not in TRIAL_FILES:
            raise ValueError(f"Unexpected skill export · {rel}")
        dst = CLIENT / rel
        prior = sha(dst) if dst.is_file() else None
        if prior is not None:
            atomic(run / "before" / rel, dst.read_bytes())
        records[rel] = dict(before=prior, trial=sha(src))
    atomic(JOURNAL,json_bytes(dict(run=run.name, files=records, newAdapterDirectory=any(k.startswith(ADAPTER) for k in sources) and not (CLIENT/ADAPTER).exists())))
    for rel, src in sources.items():
        atomic(CLIENT / rel, src.read_bytes())


def verify(events, wanted):
    with events.open(encoding="utf-8-sig",newline="") as stream:
        rows = list(csv.DictReader(stream,delimiter="\t"))
    stages = ("learned","arena","command","selected","applied")
    observed = [r for r in rows if r["event"].startswith("assigned.")]
    if [r["event"] for r in observed]!=["assigned."+s for s in stages]:
        raise ValueError(tr("Игра не подтвердила полную последовательность применения приёма.",
                            "The game did not confirm the entire skill execution."))
    frames = [int(r["frame"]) for r in observed]
    if frames!=sorted(frames):
        raise ValueError("Skill event order")
    learned,arena,cmd,cast,hit = (dict(pair.split("=",1) for pair in r["value"].split("|")) for r in observed)
    def require(data, **expected):
        for key,value in expected.items():
            if data.get(key)!=str(value):
                raise ValueError(tr("Данные боя не совпали с настройками", "Battle evidence did not match the setup") + f" · {key} {data.get(key)} / {value}")
    require(learned, **{k:wanted[k] for k in ("hero","level","skill","unlock","learnLevel")})
    require(arena, hero=wanted["hero"],level=wanted["level"],equipped=wanted["skill"],enemy=110,enemyLevel=1,hp=288,enemies=1)
    for row in (cmd,cast,hit):
        require(row,hero=wanted["hero"],unit=arena["unit"],skill=wanted["skill"])
    require(cmd,type=wanted["type"])
    kind = {0:"hit",1:"heal",2:"revive",3:"status",4:"status"}[wanted["effect"]]
    require(hit,kind=kind,level=wanted["level"],count=1)
    target, hp0, hp1 = (int(hit[k]) for k in ("target","hp0","hp1"))
    if wanted["targetType"]==2:
        require(hit,target=110,victim=arena["victim"])
        if kind=="hit":
            require(hit,hp0=288)
    elif wanted["targetType"]==0:
        require(hit,target=wanted["hero"],victim=arena["unit"])
    elif wanted["targetType"]==1 and target not in {wanted["hero"],5 if wanted["hero"]!=5 else 1}:
        raise ValueError(tr("Эффект применён к другому персонажу.", "Effect was applied to a different character."))
    if not {"hit":0<=hp1<hp0,"heal":hp1>hp0,"revive":hp1>hp0==0,"status":True}[kind]:
        raise ValueError(tr("Попадание или эффект не совпали с настройками проверки.", "The hit or effect does not match the requested test."))
    return dict(**wanted, kind=kind, count=1, target=target, hpBefore=hp0, hpAfter=hp1, frame=frames[-1],
                actorInstance=int(arena["unit"]), targetInstance=int(hit["victim"]), action=cast["action"])


def verify_slot(leg):
    seed = json.loads((leg/"process.json").read_bytes())["seed"]
    manual = [Path(p) for p in seed if Path(p).parent.name=="SAVELIST"]
    with (leg/"quest-events.tsv").open(encoding="utf-8-sig",newline="") as stream:
        loaded = [Path(r["value"]).resolve() for r in csv.DictReader(stream,delimiter="\t") if r["event"]=="slot.read"]
    if len(manual)!=1 or loaded!=[(CLIENT/"test-saves-benchmark"/manual[0]).resolve()]:
        raise ValueError(tr("Игра не подтвердила загрузку тестового слота.", "The game did not confirm loading the isolated slot."))


def run(game, project, number, request, bin_dir):
    WORK.mkdir(parents=True,exist_ok=True)
    with (WORK/"battle.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as error:
            raise ValueError(tr("В редакторе уже запущена игровая проверка.", "Another game test is running.")) from error
        prepare()
        recover_slot()
        tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:6]
        run_dir = WORK / "Runs" / tag
        project_copy = run_dir / "Skills.svsskills.json"
        doc = document(project)
        atomic(project_copy,json_bytes(doc))
        with game_assets(game) as assets:
            wanted = plan(assets,project_copy,number,request)
            sources = {OBSERVER:bin_dir / "Editor/SvsRouteAudit.dll"}
            if doc["skills"] or doc["assignments"]:
                exported = Path(export_skills(assets,project_copy,bin_dir)["path"])
                sources.update({p.relative_to(exported).as_posix():p for p in exported.rglob("*") if p.is_file()})
            if sha(game/DATABASE)!=sha(CLIENT/DATABASE) or (FIXTURE.parent!=CLIENT and sha(CLIENT/DATABASE)!=sha(SOURCE/DATABASE)):
                raise ValueError(tr("Игровая база стенда отличается от исходной.", "The test database differs from its source."))
        fixture=json.loads((FIXTURE/"Sources/stock-slot.json").read_text("utf-8-sig"))
        redirect=next(p["sha256"] for p in fixture["plugins"] if p["file"]=="SvsStandSaves.dll")
        if sha(CLIENT/"BepInEx/plugins/SvsStandSaves.dll")!=redirect:
            raise ValueError(tr("Не удалось проверить изоляцию игрового слота.", "Could not verify test save isolation."))
        def player_data():
            cloud=Path(fixture["remote_path"])
            return files(Path(fixture["real_root"]),"*.sav"), sha(cloud) if cloud.exists() else None
        prior=player_data()
        try:
            try:
                install_trial(run_dir,sources)
                progress("Ожидаем первое применение приёма в игре.",
                         "Waiting for the first application in game.")
                settings=dict(SVS_AUDIT_PLACEMENT="1",SVS_AUDIT_PLACEMENT_MAP="101001",SVS_AUDIT_PLACEMENT_BATTLE="11",
                              SVS_AUDIT_PLACEMENT_LOCATOR="1",SVS_EDITOR_SKILL_ID=str(number),SVS_EDITOR_SKILL_HERO=str(wanted["hero"]),
                              SVS_EDITOR_SKILL_LEVEL=str(wanted["level"]),SVS_EDITOR_SKILL_UNLOCK=str(wanted["unlock"]))
                leg=run_client(run_dir,"mod",fixture,settings,100)
                verify_slot(leg)
                result=verify(leg/"quest-events.tsv",wanted)
            finally:
                restore_trial()
                if prior!=player_data():
                    raise ValueError(tr("Контрольная сумма сохранений изменилась.", "Player save checksum changed."))
            photo=leg/"Первое применение.png"
            report=run_dir/"result.json"
            result.update(build=BUILD,report=str(report),photo=str(photo) if photo.is_file() else None,
                          events=str(leg/"quest-events.tsv"),playerSavesMatch=True,restored=True)
            atomic(report,json_bytes(result))
            return result
        except Exception as error:
            message=str(error)
            trace=run_dir/"mod/dialogue.tsv"
            if trace.is_file():
                with trace.open(encoding="utf-8-sig",newline="") as stream:
                    failure=next((r["detail"] for r in csv.DictReader(stream,delimiter="\t") if r["event"]=="failure"),None)
                if failure:
                    message+="\n"+failure.split("   at ")[0]
            atomic(run_dir/"error.txt",message.encode("utf-8"))
            raise ValueError(f"{message}\n{run_dir}") from error

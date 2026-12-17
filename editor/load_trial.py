"""Stand-only load trial. Never extend the slots in an exported encounter."""
import csv
import json
import math
import msvcrt
import statistics
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from battle import files, recover_slot, run_client
from editor import atomic, json_bytes, sha
from editor_text import tr
from skill_battle import DATABASE, OBSERVER, install_trial, restore_trial, verify_slot
from stand import BUILD, CLIENT, DATA, FIXTURE, WORK, prepare

SIZES = (1, 6, 12, 30)


def points(count):
    if type(count) is not int or count not in SIZES:
        raise ValueError(tr("Размер контрольной группы", "Trial size") + " · 1 / 6 / 12 / 30")
    cols = min(6, count)
    return [[round((i % cols - (cols-1)/2)*1.6, 3), 0, round(1+i//cols*1.45, 3)] for i in range(count)]


def inspect_trial(leg, count):
    expected = points(count)
    with (leg / "quest-events.tsv").open(encoding="utf-8-sig", newline="") as stream:
        events = list(csv.DictReader(stream, delimiter="\t"))
    def values(kind):
        return [r["value"] for r in events if r["event"] == kind]
    def fields(kind):
        return [dict(s.split("=", 1) for s in v.split("|") if "=" in s) for v in values(kind)]
    def xyz(value):
        result = [float(t) for t in value.split(",")]
        if len(result) != 3 or not all(map(math.isfinite, result)):
            raise ValueError(value)
        return result

    if (len(values("battle.start")) != 1 or values("load.end") != [str(count)]
            or not (leg/"formation.png").is_file() or len(fields("load.sample")) != 1):
        raise ValueError(tr("Неполный замер встречи", "Incomplete load trial"))
    plan, = fields("load.plan")
    if plan != dict(stock="6", group=str(count), id="110", hp="288", level="1"):
        raise ValueError("load.plan")
    roster = fields("creature.arena")
    initial = fields("creature.init")
    actors = fields("load.actor")
    sample, = fields("load.sample")
    if len(roster) != count or len(initial) != count or len(actors) != count:
        raise ValueError(f"{count} · roster {len(roster)} · init {len(initial)} · actors {len(actors)}")
    init = {v["unit"]:v for v in initial}
    final = {v["unit"]:v for v in actors}
    if (len(init)!=count or set(init)!=set(final) or len({v["body"] for v in actors})!=count
            or len({v["root"] for v in actors})!=count or len({v["unit"] for v in roster})!=count):
        raise ValueError(tr("Повтор экземпляра", "Duplicate instance"))
    rows = []
    for i, unit in enumerate(sorted(roster,key=lambda u:int(u["index"]))):
        key = unit["unit"]
        start, actor = init[key], final[key]
        local, world = xyz(unit["local"]), xyz(unit["world"])
        actual = xyz(start["position"])
        if (unit["battle"]!="1011" or unit["map"]!="102001" or unit["locator"]!="1" or int(unit["index"])!=i or
                unit["char"]!="110" or start["char"]!="110" or unit["hp"]!="288" or actor["body"]!=start["body"]):
            raise ValueError(f"slot {i+1} · {key}")
        delta = max(math.dist(local,expected[i]),math.dist(world,xyz(unit["convert"])),math.dist(actual,world))
        rows.append(dict(slot=i+1,unit=int(key),point=local,world=world,spawn=actual,error=round(delta,5),
                         mesh=actor["mesh"]=="True",visible=actor["visible"]=="True"))
    durations = [float(v) for v in (leg/"frames-ms.txt").read_text("utf-8-sig").splitlines()]
    if len(durations)!=60 or not all(math.isfinite(v) and v>0 for v in durations):
        raise ValueError("frame times")
    ready=sum(r["mesh"] for r in rows)
    visible=sum(r["visible"] for r in rows)
    if (int(sample["count"]),int(sample["ready"]),int(sample["visible"]),int(sample["frames"]))!=(count,ready,visible,len(durations)):
        raise ValueError("load.sample")
    position_error=max(r["error"] for r in rows)
    return dict(group=count,stock=6,extended=count>6,ready=ready,visible=visible,frames=len(durations),
                median=round(statistics.median(durations),3),p95=sorted(durations)[56],worst=max(durations),
                maxError=position_error,actors=rows,confirmed=ready==visible==count and position_error<=.05)


def install_observer(folder, observer, previous):
    """Retry only preparation, never a game run, while holding the shared stand lock."""
    target = CLIENT / OBSERVER
    if previous == sha(observer) and target.is_file() and sha(target) == previous:
        return
    try:
        install_trial(folder, {OBSERVER: observer})
    except PermissionError:
        # Windows can keep the DLL mapped longer than atomic's bounded wait.
        restore_trial()
        if (sha(target) if target.is_file() else None) != previous:
            raise ValueError(tr("Файл стенда изменился", "Stand file changed") + " · " + OBSERVER)
        install_trial(folder, {OBSERVER: observer})


def run(game, bin_dir, count):
    placement=points(count)
    WORK.mkdir(exist_ok=True, parents=True)
    with (WORK/"battle.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ValueError(tr("Стенд занят", "Stand busy")) from exc
        prepare()
        recover_slot()
        fixture=json.loads((FIXTURE/"Sources/stock-slot.json").read_text("utf-8-sig"))
        plugins=CLIENT/"BepInEx/plugins"
        if (sha(CLIENT/DATABASE)!=sha(game/DATABASE) or
                sha(plugins/"SvsStandSaves.dll")!=next(p["sha256"] for p in fixture["plugins"] if p["file"]=="SvsStandSaves.dll")):
            raise ValueError(tr("Проверьте сборку и изоляцию сохранений", "Check build and save isolation"))
        def state():
            cloud=Path(fixture["remote_path"])
            return dict(plugins=files(plugins,"*"),config=files(CLIENT/"BepInEx/config","*"),
                        saves=files(Path(fixture["real_root"]),"*.sav"),cloud=sha(cloud) if cloud.exists() else None,
                        assembly=sha(CLIENT/"GameAssembly.dll"),database=sha(CLIENT/DATABASE),
                        metadata=sha(CLIENT/DATA/"il2cpp_data/Metadata/global-metadata.dat"))
        before=state()
        if set(before["plugins"])-{"SvsFix.dll","SvsStandSaves.dll","SvsRouteAudit.dll"}:
            raise ValueError(tr("Нужен стенд без дополнительных модов", "A clean stand is required"))
        tag=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:6]
        folder=WORK/"Runs"/tag
        folder.mkdir(parents=True)
        atomic(folder/"plan.json",json_bytes(dict(build=BUILD,points=placement,enemy=110)))
        observer=bin_dir/"Editor/SvsRouteAudit.dll"
        try:
            try:
                install_observer(folder, observer, before["plugins"].get(Path(OBSERVER).name))
                settings=dict(SVS_AUDIT_LOAD_SIZE=str(count),SVS_AUDIT_CREATURE="1",SVS_AUDIT_CREATURE_ID="110",
                              SVS_AUDIT_ENEMY_SOURCE="110",SVS_AUDIT_HERO_SOURCE="",SVS_AUDIT_PLACEMENT="1",
                              SVS_AUDIT_PLACEMENT_MAP="102001",SVS_AUDIT_PLACEMENT_BATTLE="1011",SVS_AUDIT_PLACEMENT_LOCATOR="1")
                leg=run_client(folder,"mod",fixture,settings,100)
                verify_slot(leg)
                result=inspect_trial(leg,count)
            finally:
                restore_trial()
                after=state()
                checks={k:before[k]==after[k] for k in before}
                checks["slotReturned"]=not (CLIENT/"test-saves-benchmark").exists()
                atomic(folder/"restore.json",json_bytes(checks))
                if not all(checks.values()):
                    raise ValueError(tr("Проверьте откат стенда", "Check stand rollback"))
            result.update(build=BUILD,assembly=before["assembly"],observer=sha(observer),restored=True,
                          report=str(folder/"result.json"),photo=str(leg/"formation.png"))
            atomic(folder/"result.json",json_bytes(result))
            return result
        except Exception as exc:
            atomic(folder/"error.txt",str(exc).encode("utf-8"))
            raise ValueError(f"{exc}\n{folder}") from exc

def history():
    """Only show completed runs for the currently installed stand build."""
    import re
    from stand import MARKER
    if not (CLIENT/MARKER).is_file() or (CLIENT/MARKER).read_text("ascii").strip()!=BUILD:
        return dict(runs=[])
    assembly=sha(CLIENT/"GameAssembly.dll")
    result=[]
    root=WORK/"Runs"
    if root.is_dir():
        for directory in sorted(root.iterdir(), reverse=True):
            if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{6}",directory.name):
                continue
            if (not (directory/"plan.json").is_file() or not (directory/"result.json").is_file()
                    or not (directory/"mod/frames-ms.txt").is_file()):
                continue
            try:
                data=json.loads((directory/"result.json").read_bytes())
                if (data.get("build")!=BUILD or data.get("assembly")!=assembly or data.get("restored") is not True
                        or data.get("group") not in SIZES or not (directory/"mod/formation.png").is_file()):
                    continue
                data["report"]=str(directory/"result.json")
                data["photo"]=str(directory/"mod/formation.png")
                data["tag"]=directory.name
                result.append({k:data[k] for k in ("tag","report","photo","group","ready","visible","median","p95",
                                                  "worst","maxError","confirmed","frames","build","restored")})
                if len(result)>=24:
                    break
            except (KeyError, OSError, AttributeError, ValueError):
                continue
    return dict(runs=result)


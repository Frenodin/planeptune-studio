"""Local compatibility stamps and editor journal. The game directory is read only."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing

from stand import RESOURCE_CACHE, DATA,BUILD,MOD,PROJECTS
from editor_text import tr
from catalog import sha, localized_bundle, LOCALIZED_TALK

BASE=Path(os.environ.get("SVS_STUDIO_ROOT") or PROJECTS)


def log(action,message="",failed=False,base=BASE):
    try:
        folder=base/"Diagnostics"
        folder.mkdir(parents=True,exist_ok=True)
        path=folder/"studio.jsonl"
        if path.exists() and path.stat().st_size>2097152:path.replace(folder/"previous.jsonl")
        row=dict(utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),action=action,
                 error=failed,project=PROJECTS.name,details=str(message)[:2048])
        with path.open("ab") as f:f.write((json.dumps(row,ensure_ascii=False)+"\n").encode())
    except OSError:pass


def diagnostic(base):
    folder=base/"Diagnostics"
    lines=[]
    for name in ("previous.jsonl","studio.jsonl"):
        path=folder/name
        if not path.exists():continue
        for line in path.read_bytes().splitlines():
            try:
                entry=json.loads(line)
                lines.append(("× " if entry["error"] else "✓ ")+entry["utc"][:19]+" UTC · "+entry["project"]+
                             " · "+entry["action"]+"   "+entry["details"])
            except (KeyError,ValueError,TypeError):lines.append("× "+str(path))
    lines=lines[:-501:-1]
    return dict(lines=lines,errors=sum(x.startswith("×") for x in lines))


def verify(game,base=BASE,full=False,mod=MOD):
    from editor import atomic
    path=base/"Diagnostics/compatibility.json"
    if mod==MOD and (mod/"Planeptune.portable").is_file():
        from catalog import game_assets
        with game_assets(game):pass
    index=(RESOURCE_CACHE if mod==MOD else mod/"Распаковка"/BUILD)/"index.sqlite"
    core=json.loads((mod/"SDK/1.0.0/Core/supported-build.json").read_text("utf-8-sig"))
    if core["build"]!=BUILD:raise ValueError("SDK "+BUILD)
    try:stored=json.loads(path.read_bytes())
    except (OSError,ValueError):stored={}
    if not isinstance(stored,dict):stored={}
    old=stored.get("files") if stored.get("game")==str(game) and stored.get("build")==BUILD else {}
    if not isinstance(old,dict):old={}
    current={}
    localized=[]
    issues=[]
    checked=0
    with closing(sqlite3.connect(index.as_uri()+"?mode=ro",uri=True)) as db:
        rows=db.execute("select path,sha256 from containers where status='ok'").fetchall()
    if not rows:raise ValueError(str(index))
    for relative,expected in rows:
        file=game/relative
        try:
            stat=file.stat()
            stamp=[stat.st_size,stat.st_mtime_ns,expected]
            if full or relative in LOCALIZED_TALK or (old and old.get(relative)!=stamp) or not old and ("_database" in relative or "event_talk" in relative):
                checked+=1
                actual=sha(file)
                if localized_bundle(relative,expected,actual):
                    localized.append(relative)
                    stamp.append(actual)
                elif actual!=expected:
                    issues.append("× "+relative)
                    stamp=["changed"]
            current[relative]=stamp
        except FileNotFoundError:
            if not relative.lower().startswith("dlc/"):issues.append("× "+relative)
            current[relative]=["missing"]
        except OSError as e:issues.append("× "+str(e))
    for rel,key in (("GameAssembly.dll","gameAssembly"),(DATA+"/il2cpp_data/Metadata/global-metadata.dat","metadata")):
        try:
            checked+=1
            if sha(game/rel)!=core[key]:issues.append("× "+rel)
        except OSError as e:issues.append("× "+str(e))
    report=dict(game=str(game),build=BUILD,files=current)
    if stored!=report:
        try:atomic(path,json.dumps(report).encode())
        except OSError as err:log("cache",err,True,base)
    summary=f"Steam {BUILD} · {len(rows)} "+tr("контейнеров","containers")+f" · SHA-256 × {checked} · "+tr("ошибок ","errors ")+str(len(issues))
    if localized:
        summary+=" · "+tr("локализация ","localized ")+str(len(localized))
    log("compatibility",summary+" "+" ".join(issues),bool(issues),base)
    return dict(lines=[summary,*issues,*["✓ "+s for s in localized]],errors=len(issues))


"""An isolated, resumable field-edit exercise. No game installation or active project writes."""
import json
import msvcrt
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile

from editor import atomic, game_assets, json_bytes, package, sha
from editor_text import tr
from project_versions import direct
from stand import BUILD

ADAPTER = "local.svs.studio.fields"
MOD = "local.svs.training.neptune"
PROFILE = "First steps"
FIELD = "param_.str_"
ACTIONS = ("edit", "compare", "undo", "redo", "save", "export", "connect", "rollback")
FILES = (ADAPTER+"-1.1.0.svsmod", MOD+"-1.0.0.svsmod")
REL = f"StudioFields/Changes/{MOD}/1.svsfield.json"


def manager(bin_dir, root, verb, *args):
    cmd = [bin_dir/"svs-mod-manager.exe", "library", verb, "--library", root/"Library", "--profile", PROFILE, *args]
    p = subprocess.run(cmd, capture_output=True, encoding="utf-8", timeout=45, creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode:
        raise ValueError(p.stderr.strip() or verb)
    return json.loads(p.stdout)


def document(base, value):
    return dict(format=1, table="DbCharaPlayer", record=1, field=FIELD, original=base, value=value)


def build_packages(bin_dir, root, doc):
    dest = direct(root/"Export")
    adapter = (bin_dir/"Editor/StudioFields.dll").read_bytes()
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=root) as work:
            folder = Path(work)/"ready"
            folder.mkdir()
            package(folder, ADAPTER, "1.1.0", [], {"StudioFields/StudioFields.dll":adapter})
            package(folder, MOD, "1.0.0", [(ADAPTER,">=1.0.0 <2.0.0")], {REL:json_bytes(doc)})
            folder.rename(dest)
    paths = [direct(dest/name) for name in FILES]
    # Check actual output even on retry after an interrupted export.
    for path, key, payload in zip(paths, ("StudioFields/StudioFields.dll", REL), (adapter,json_bytes(doc))):
        with ZipFile(path) as z:
            name="payload/BepInEx/plugins/"+key
            if sorted(z.namelist())!=sorted(["manifest.json",name]) or z.read(name)!=payload:
                raise ValueError(tr("Содержимое экспорта изменилось", "Export contents changed")+" · "+path.name)
    check=subprocess.run([bin_dir/"svs-mod-manager.exe","verify",*paths],capture_output=True,encoding="utf-8",
                         timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
    if check.returncode:
        raise ValueError(check.stderr)
    return [sha(path) for path in paths]


def profile(bin_dir, root, hashes, action, doc):
    library=direct(root/"Library")
    if not direct(library/"library.json").exists():
        if action!="connect":
            raise ValueError(tr("Учебный профиль отсутствует.","Training profile missing."))
        manager(bin_dir,root,"create")
    def check():
        data=manager(bin_dir,root,"list")
        if data["profile"]!=PROFILE or data["unresolved"] or data["error"]:
            raise ValueError(tr("Ошибка проверки профиля.","Profile validation failed."))
        active={p["id"]:p["sha256"] for p in data["packages"] if p["active"]}
        allowed=dict(zip((ADAPTER,MOD),hashes))
        if any(allowed.get(k)!=v for k,v in active.items()):
            raise ValueError(tr("Состав учебного профиля изменился.","Training profile contents changed."))
        return data,active
    data,active=check()
    if action=="connect" and not active:
        manager(bin_dir,root,"import",*(root/"Export"/name for name in FILES))
        data,active=check()
    if action=="rollback":
        for key in (MOD, ADAPTER):
            if key in active:
                manager(bin_dir,root,"remove",active[key])
                data,active=check()
    if action=="active" and set(active)<={ADAPTER}:
        # An interrupted removal can be finished by the same rollback action.
        return len(active)
    if action in ("rollback","empty"):
        if active or data["order"] or data["fields"]:
            raise ValueError(tr("Откат профиля не завершён.","Profile rollback incomplete."))
    else:
        if set(active)!={MOD,ADAPTER} or len(data["merged_records"])!=1:
            raise ValueError(tr("Оба пакета должны быть активны.","Both packages must be active."))
        record=data["merged_records"][0]
        if (record["record"]!=1 or record["table"]!="DbCharaPlayer" or record["original"][FIELD]!=doc["original"] or
                record["effective"]!={**record["original"],FIELD:doc["value"]}):
            raise ValueError(tr("Обнаружены посторонние правки.","Unexpected changes detected."))
    return len(active)


def command(game, bin_dir, request):
    attempt=request["attempt"]
    if not isinstance(attempt,str) or not re.fullmatch("[0-9a-f]{32}",attempt):
        raise ValueError("Invalid training session")
    root=direct(Path(os.environ["SVS_STUDIO_COURSE"])/"Neptune"/attempt)
    if not root.is_absolute():
        raise ValueError("Missing course directory")
    root.mkdir(exist_ok=True,parents=True)
    with direct(root/"session.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        return exercise(game,bin_dir,request,root)


def exercise(game,bin_dir,req,root):
    progress=direct(root/"steps.json")
    project=direct(root/"Neptune.svsfield.json")
    action=req.get("action","read")
    if not progress.exists():
        if action!="read":
            raise ValueError(tr("Сначала откройте учебную копию.","Open the training copy first."))
        with game_assets(game) as assets:
            row=next(r for r in assets.rows("DbCharaPlayer")[1] if r["id_"]==1)
            base=row["param_"]["str_"]
        if base!=17:
            raise ValueError(tr("Для урока нужна исходная запись Нептун #1.","The lesson needs the original Neptune #1 record."))
        atomic(progress,json_bytes(dict(build=BUILD,base=base,done=[])),exclusive=True)
    previous=sha(progress)
    state=json.loads(progress.read_bytes())
    done=state["done"]
    n=len(done)
    base=state["base"]
    if done!=list(ACTIONS[:n]) or state["build"]!=BUILD or base!=17:
        raise ValueError(tr("Повреждён прогресс урока.","Invalid lesson checkpoint."))
    if action!="read" and (n==len(ACTIONS) or ACTIONS[n]!=action):
        raise ValueError(tr("Шаг изменился. Откройте урок заново.","Step changed. Reopen this lesson."))
    changed=base+5
    if action=="edit":
        if type(req.get("value")) is not int or req["value"]!=changed:
            raise ValueError(tr("Увеличьте STR ровно на 5.","Increase STR by exactly 5."))
        state["history"]=[base,changed]
    if n or action=="edit":
        if state["history"]!=[base,changed]:
            raise ValueError("STR history")
    if action!="read":
        done.append(action)
    # The cursor follows the verified history. Undo keeps the redo value.
    value=base if not done else state["history"][0 if done[-1]=="undo" else 1]
    doc=document(base,value)
    if "save" in done:
        if action=="save" and not project.exists():
            atomic(project,json_bytes(doc),exclusive=True)
        if json.loads(project.read_bytes())!=doc:
            raise ValueError(tr("Учебный проект изменился.","Training project changed.")+" · "+str(project))
    if "export" in done:
        if action=="export":
            state["hashes"]=build_packages(bin_dir,root,doc)
        elif [sha(direct(root/"Export"/name)) for name in FILES]!=state["hashes"]:
            raise ValueError(tr("Пакеты изменились после экспорта.","Packages changed after export."))
    active=0
    if "connect" in done:
        operation=action if action!="read" else ("empty" if "rollback" in done else "active")
        active=profile(bin_dir,root,state["hashes"],operation,doc)
    if action!="read":
        atomic(progress,json_bytes(state),expected_hash=previous)
    return dict(completed=len(done),original=base,value=value,active=active,folder=str(root),profile=PROFILE,
                files=list(FILES) if "export" in done else [],nextAction=ACTIONS[len(done)] if len(done)<len(ACTIONS) else "")

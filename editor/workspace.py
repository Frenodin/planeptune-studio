"""Named mod workspaces with content-addressed history. No game files in the manifest."""
from contextlib import contextmanager
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import re
import uuid
from datetime import datetime,timezone

from stand import BUILD,PROJECTS
from editor_text import tr

FILE="Project.svsstudio.json"
BASE=Path(os.environ.get("SVS_STUDIO_ROOT") or PROJECTS)
SUFFIXES=("clips","project","map","hero","materials","quests","dialogue","skills","data","media","forms")
WORLD=r"(?:(?:Imports/World|Maps)/)?[^/\\:]+\.(?:svsworld|svsnav|svs(?:objects|terrain)\.json)"
WORLD_PATTERN=re.compile(WORLD,re.I)
LOOK=r"Looks/[a-z][a-z0-9_-]{0,47}\.svslook\.json"
PATTERN=re.compile(r"(?:(?:Maps|Heroes|Media|Materials|Quests|Dialogue|Skills|Материалы|Квесты|Диалоги|Навыки)/)?[^/\\:]+\.svs(?:"+"|".join(SUFFIXES)+r")\.json|"+WORLD+"|"+LOOK,re.I)


def world_family(key):
    if not WORLD_PATTERN.fullmatch(key):return None
    return re.sub(r"\.\d{1,6}\.svs(?:nav|objects\.json|terrain\.json)$",".svsworld",key,flags=re.I)

ASSET=re.compile(r"^(?:(?:Heroes|Media)/Assets/[a-f0-9]{64}\.(?:bundle|wav|png|usm|hca|svsanim)|Looks/Assets/[a-f0-9]{64}\.bundle)$")
HEX=re.compile("[a-f0-9]{64}")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def safe(base,relative):
    if not isinstance(relative,str) or not (PATTERN.fullmatch(relative) or ASSET.fullmatch(relative)):raise ValueError(str(relative))
    path=base/relative
    if not path.resolve().is_relative_to(base.resolve()):raise ValueError(relative)
    return path


def save(path,data):
    from editor import atomic
    raw=(json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
    if path.name==FILE:
        # Use the longer verified retry window for a busy Windows manifest.
        digest=current(path)
        atomic(path,raw,expected_hash=digest,exclusive=digest is None)
    else:atomic(path,raw)


def home(base,key):
    if not isinstance(key,str) or not re.fullmatch("[a-f0-9]{32}",key):raise ValueError("Project ID")
    root=base/"Studio"/key
    if root.resolve()!=root.absolute():raise ValueError("Project directory")
    return root


def resource_step(step):
    key=step.get("path")
    return (step.get("operation")=="relink" and isinstance(key,str) and ASSET.fullmatch(key)
            and step.get("before") is None and step.get("after")==Path(key).stem
            and re.fullmatch("[a-f0-9]{32}",str(step.get("batch"))))


def contents(root):
    doc=json.loads((root/FILE).read_bytes())
    if not isinstance(doc,dict) or doc.get("format")!=1 or doc.get("id")!=root.name or doc.get("build")!=BUILD:raise ValueError(str(root/FILE))
    if (not isinstance(doc.get("name"),str) or not isinstance(doc.get("files"),dict)
        or not isinstance(doc.get("history"),list) or type(doc.get("cursor"))!=int
        or not 0<=doc["cursor"]<=len(doc["history"])):raise ValueError("History")
    for step in doc["history"]:
        if (not isinstance(step,dict) or not isinstance(step.get("time"),str) or len(step["time"])<19
            or not isinstance(step.get("path"),str) or not (PATTERN.fullmatch(step["path"]) or resource_step(step))
            or any(k not in step or step[k] is not None and not HEX.fullmatch(str(step[k])) for k in ("before","after"))):
            raise ValueError("History")
    if any(not PATTERN.fullmatch(k) or not isinstance(v,str) or not HEX.fullmatch(v) for k,v in doc["files"].items()):
        raise ValueError("Documents")
    return doc


def documents(root):
    folders=[root]+[root/k for k in ("Maps","Heroes","Media","Looks","Materials","Quests","Dialogue","Skills","Материалы","Квесты","Диалоги","Навыки","Imports/World")]
    for folder in folders:
        if not folder.is_dir():continue
        for file in sorted(folder.glob("*.svs*")):
            key=file.relative_to(root).as_posix()
            if PATTERN.fullmatch(key) and file.is_file():yield key,safe(root,key)


@contextmanager
def lock(root, *, recover_pending=True):
    with (root/".studio.lock").open("a+b") as f:
        f.seek(0)
        msvcrt.locking(f.fileno(),msvcrt.LK_LOCK,1)
        try:
            if recover_pending:
                recover(root)
            elif (root/TRANSACTION).exists():
                raise ValueError(tr("Откройте проект в редакторе для восстановления.", "Open the project in Studio to recover it."))
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


def snapshot(root,doc):
    from editor import atomic
    actual={}
    for k,path in documents(root):
        data=path.read_bytes()
        value=fingerprint(data)
        actual[k]=value
        if doc["files"].get(k)!=value:
            destination=root/".history"/value
            if not destination.exists():atomic(destination,data)
    if actual==doc["files"]:return
    history=doc["history"][:doc["cursor"]]
    groups={}
    for k in sorted(actual.keys()|doc["files"].keys()):
        before,after=doc["files"].get(k),actual.get(k)
        if before!=after:
            family=world_family(k)
            groups.setdefault(family or k,[]).append(dict(path=k,before=before,after=after,time=now()))
    for group in groups.values():
        if len(group)>1:
            token=uuid.uuid4().hex
            for item in group:item["batch"]=token
        history.extend(group)
    doc.update(files=actual,history=history,cursor=len(history),updated=now())
    save(root/FILE,doc)


def checkpoint_world(path):
    if os.environ.get("SVS_STUDIO_ACTIVE") and Path(path).resolve().is_relative_to(PROJECTS.resolve()):
        checkpoint()


def checkpoint(root=PROJECTS):
    if (root/FILE).is_file():
        with lock(root):snapshot(root,contents(root))


def historical(root,h):
    if not HEX.fullmatch(h):raise ValueError("SHA-256")
    data=(root/".history"/h).read_bytes()
    if fingerprint(data)!=h:raise ValueError("SHA-256 · "+h)
    return data


TRANSACTION=".studio-transaction.json"


def current(path):
    if not path.exists():return None
    with path.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()


def recover(root):
    """The atomically published project manifest decides which revision owns the files."""
    pending=root/TRANSACTION
    if not pending.exists():return False
    if pending.stat().st_size>4096:raise ValueError("Invalid history transaction")
    txn=json.loads(pending.read_bytes())
    doc=contents(root)
    state=revision(doc)
    a,b=txn["start"],txn["end"]
    history=doc["history"]
    if "proposal" in txn and state==txn["old"]:
        # The previous manifest may still hold the redo branch we were replacing.
        batch=json.loads(historical(root,txn["proposal"]))
        if (a!=doc["cursor"] or b!=a+len(batch) or
            any(not x.get("after") or x["before"]!=doc["files"].get(x["path"]) for x in batch)):
            raise ValueError("Invalid pending edit")
        history=history[:a]+batch
    if (type(a)!=int or type(b)!=int or a==b or not 0<=min(a,b)<max(a,b)<=len(history) or
        (state,doc["cursor"]) not in ((txn["old"],a),(txn["new"],b))):
        raise ValueError(tr("Журнал восстановления не соответствует проекту.","Recovery journal does not match project."))
    restore=[]
    group=history[min(a,b):max(a,b)]
    for item in group:
        key=item["path"]
        path=safe(root,key)
        if ASSET.fullmatch(key):
            from project_relink import asset_history
            if not resource_step(item):raise ValueError("Invalid resource recovery")
            asset_history(root,key,item["after"])
            target=item["after" if doc["cursor"]==max(a,b) else "before"]
        else:target=doc["files"].get(key)
        disk=current(path)
        versions=(item["before"],item["after"])
        if target not in versions or disk not in versions:
            raise ValueError(key+" · "+tr("Внешнее изменение. Восстановление остановлено.","External change. Recovery stopped."))
        if disk!=target:
            if target is not None and not ASSET.fullmatch(key):historical(root,target)
            restore.append((path,target,disk))
    for path,target,disk in restore:restore_version(root,path,target,disk)
    pending.unlink()
    return True


def restore_version(root,path,digest,expected=None):
    from editor import atomic
    key=path.relative_to(root).as_posix()
    if ASSET.fullmatch(key):
        from project_relink import restore_asset
        return restore_asset(root,key,digest,expected)
    if digest is None:path.unlink()
    else:atomic(path,historical(root,digest),expected_hash=expected,exclusive=expected is None)


def publish_batch(root,doc,changes,operation):
    """Publish new or changed documents as one history step, even across a crash."""
    from editor import atomic
    if not changes:raise ValueError(tr("Нет правок.","No changes."))
    token=uuid.uuid4().hex
    group=[]
    for key,raw in sorted(changes.items()):
        before=doc["files"].get(key)
        if operation=="relink":
            item=dict(path=key,before=None,after=raw,time=now(),batch=token,operation=operation)
            if not resource_step(item) or before is not None:raise ValueError(key)
            group.append(item)
            continue
        after=fingerprint(raw)
        if current(safe(root,key))!=before or after==before:raise ValueError(key)
        if before is not None:historical(root,before)
        dest=root/".history"/after
        if not dest.exists():atomic(dest,raw)
        historical(root,after)
        group.append(dict(path=key,before=before,after=after,time=now(),batch=token,operation=operation))
    data=json.dumps(group,sort_keys=True).encode()
    digest=fingerprint(data)
    atomic(root/".history"/digest,data)
    work=dict(doc,files=doc["files"].copy(),history=doc["history"][:doc["cursor"]]+group)
    travel(root,work,True,original=revision(doc),proposal=digest)
    doc.update(work)


def travel(root,doc,redo,*,original=None,proposal=None):
    step=doc["cursor"]-(0 if redo else 1)
    if not 0<=step<len(doc["history"]):raise ValueError(tr("Нет следующего шага.","No more history."))
    change=doc["history"][step]
    token=change.get("batch")
    group=[change]
    direction=1 if redo else -1
    if token:
        family=world_family(change["path"])
        operation=change.get("operation")
        if (not family and operation not in ("remap","import-table","relink","groups")) or not isinstance(token,str) or not re.fullmatch("[a-f0-9]{32}",token):
            raise ValueError("Invalid history group")
        while 0<=step+direction<len(doc["history"]):
            step+=direction
            item=doc["history"][step]
            if item.get("batch")!=token:break
            if operation:
                if item.get("operation")!=operation:raise ValueError("History group")
            elif world_family(item["path"])!=family:raise ValueError("World history")
            group.append(item)
    # Verify the whole edit before touching any of its files.
    plan=[]
    for item in group:
        k=item["path"]
        path=safe(root,k)
        expected=item["before" if redo else "after"]
        after=item["after" if redo else "before"]
        if current(path)!=expected:
            raise ValueError(k+" · "+tr("Файл изменился извне.","External change."))
        for digest in (expected,after):
            if digest is None:continue
            if ASSET.fullmatch(k):
                from project_relink import asset_history
                asset_history(root,k,digest)
            else:historical(root,digest)
        plan.append((k,path,expected,after))
    if len({k for k,_,_,_ in plan})!=len(plan):raise ValueError("Duplicate history document")
    old=original or revision(doc)
    start=doc["cursor"]
    for k,path,expected,after in plan:
        if ASSET.fullmatch(k):continue
        if after is None:doc["files"].pop(k)
        else:doc["files"][k]=after
    doc["cursor"]+=direction*len(plan)
    doc["updated"]=now()
    pending=root/TRANSACTION
    journal=dict(old=old,new=revision(doc),start=start,end=doc["cursor"])
    if proposal:journal["proposal"]=proposal
    save(pending,journal)
    try:
        for k,path,expected,after in plan:
            if current(path)!=expected:raise ValueError(k+" · "+tr("Файл изменился извне.","External change."))
            restore_version(root,path,after,expected)
        save(root/FILE,doc)
    except Exception:
        recover(root)
        raise
    pending.unlink()


def revision(doc):
    return fingerprint(json.dumps(doc,sort_keys=True,ensure_ascii=False).encode("utf-8"))


def versions(root,doc):
    files=[]
    for k,v in sorted(doc["files"].items()):
        path=safe(root,k)
        # A named version can be restored even if the working file disappeared
        # after the project window opened. Here we describe the indexed revision.
        try:size=path.stat().st_size
        except FileNotFoundError:size=(root/".history"/v).stat().st_size
        files.append(dict(path=k,size=size,sha=v))
    return dict(name=doc["name"],folder=str(root),files=files,revision=revision(doc),cursor=doc["cursor"],history=list(reversed(doc["history"])))


def command(game,bin_dir,request,base=BASE):
    import project_versions
    folder=base/"Studio"
    active=folder/"active.txt"
    cmd=request["cmd"]
    if cmd == "look-library":
        from processor_library import catalogue
        return catalogue(game, bin_dir, request)
    if cmd.startswith("look-") or cmd in ("form-open","form-save"):
        import look_editor
        key=request["key"]
        if key and (not active.is_file() or active.read_text("ascii")!=key):
            raise ValueError(tr("Активный проект изменился.", "Active project changed."))
        root=home(base,key) if key else base
        root.mkdir(parents=True,exist_ok=True)
        with lock(root,recover_pending=bool(key)):
            doc=contents(root) if key else None
            if cmd.startswith("form-"):
                import combat_forms
                return combat_forms.command(game,root,doc,request)
            return look_editor.command(game,root,doc,request)
    if cmd=="quest-audit":
        from catalog import game_assets
        from quest_audit import audit
        key=request["key"]
        with game_assets(game) as assets:
            if not key:return audit(assets,base)
            root=home(base,key)
            with lock(root):
                contents(root)
                return audit(assets,root)
    if cmd in ("references","compare","preflight","export-project","diagnostics","compatibility"):
        from studio_health import diagnostic,verify,log
        if cmd=="diagnostics":return diagnostic(base)
        if cmd=="compatibility":return verify(game,base,True)
        from project_review import review
        key=request["key"]
        root=home(base,key) if key else base
        if key:
            with lock(root):
                doc=contents(root)
                if cmd=="export-project":snapshot(root,doc)
                result=review(game,bin_dir,root,request)
        else:result=review(game,bin_dir,root,request)
        log(cmd,str(len(result["lines"]))+" · "+" ".join(x for x in result["lines"] if x.startswith("×")),bool(result["errors"]),base)
        return result
    if cmd=="checkpoint":
        checkpoint()
        return {"ok":True}
    if cmd=="create":
        name=request["name"].strip()
        if not 1<=len(name)<=70 or any(ord(c)<32 for c in name):raise ValueError(tr("Имя проекта, 1–70 знаков.","Project name, 1–70 characters."))
        key=uuid.uuid4().hex
        root=home(base,key)
        root.mkdir(parents=True)
        save(root/FILE,dict(format=1,build=BUILD,id=key,name=name,created=now(),updated=now(),files={},history=[],cursor=0))
        cmd="activate"
    else:key=request.get("key")
    if cmd.startswith(("relink-", "groups-")) and not key:raise ValueError("Project ID")
    if cmd=="activate":
        from editor import atomic
        if key:contents(home(base,key))
        atomic(active,(key or "").encode("ascii"))
    try:selected=active.read_text("ascii") if active.exists() else ""
    except UnicodeError:selected="invalid"
    if cmd=="list" and "bound" in request:selected=request["bound"]
    if cmd.startswith(("relink-", "groups-")) and selected!=key:raise ValueError(tr("Активный проект изменился.","Active project changed."))
    choices=[dict(key="",name=tr("Общие проекты","Shared projects"))]
    for f in folder.glob("*/"+FILE):
        try:
            d=contents(home(base,f.parent.name))
            choices.append(dict(key=d["id"],name=d["name"]))
        except (ValueError,KeyError,OSError):continue
    result=dict(key=selected,choices=choices,folder=str(base),files=[],history=[],cursor=0)
    if cmd=="list" and selected and selected not in {i["key"] for i in choices}:
        return dict(result,error=tr("Активный проект недоступен. Выберите другой.","Active project unavailable. Choose another."))
    if selected:
        root=home(base,selected)
        with lock(root):
            doc=contents(root)
            if cmd in ("undo","redo"):
                if key!=selected or request.get("cursor")!=doc["cursor"] or ("revision" in request and request["revision"]!=revision(doc)):raise ValueError(tr("Обновите список изменений.","Refresh change history."))
                travel(root,doc,cmd=="redo")
            elif cmd in ("groups-list","groups-preview","groups-apply"):
                import group_templates
                if cmd=="groups-list":snapshot(root,doc)
                result.update(group_templates.run(root,doc,request))
            elif cmd in ("relink-search","relink-apply"):
                import project_relink
                if key!=selected or request.get("revision")!=revision(doc):
                    raise ValueError(tr("Обновите проект и повторите поиск.","Refresh the project and search again."))
                result.update(project_relink.run(root,doc,request))
            elif cmd in ("id-list","id-preview","id-apply"):
                import id_remap
                if key!=selected or request.get("revision")!=revision(doc):
                    raise ValueError(tr("Проект изменился. Откройте его заново.","Project changed. Reopen it."))
                result.update(id_remap.run(game,root,doc,request))
            elif cmd in project_versions.COMMANDS:
                if key!=selected:
                    raise ValueError(tr("Активный проект изменился.", "Active project changed."))
                if cmd in ("versions","save-version"):
                    snapshot(root,doc)
                if cmd=="save-version" and request.get("revision")!=revision(doc):
                    raise ValueError(tr("Проект изменился. Обновите список версий.", "Project changed. Refresh versions."))
                # Prepare the source view before publishing a separate project.
                result.update(versions(root,doc))
                result.update(project_versions.run(root,doc,request,choices))
                return result
            elif cmd in ("templates","save-template","use-template"):
                from studio_templates import run
                if key!=selected:
                    raise ValueError(tr("Активный проект изменился.", "Active project changed."))
                snapshot(root,doc)
                if cmd!="templates" and request.get("revision")!=revision(doc):
                    raise ValueError(tr("Обновите список шаблонов перед созданием.", "Refresh templates before creating a copy."))
                result.update(run(game,bin_dir,root,doc,request))
            elif cmd not in ("list","activate"):raise ValueError(cmd)
            else:snapshot(root,doc)
            result.update(versions(root,doc))
    elif cmd in ("undo","redo","templates","save-template","use-template") or cmd in project_versions.COMMANDS:raise ValueError(tr("Выберите проект мода.","Select a mod project."))
    return result


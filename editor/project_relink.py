"""Locate missing content-addressed resources and publish the selected matches."""
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import time
from editor_text import tr
import workspace as ws
from project_versions import TEMPLATE,checked,direct,history,referenced
from resource_pool import checksum


def target_path(root,key):
    if not ws.ASSET.fullmatch(key):raise ValueError(key)
    dest=direct(ws.safe(root,key))
    if dest.is_symlink():raise ValueError(key)
    return dest


def asset_history(root,key,digest):
    target_path(root,key)
    if Path(key).stem!=digest:raise ValueError("Invalid resource hash")
    return checked(history(root,digest),digest)


def copy_new(source,destination,digest):
    """External files are always copied. Never link to an import source."""
    direct(destination.parent).mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage=Path(tmp)/"data"
        shutil.copyfile(source,stage)
        checked(stage,digest)
        # On Windows rename fails if the destination appeared while copying.
        if os.name=="nt":stage.rename(destination)
        else:os.link(stage,destination)


def restore_asset(root,key,digest,expected):
    dest=target_path(root,key)
    if ws.current(dest)!=expected:raise ValueError(tr("Ресурс изменился.","Resource changed.")+" · "+key)
    if digest is None:
        if expected!=dest.stem:raise ValueError(key)
        dest.unlink()
        return
    stored=asset_history(root,key,digest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    try:os.link(stored,dest)
    except FileExistsError:raise
    except OSError:copy_new(stored,dest,digest)


def inventory(root,doc):
    actual={k:ws.current(direct(path)) for k,path in ws.documents(root)}
    if actual!=doc["files"]:raise ValueError(tr("Обновите состав проекта.","Refresh project files."))
    owners={}
    for path in direct(root/"Templates").glob("*.svstemplate.json"):
        key=path.relative_to(root).as_posix()
        match=TEMPLATE.fullmatch(key)
        if not match:raise ValueError(key)
        checked(path,match[1])
        actual[key]=match[1]
    for key,digest in sorted(actual.items()):
        if not key.lower().endswith((".svshero.json",".svsmedia.json",".svslook.json",".svstemplate.json")):continue
        raw=direct(root/key).read_bytes()
        if ws.fingerprint(raw)!=digest:raise ValueError(key)
        for dest in referenced(key,json.loads(raw)):
            if not ws.ASSET.fullmatch(dest):raise ValueError(dest)
            owners.setdefault(dest,set()).add(key)
    missing={}
    conflicts=[]
    for key,refs in sorted(owners.items()):
        dest=target_path(root,key)
        if not dest.exists():missing[key]=sorted(refs)
        elif not dest.is_file() or checksum(dest)!=dest.stem:conflicts.append(key)
    stamp=ws.revision(dict(revision=ws.revision(doc),files=actual,missing=missing,conflicts=conflicts))
    return stamp,missing,conflicts,len(owners)


def plain(path):
    info=path.lstat()
    return not (stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)


def search(base,needed):
    matches={h:[] for h in needed}
    scanned=0
    skipped=0
    if not needed:return matches,scanned,skipped
    last=time.monotonic()
    stack=[base]
    while stack:
        folder=stack.pop()
        try:
            if not plain(folder) or direct(folder)!=folder:raise ValueError(folder)
            with os.scandir(folder) as listing:
                for entry in listing:
                    try:
                        path=Path(entry.path)
                        if not plain(path):
                            skipped+=1
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(path)
                            continue
                        if not entry.is_file(follow_symlinks=False):continue
                        key=checksum(path)
                        scanned+=1
                        if key in needed:matches[key].append(path.relative_to(base).as_posix())
                        if time.monotonic()-last>.45:
                            print("SVS_PROGRESS "+tr("Сверено файлов · ","Files checked · ")+str(scanned),file=sys.stderr,flush=True)
                            last=time.monotonic()
                    except OSError:skipped+=1
        except (OSError,ValueError):skipped+=1
    for paths in matches.values():paths.sort(key=str.casefold)
    return matches,scanned,skipped


def candidate(base,name,digest):
    if not isinstance(name,str) or not name or ":" in name or "\\" in name:raise ValueError("Invalid path")
    path=base/name
    if not path.is_relative_to(base) or path.relative_to(base).as_posix()!=name or ".." in Path(name).parts:
        raise ValueError("Invalid path")
    if not plain(path) or not path.is_file():raise ValueError(name)
    return checked(path,digest)


def run(root,doc,request):
    base=Path(request["directory"])
    if not base.is_absolute():
        raise ValueError(tr("Укажите полный путь к папке.", "Enter an absolute folder path.") + " · " + str(base))
    if not base.exists():
        raise ValueError(tr("Папка не найдена. Выберите другую папку.", "Folder not found. Choose another folder.") + " · " + str(base))
    if not base.is_dir() or not plain(base):
        raise ValueError(tr("Для поиска выберите обычную папку.", "Choose a regular folder to search.") + " · " + str(base))
    direct(base)
    stamp,missing,conflicts,total=inventory(root,doc)
    ticket=ws.revision(dict(stamp=stamp,base=str(base)))
    if request["cmd"]=="relink-search":
        matches,scanned,skipped=search(base,{Path(k).stem for k in missing})
        rows=[dict(path=key,sha=Path(key).stem,documents=refs,options=matches[Path(key).stem])
              for key,refs in missing.items()]
        return dict(ticket=ticket,relink=rows,scanned=scanned,skipped=skipped,conflicts=conflicts,resources=total)
    choices=request["picks"]
    if (request.get("ticket")!=ticket or not isinstance(choices,dict) or not choices or choices.keys()-missing.keys()):
        raise ValueError(tr("Проект изменился или нет выбранных совпадений. Повторите поиск.",
                            "Project changed or no matches selected. Search again."))
    sources={key:candidate(base,name,Path(key).stem) for key,name in choices.items()}
    for key,path in sources.items():
        digest=Path(key).stem
        stored=history(root,digest)
        if stored.exists():checked(stored,digest)
        else:copy_new(path,stored,digest)
    if inventory(root,doc)[0]!=stamp:raise ValueError(tr("Повторите поиск.","Search again."))
    ws.publish_batch(root,doc,{k:Path(k).stem for k in sources},"relink")
    return dict(recovered=len(sources))

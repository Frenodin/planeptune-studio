"""Cross-project claims for new table records in the active manager profile."""
import json
import os
from pathlib import Path
import subprocess
import time
from editor_text import tr


def enabled(root):
    from workspace import FILE
    return (root/FILE).is_file() and bool(os.environ.get("SVS_EDITOR_SLOT_LIBRARY"))


def spans(values):
    parts=[]
    last=None
    for n in sorted(values):
        if last is None or n!=last+1:
            parts.append([n,n])
        else:
            parts[-1][1]=n
        last=n
    return ", ".join(str(a) if a==b else f"{a}–{b}" for a,b in parts)


def blocked(db,kind):
    from records import RANGES
    lo,hi=RANGES[kind]
    native=set(db.base[kind])
    if kind=="skill":
        native.update(db.table("DbSkill"))
        native.update(db.unlocks)
    if kind in ("item","skill","effect"):
        offset=dict(item=110000000,skill=140000000,effect=130000000)[kind]
        native.update((v-offset)//2 for v in db.local.keys()|db.english.keys() if kind!="effect" or v%2==0)
    if kind=="story":
        from quest_catalog import scene_index
        from story_scene import LOCALES
        native.update(db.quest_names)
        native.update(n-80000000 for n,_ in scene_index(db.a))
        for locale in LOCALES:
            native.update(n-6000000 for n in db.table(locale))
    return sorted(n for n in native if lo<=n<=hi)


def send(request):
    exe=Path(os.environ["SVS_EDITOR_SLOT_TOOLS"])/"svs-mod-manager.exe"
    for retry in range(10):
        p=subprocess.run([exe,"library","ids","--library",os.environ["SVS_EDITOR_SLOT_LIBRARY"]],
                         input=json.dumps(request).encode(),capture_output=True,timeout=25,
                         creationflags=subprocess.CREATE_NO_WINDOW)
        if p.returncode==0:break
        error=p.stderr.decode("utf8","replace").strip()
        if "library is busy" not in error or retry==9:raise ValueError(error)
        time.sleep(0.06*(retry+1))
    return json.loads(p.stdout)


def custom(db,kind):
    return {n for k,n in db.resolved if k==kind and n not in db.base[k]}


def query(root,db,kind,action="list",number=None,profile=None):
    from workspace import contents
    from records import RANGES
    if not enabled(root) or kind not in RANGES:
        raise ValueError(tr("Выберите именованный проект и библиотеку в настройках.","Select a named project and a mod library."))
    doc=contents(root)
    used=sorted(custom(db,kind))
    occupied=blocked(db,kind)
    request=dict(action="list" if action=="check" else action,kind=kind,profile=profile,number=number,occupied=occupied,
                 owner=dict(id=doc["id"],title=doc["name"]),used=used)
    data=send(request)
    if tuple(data["range"])!=RANGES[kind]:raise ValueError("ID range · "+kind)
    owners={}
    if action=="check":
        for n in used:
            if n in occupied:raise ValueError(f"{kind} #{n} · "+tr("Занят игрой","Used by game"))
            existing=data["entries"].get(str(n))
            if existing and existing["id"]!=doc["id"]:
                raise ValueError(f"{kind} #{n} · "+tr("ID занят","ID reserved")+" · "+existing["title"]+" ["+existing["id"]+"]")
    for n,owner in data["entries"].items():
        owners.setdefault((owner["title"],owner["id"]),set()).add(int(n))
    lines=[tr("Профиль ","Profile ")+data["profile"]+"   ·   "+doc["name"]+"   ·   ID "+"–".join(map(str,data["range"]))]
    if occupied:lines.append(tr("Игра","Game")+"   "+spans(occupied))
    if used:lines.append(tr("В проекте","In project")+"   "+spans(used))
    for (title,key),numbers in sorted(owners.items()):
        lines.append(("● " if key==doc["id"] else "")+title+" ["+key[:8]+"]   "+spans(numbers))
    if not data["next"]:lines.append(tr("Свободных ID нет.","No free IDs."))
    return dict(next=data["next"],profile=data["profile"],summary="\n".join(lines))


def sync(root,db,profile=None,*,check=False,prior=None):
    from records import RANGES
    from workspace import contents
    if not enabled(root):return
    requests=[]
    doc=contents(root)
    for kind in sorted(RANGES):
        used=custom(db,kind)
        if prior:used.update(custom(prior,kind))
        if not used:continue
        if check:
            profile=query(root,db,kind,"check",profile=profile)["profile"]
        else:
            requests.append(dict(action="sync",kind=kind,profile=profile,occupied=blocked(db,kind),
                                 owner=dict(id=doc["id"],title=doc["name"]),used=sorted(used)))
    return send(requests)["profile"] if requests else profile

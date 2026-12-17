"""Edit built Unity 2021 player clips without changing object IDs or event payloads."""
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import uuid
from animation_source import controller_for,bundle_paths
from catalog import sha,game_assets
from editor import atomic,json_bytes
from stand import BUILD,PROJECTS,export_folder,TOOLS
sys.path.insert(0,str(TOOLS))
from editor_text import tr
import UnityPy

PROJECT=PROJECTS/"Unity.svsclips.json"


def document(path):
    if not path.exists():return dict(format=1,build=BUILD,clips={})
    doc=json.loads(path.read_bytes())
    if doc.get("format")!=1 or doc.get("build")!=BUILD or not isinstance(doc.get("clips"),dict):
        raise ValueError("Unity.svsclips.json")
    return doc


def locate(a,prefab,name):
    source=controller_for(a,prefab)
    if not source:raise ValueError("AnimatorController")
    matches=[]
    for path in bundle_paths(a,[source]):
        env=UnityPy.load(path)
        for obj in env.objects:
            if obj.type.name=="AnimationClip" and obj.peek_name()==name:
                matches.append((Path(path).relative_to(a.game.resolve()).as_posix(),obj))
    if len(matches)!=1:raise ValueError(tr("Клипов с данным именем · ","Clips with this name · ")+str(len(matches)))
    return matches[0]


def defaults(data):
    m=data["m_MuscleClip"]
    return dict(speed=100,loop=m["m_LoopTime"],mirror=m["m_Mirror"],cycle=round(m["m_CycleOffset"]*100),
                times=[round(e["time"]*1000) for e in data["m_Events"]])


def change(data,values):
    base=defaults(data)
    if set(values)!=set(base) or any(type(values[k])!=type(v) for k,v in base.items()):raise ValueError("AnimationClip options")
    speed=values["speed"]
    if not 25<=speed<=400 or not 0<=values["cycle"]<=100 or len(values["times"])!=len(base["times"]):raise ValueError("Speed / cycle / events")
    m=data["m_MuscleClip"]
    factor=speed/100
    events=data["m_Events"]
    for i,(event,ms) in enumerate(zip(events,values["times"])):
        if type(ms)!=int or not 0<=ms<=round(m["m_StopTime"]*1000):raise ValueError("Event time")
        if ms!=base["times"][i]:event["time"]=min(ms*.001,m["m_StopTime"])
        event["time"]/=factor
    events.sort(key=lambda e:e["time"])
    m["m_LoopTime"]=values["loop"]
    m["m_Mirror"]=values["mirror"]
    if base["cycle"]!=values["cycle"]:m["m_CycleOffset"]=values["cycle"]*.01
    if speed==100:return
    if data["m_Legacy"] or any(v for k,v in data.items() if k.endswith("Curves") and type(v)==list):
        raise ValueError("Legacy / non-muscle curves")
    for k in ("m_StartTime","m_StopTime"):m[k]/=factor
    for k in m["m_AverageSpeed"]:m["m_AverageSpeed"][k]*=factor
    m["m_AverageAngularSpeed"]*=factor
    data["m_SampleRate"]*=factor
    clip=m["m_Clip"]["data"]
    dense=clip["m_DenseClip"]
    dense["m_SampleRate"]*=factor
    dense["m_BeginTime"]/=factor
    stream=clip["m_StreamedClip"]
    import numpy as np
    words=np.asarray(stream["data"],"<u4")
    floats=words.view("<f4")
    i=0
    while i<len(words):
        if i+2>len(words):raise ValueError("Stream header")
        t=float(floats[i])
        n=int(words[i+1])
        if math.isnan(t) or n>stream["curveCount"] or i+2+5*n>len(words):raise ValueError("Stream frame")
        if abs(t)<1.e30:floats[i]=t/factor
        # The cubic is evaluated at seconds since the key. Scale t^3, t^2, t; keep the constant.
        curves=floats[i+2:i+2+n*5].reshape(-1,5)
        curves[:,1:4]*=[factor**3,factor**2,factor]
        if not np.isfinite(curves[:,1:4]).all():raise ValueError("Stream coefficient")
        i+=2+5*n
    stream["data"]=words.tolist()


def original(a,rel):
    path=(a.game/rel).resolve()
    if not path.is_relative_to(a.game.resolve()) or path.relative_to(a.game.resolve()).as_posix()!=rel or path.suffix!=".bundle":
        raise ValueError("Animation source")
    row=a.db.execute("select sha256 from containers where path=?",(rel,)).fetchone()
    if not row:raise ValueError(rel)
    return a.checked_bundle(rel,row[0])


def render(a,rel,entries):
    src=original(a,rel)
    checksum=sha(src)
    env=UnityPy.load(str(src))
    pool={str(obj.path_id):obj for obj in env.objects if obj.type.name=="AnimationClip"}
    for key,entry in entries.items():
        pid=entry["pid"]
        if entry["sha"]!=checksum or key!=rel+"|"+pid or pool[pid].peek_name()!=entry["name"]:raise ValueError(key)
        obj=pool[pid]
        tree=obj.read_typetree()
        change(tree,entry["values"])
        obj.save_typetree(tree)
    return env.file.save(packer="lz4")


def groups(doc):
    by={}
    for key,entry in doc["clips"].items():by.setdefault(key.rsplit("|",1)[0],{})[key]=entry
    return by


def export(a,path=PROJECT):
    entries=groups(document(path))
    if not entries:raise ValueError(tr("Нет сохранённых правок.","No saved edits."))
    folder=export_folder(path.parent/"Экспорт","Unity")
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/uuid.uuid4().hex[:16]
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        for rel,values in entries.items():
            raw=render(a,rel,values)
            atomic(Path(temp)/"build"/rel,raw)
        (Path(temp)/"build").rename(target)
    return dict(path=str(target))


def preview(a,source):
    if not source or not PROJECT.is_file():return
    entries=groups(document(PROJECT))
    for j,item in enumerate(source["bundles"]):
        rel=Path(item).relative_to(a.game.resolve()).as_posix()
        if rel not in entries:continue
        output=PROJECT.parent/".preview"/"Unity"/(hashlib.sha256(rel.encode()).hexdigest()[:20]+".bundle")
        raw=render(a,rel,entries[rel])
        if not output.exists() or sha(output)!=hashlib.sha256(raw).hexdigest():atomic(output,raw)
        source["bundles"][j]=str(output)
        for field in ("prefabBundle","controllerBundle"):
            if source[field]==item:source[field]=str(output)
        for mount in source["mounts"]:
            if mount["bundle"]==item:mount["bundle"]=str(output)


def edit(a,req):
    if req["cmd"]=="export":return export(a)
    rel,obj=locate(a,req["prefab"],req["name"])
    data=obj.read_typetree()
    base=defaults(data)
    doc=document(PROJECT)
    rev=hashlib.sha256(json_bytes(doc)).hexdigest()
    key=rel+"|"+str(obj.path_id)
    entry=doc["clips"].get(key)
    checksum=sha(original(a,rel))
    if entry and entry["sha"]!=checksum:raise ValueError(key)
    if req["cmd"]=="read":
        return dict(values=entry["values"] if entry else base,original=base,revision=rev,source=key,
                    seconds=data["m_MuscleClip"]["m_StopTime"],events=[e["functionName"] for e in data["m_Events"]])
    if req["cmd"]!="save" or rev!=req["revision"]:raise ValueError(tr("Обновите окно клипа.","Reload the clip editor."))
    if req["values"]==base:doc["clips"].pop(key,None)
    else:
        doc["clips"][key]=dict(pid=str(obj.path_id),name=req["name"],sha=checksum,values=req["values"])
        render(a,rel,groups(doc)[rel])
    atomic(PROJECT,json_bytes(doc))
    if os.environ.get("SVS_STUDIO_ACTIVE"):
        from workspace import checkpoint
        checkpoint()
    return dict(path=str(PROJECT))


if __name__=="__main__":
    try:
        with game_assets(Path(sys.argv[1])) as a:print(json.dumps(edit(a,json.load(sys.stdin))))
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)

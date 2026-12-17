"""Cross-editor review of the current workspace, independent of the installed profile."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile

from catalog import game_assets,sha
from editor_text import tr
from workspace import documents,BUILD,world_family
from world_review import read_metadata


def compact(value):
    if value is None:return "—"
    text=value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,separators=(",",":"))
    if len(text)>4000:return text[:4000]+"… SHA256 "+hashlib.sha256(text.encode()).hexdigest()
    return text


def changes(a,path,doc):
    def line(key,x,y):
        return f"{key}    {compact(x)}  →  {compact(y)}"
    kind=path.suffixes[-2].lower()
    if kind==".svslook":
        from look_editor import target_for,checked
        t=doc["target"]
        target,slots=target_for(a,t["hero"],t["form"],t["prefab"])
        checked(path.parent.parent,path,doc,target,slots,a)
        yield target["model"]+" · DbAttach #"+str(target["attachment"])
        if "transition" in doc:
            yield line(tr("Превращение HDD","HDD transition"),tr("Штатное","Stock"),doc["transition"])
        for part in doc["parts"]:
            yield line(part["slot"],tr("Оставить","Keep"),part)
    elif kind==".svsforms":
        import combat_forms as forms
        forms.validate(doc,list(forms.choices(a)))
        for hero,pair in doc["forms"].items():
                if "entry" in pair:
                    for field,label in (("level",tr("Уровень от","Minimum level")),
                                        ("threshold",tr("Порог EXE","Required EXE")),
                                        ("fee",tr("Плата за вход","Entry cost"))):
                        value = str(pair["entry"][field]) + ("" if field == "level" else "%")
                        yield line(f"#{hero} · HDD · {label}",tr("Как в игре","Game default"),value)
                for mode in ("normal","hdd"):
                    preset=pair[mode]
                for field,labels in (("rates",forms.STATS),("skills",forms.SLOTS)):
                    for i,(before,after) in enumerate(zip(forms.stock()[field],preset[field])):
                        if before!=after:
                            yield line(f"#{hero} · {mode} · {labels[i]} [{i+1}]",before,after)
    elif kind==".svsdata":
        from records import Records
        records=Records(a,doc)
        for key,row in doc["changes"].items():
            group,n=key.split("/")
            detail=records.detail(group,int(n))
            if int(n)!=row["prototype"]:yield line(group+"/id",row["prototype"],int(n))
            for field in detail["fields"]:
                name=field["key"]
                if name in row["fields"]:
                    yield line(key+" · "+field["label"]+" ["+name+"]",detail["original"][name],detail["values"][name])
    elif kind==".svsquests":
        import quest_editor as q
        for n,edit in q.document(path)["quests"].items():
            src,original=q.find_quest(a,int(n))
            new=q.effective_row(a,src,original,edit)
            for _,_,_,group in q.groups(original):
                for f in group:
                    if f.key in edit["fields"]:yield line("#"+n+" · "+f.key,q.node(original,f.path),q.node(new,f.path))
    elif kind==".svsskills":
        import skill_editor as s
        data=s.document(path)
        rows=s.skill_rows(a)
        table=s.UnlockTable(a)
        for n in sorted(data["skills"].keys()|data["assignments"].keys()):
            native=rows[int(n)]
            original=s.native_values(native)
            edits=s.snapshot(a,path,int(n))
            for k,v in edits["edits"].items():yield line("#"+n+" · "+k,original[k],v)
            old={str(r["hero"]):r["level"] for r in table.grants(native,{})}
            for h,v in edits["assignments"].items():yield line("#"+n+" · DbCharaPlayer #"+h,old.get(h),v or None)
    elif kind==".svsdialogue":
        import dialogue_editor as d
        data=d.document(path)
        index={v["asset"]:(en,v) for (_,en),v in d.scene_index(a).items()}
        for name in data["scenes"]:
            en,src=index[name]
            edits=d.saved_scene(data,src)
            view=d.scene_data(a.asset(name,"TextAsset")[1].read().m_Script,en,edits.get("lines"),edits.get("commands"))
            for r in view["lines"]+view["blocks"]:
                if r["text"]!=r["original"]:yield line(Path(name).name+" · "+str(r.get("line",r.get("anchor"))),r["original"],r["text"])
    elif kind==".svsclips":
        import native_clip as c
        for rel,values in c.groups(c.document(path)).items():
            c.render(a,rel,values)
            env=c.UnityPy.load(str(c.original(a,rel)))
            pool={str(obj.path_id):obj for obj in env.objects if obj.type.name=="AnimationClip"}
            for entry in values.values():
                original=c.defaults(pool[entry["pid"]].read_typetree())
                for k,v in entry["values"].items():
                    if original[k]!=v:yield line(entry["name"]+" · "+k,original[k],v)
    elif kind==".svsmaterials":
        import material_editor as m
        reader=m.MaterialReader(a)
        for k,values in m.document(path)["materials"].items():
            _,info=reader.resolve(k)
            original={f["key"]:f for f in info["fields"]}
            for name,v in m.checked_values(info,values).items():
                f=original[name]
                yield line(info["name"]+" · "+name,f.get("values",f.get("textureName")),v.get("values",v.get("name")))
    elif kind==".svsmap":
        from map_export import read_pose
        for key,row in doc["changes"].items():
            pose=read_pose(key,row)
            for f,base in (("offset",[0,0,0]),("angles",[0,0,0]),("scale",[1,1,1])):
                if pose[f]!=base:yield line(key+" · Δ "+f,base,pose[f])
        for k in ("added","removed","treasures","volumes","passable","routes","links","regions","environment"):
            for name,v in (doc.get(k) or {}).items():yield line(k+" · "+name,tr("По умолчанию","Default"),v)
    elif kind==".svshero":
        from hero_editor import definition
        src,_=definition(a,doc)
        yield line("DbCharaPlayer",src["id_"],doc["id"])
        for k in ("name","description","metal","crystal","decorateModel","normalRig","hddRig","media"):
            if doc.get(k):yield line(k,{"normalRig":src["base_model_num_"],"hddRig":src["trans_model_num_"]}.get(k),doc[k])
    elif kind==".svsmedia":
        from studio_media import QUERY
        for inner,h in doc["files"].items():
            src=a.db.execute(QUERY+"where p.inner_path=?",(inner,)).fetchone()
            yield line(inner,src[-2] if src else None,h)
    elif kind==".svsproject":
        from editor import prepare_document
        valid,_=prepare_document(a,doc)
        for group in valid.get("encounters",[valid]):
            for row in group["enemies"]:yield line("DbBattle #"+str(group["battle"]),row["sourceKind"]+" #"+str(row["sourceId"]),row)
    else:raise ValueError(path.name)


def matches(node,number,route="",any_key=False):
    if isinstance(node,dict):
        for k,x in node.items():
            where=route+"."+k if route else k
            if any_key and str(number) in re.split("[^0-9]+",k):yield where
            if isinstance(x,(dict,list)):yield from matches(x,number,where,any_key)
            elif (any_key or re.search("id|target|key|event|chara|enemy|item|quest|skill|map|attach|model|data|npc|battle|link|locat|effect|unlock|dungeon",k,re.I)) and (x==number and type(x)==int or str(x)==str(number)):
                yield where
            elif any_key and isinstance(x,str) and len(x)<65536 and re.search(r"(?<!\d)"+str(number)+r"(?!\d)",x):
                yield where
    elif isinstance(node,list):
        for i,x in enumerate(node):
            where=route+"["+str(i)+"]"
            if isinstance(x,(dict,list)):yield from matches(x,number,where,any_key)
            elif type(x)==int and x==number:yield where


def references(a,files,number):
    from quest_catalog import scene_index
    if number<=0:raise ValueError("ID > 0")
    for key,path in files:
        for field in matches(read_metadata(path),number,any_key=True):yield key+" · "+field
    query=a.query+"(a.asset glob '*/Db*.asset' or a.asset glob '*/Locator.asset') order by a.asset"
    skipped=set()
    def verified(path,checksum):
        if path in skipped:return None
        try:return a.open_bundle(a.checked_bundle(path,checksum))
        except (ValueError,OSError):
            skipped.add(path)
            return None
    for src in a.db.execute(query,("MonoBehaviour",)):
        name,bundle,checksum,index,pid=src
        if not (a.game/bundle).is_file() and bundle.lower().startswith("dlc/"):continue
        members=verified(bundle,checksum)
        if members is None:continue
        member=members[index]
        data=member.objects[pid].read_typetree()
        table=Path(name).name
        if table in ("DbItem.asset","Locator.asset"):table="/".join(name.split("/")[-5:])
        for i,row in enumerate(data.get("datas_",[data])):
            for field in matches(row,number):
                if field=="id_":continue
                yield table+" #"+str(row.get("id_",i))+" · "+field
    arg=re.compile(r"[,;]\s*0*"+str(number)+r"\s*(?=[,;]|$)")
    # A translated CSV may have a different PathID. Resolve it by the live
    # container address for read-only search. Export still requires the source hash.
    import UnityPy
    live={}
    unresolved=set()
    for (scene,en),src in scene_index(a).items():
        members=verified(src["bundle"],src["sha256"])
        if members is None:
            path=src["bundle"]
            try:
                if path not in live:live[path]=UnityPy.load(str(a.game/path))
                script=live[path].container[src["asset"]].read().m_Script
            except (OSError,ValueError,KeyError,AttributeError,IndexError):
                unresolved.add(path)
                continue
        else:script=members[src["member"]].objects[int(src["pathID"])].read().m_Script
        for i,row in enumerate(script.splitlines(),1):
            if arg.search(row):yield f"#{scene} {'EN' if en else 'JP'} · {i} · {re.split('[,;]',row)[0]}"

    for path in sorted(live.keys()-unresolved):
        yield "⚠ "+tr("Сцены прочитаны по адресу из изменённого файла","Scenes read by address from a modified file")+" · "+path
    for path in sorted((skipped-live.keys())|unresolved):
        yield "× "+tr("Источник пропущен, проверьте сборку","Skipped source, check game version")+" · "+path


def rehearsal(a,bin_dir,path,doc,temp,*,claim=False):
    import editor
    kind=path.suffixes[-2].lower()
    if kind==".svslook":
        from look_export import compile_set
        compile_set(a,bin_dir,path.parent.parent,[path],temp)
    elif kind==".svsforms":
        import combat_forms
        if path.name!=combat_forms.FILE:raise ValueError(path.name)
        combat_forms.export(a,bin_dir,doc,temp)
    elif kind==".svsdata":
        from records import Records
        import record_ids
        records=Records(a,doc)
        record_ids.sync(path.parent,records,check=not claim)
        records.export(temp)
    elif kind==".svsmap":
        from map_export import export_map
        export_map(a,path,bin_dir,output=temp)
    elif kind==".svsproject":editor.build(doc,a.game,temp,bin_dir)
    elif kind==".svshero":
        import hero_editor as h
        forms,_=h.hero_assets.validate_forms(path.parent,doc)
        media=h.hero_media.read(path.parent,doc.get("media",{}))
        h.export_hero(a,doc,bin_dir,temp,path.parent,forms,media)
    elif kind==".svsmedia":
        from studio_media import export
        export(a,bin_dir,path.parent,doc["files"],temp)
    elif kind==".svsquests":
        from quest_editor import export_quests
        export_quests(a,path)
    elif kind==".svsdialogue":
        from dialogue_editor import export_dialogues
        export_dialogues(a,path)
    elif kind==".svsskills":
        from skill_editor import export_skills
        export_skills(a,path,bin_dir)
    elif kind==".svsclips":
        from native_clip import export
        export(a,path)
    elif kind==".svsmaterials":
        from material_editor import export_bundles
        export_bundles(a,path)
    else:raise ValueError(path.name)


def reset_document(a,kind,data):
    if kind==".svsforms":
        import combat_forms
        combat_forms.validate(data,list(combat_forms.choices(a)))
        return not data["forms"]
    if kind==".svsmap":
        from map_detail import scene_source
        tables=("added","removed","treasures","volumes","passable","routes","links","regions")
        if (type(data.get("map"))!=int or data.get("changes")!={} or data.get("environment") is not None
                or any(data.get(k,{})!={} for k in tables)):return False
        return data.get("source")==scene_source(a,data["map"])[1]
    fields={".svsclips":"clips",".svsmedia":"files",".svsdata":"changes",".svsquests":"quests",
            ".svsmaterials":"materials",".svsdialogue":"scenes",".svsskills":"skills"}
    if kind not in fields or data.get(fields[kind])!={}:return False
    if kind==".svsskills":return data.get("assignments",{} if data["format"]==1 else None)=={}
    return True


def outputs(path):
    if path.suffix==".svsmod":
        with ZipFile(path) as z:
            if z.testzip():raise ValueError(path.name)
            manifest=json.loads(z.read("manifest.json"))
            yield "mod/"+manifest["id"].casefold(),sha(path)
            for entry in manifest["files"]:
                yield entry["path"].replace(chr(92),"/").casefold(),entry["sha256"]
    elif path.suffix==".bundle":yield path.name.casefold(),sha(path)


def review(game,bin_dir,root,request,*,on_error=None):
    files=list(documents(root))
    result=[]
    errors=0
    from project_output import ProjectOutput
    cmd=request["cmd"]
    folder=None
    if cmd=="export-project":
        folder=Path(os.environ.get("SVS_EDITOR_EXPORTS") or root/"Exports")
        folder.mkdir(parents=True,exist_ok=True)
    sources={k:sha(p) for k,p in files} if folder else {}
    exported=None
    with game_assets(game) as a,tempfile.TemporaryDirectory(dir=folder) as work:
        output=ProjectOutput(game,Path(work))
        if cmd=="references":
            for text in references(a,files,int(request["target"].strip().lstrip("#"))):result.append(text)
            errors=sum(row.startswith("×") for row in result)
        else:
            if not files:raise ValueError(tr("Нет сохранённых документов.","No saved documents."))
            from world_review import inspect
            for line in inspect(files):
                result.append(line)
                if on_error and line.startswith("× "):
                    on_error([k for k,_ in files if line.startswith("× "+k+" · ")],line)
            errors+=sum(line.startswith("×") for line in result)
            files=[(k,p) for k,p in files if not world_family(k)]
            looks=[(k,p) for k,p in files if k.lower().endswith(".svslook.json")]
            if looks and cmd in ("preflight","export-project"):
                from look_export import compile_set
                files=[(k,p) for k,p in files if (k,p) not in looks]
                keys=[k for k,_ in looks]
                try:
                    with tempfile.TemporaryDirectory() as out:
                        temp=Path(out)
                        products=compile_set(a,bin_dir,root,[p for _,p in looks],temp,request.get("lookVersion","1.0.0"))
                        for k in keys:
                            for file in products:
                                output.add(k,temp,file,tuple(outputs(file)))
                        result.append("✓ "+", ".join(keys)+" · "+products[-1].name)
                except Exception as e:
                    if on_error:on_error(keys,str(e),e)
                    result.append("× "+", ".join(keys)+" · "+str(e))
                    errors+=1
            skipped=0
            for key,path in files:
                try:
                    raw=path.read_bytes()
                    data=json.loads(raw)
                    kind=path.suffixes[-2].lower()
                    versions=(1,2,3,4,5) if kind==".svsproject" else (1,2) if kind in (".svsskills",".svsdialogue",".svsmaterials") else (1,)
                    if not isinstance(data,dict) or data.get("build")!=BUILD or type(data.get("format"))!=int or data["format"] not in versions:
                        raise ValueError("format / build")
                    if cmd=="compare":
                        result.extend(key+" · "+item for item in changes(a,path,data))
                        continue
                    if kind==".svsmaterials":
                        from material_editor import expand_materials
                        data=expand_materials(data)
                    if reset_document(a,kind,data):
                        result.append("– "+key+" · "+tr("Без изменений","Unchanged"))
                        skipped+=1
                        continue
                    if kind not in (".svslook",".svsforms") and not any(data.get(k) for k in ("clips","skills","assignments","changes","added","removed","passable","links","routes","environment","regions","volumes","treasures","quests","materials","scenes","files","prototype","battle","encounters")):
                        raise ValueError(tr("Нет правок для экспорта.","No changes to export."))
                    with tempfile.TemporaryDirectory() as out:
                        temp=Path(out)
                        old=os.environ.get("SVS_EDITOR_EXPORTS")
                        os.environ["SVS_EDITOR_EXPORTS"]=out
                        try:rehearsal(a,bin_dir,path,data,temp,claim=cmd=="export-project")
                        finally:
                            if old is None:os.environ.pop("SVS_EDITOR_EXPORTS",None)
                            else:os.environ["SVS_EDITOR_EXPORTS"]=old
                        products=[f for f in temp.rglob("*") if f.is_file()]
                        if not products:raise ValueError("0 files")
                        names=[output.add(key,temp,f,tuple(outputs(f))) for f in products]
                        if path.read_bytes()!=raw:raise ValueError(tr("Файл изменился извне.","External change."))
                        result.append("✓ "+key+" · "+str(len(products))+tr(" файлов"," files")+" · "+
                                      ", ".join(sorted(names)))
                except Exception as e:
                    if on_error:on_error([key],str(e),e)
                    result.append("× "+key+" · "+str(e))
                    errors+=1
            if files and skipped==len(files) and not looks:
                result.append("× "+tr("Нет правок для экспорта.","No changes to export."))
                errors+=1
            if cmd in ("preflight","export-project"):
                for line in output.finish():
                    result.append(line)
                    if on_error and line.startswith("× "):
                        on_error([k for k,_ in files if k in line],line)
                    errors+=int(line.startswith("×"))
            if folder and not errors:
                if not output.paths:
                    result.append("× "+tr("Нет файлов для игры.","No game files to export."))
                    errors+=1
                elif sources!=(after:={k:sha(p) for k,p in documents(root)}):
                    message=tr("Проект изменился во время сборки.","Project changed during build.")
                    if on_error:on_error(sorted(k for k in sources.keys()|after.keys() if sources.get(k)!=after.get(k)),message)
                    result.append("× "+message)
                    errors+=1
                else:
                    exported=str(output.publish(folder,sources))
                    result.append(tr("Экспорт сохранён · ","Export saved · ")+exported)
    return dict(lines=result,errors=errors,output=exported)


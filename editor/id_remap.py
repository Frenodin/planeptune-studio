"""Preview typed ID changes against a complete named workspace before publishing."""
import copy
import json
import re
from catalog import game_assets
from editor_text import tr
from records import Records,RANGES,KINDS
import record_ids
import workspace as ws

FILE="Records.svsdata.json"


def ids(db):
    return {kind:record_ids.custom(db,kind) for kind in RANGES}


def choices(db):
    return [dict(key=f"{kind}/{n}",number=n,label=tr(*KINDS[kind]),title=db.describe(kind,n)[0],
                 bounds="–".join(map(str,RANGES[kind])))
            for kind,numbers in ids(db).items() for n in sorted(numbers)]


def mapping(db,edits):
    if not isinstance(edits,dict) or not edits:raise ValueError(tr("Введите новые ID.","Enter new IDs."))
    changes={}
    for kind,numbers in ids(db).items():
        lo,hi=RANGES[kind]
        taken=set()
        for n in numbers:
            key=f"{kind}/{n}"
            new=edits.get(key,n)
            if type(new)!=int or not lo<=new<=hi:raise ValueError(f"{key} · {lo}…{hi}")
            if new in taken:raise ValueError(tr("Дублирование ID","Duplicate ID")+f" · {kind} #{new}")
            taken.add(new)
            if n!=new:changes[kind,n]=new
    if not changes or len(changes)!=len(edits):
        raise ValueError(tr("Выберите новые записи проекта и измените их ID.","Choose custom records and change their IDs."))
    return changes


class Plan:
    def __init__(self,moves):
        self.moves=dict(moves)
        for (kind,before),after in moves.items():
            if kind=="story":self.moves["scene",80000000+before]=80000000+after
        self.numbers={n for _,n in self.moves}
        self.lines=[]
        self.errors=[]
        self.file=""

    def note(self,field,n,new):
        self.lines.append(f"{self.file} · {field}    #{n} → #{new}")

    def unknown(self,path,value):
        if not isinstance(value,(int,str)):return
        for match in re.finditer(r"(?<!\d)\d{1,10}(?!\d)",str(value)):
            if int(match[0]) in self.numbers:
                self.errors.append(f"{self.file} · {path} · #{match[0]} · "+
                    tr("Не удалось определить тип ссылки.","Cannot identify reference type."))
                break

    def link(self,obj,key,kind,path):
        value=obj[key]
        if type(value) not in (str,int) or not re.fullmatch(r"[0-9]{1,10}",str(value)):
            raise ValueError(f"{self.file} · {path}")
        n=int(value)
        new=self.moves.get((kind,n))
        if new is not None:
            self.note(path,n,new)
            obj[key]=type(value)(new)

    def tables(self,doc):
        rows={}
        for key,edit in doc["changes"].items():
            kind,number=key.split("/")
            n=int(number)
            new=self.moves.get((kind,n),n)
            if n!=new:
                self.note(tr("Таблица","Table")+" · "+tr(*KINDS[kind]),n,new)
                if kind=="story":
                    self.note("DbQuestSub · event_id_",80000000+n,80000000+new)
                    self.note("StrQuest · name_id_",6000000+n,6000000+new)
            fields=edit["fields"]
            for field,value in fields.items():
                label=f"{key} · {field}"
                if kind=="shop" and field=="item" or kind=="reward" and re.fullmatch("item[0-9]+",field):
                    self.link(fields,field,"item",label)
                elif kind=="skill" and re.fullmatch("status[0-9]+",field):
                    self.link(fields,field,"effect",label)
                elif kind=="story" and field=="previous":
                    self.link(fields,field,"story",label)
                elif kind=="story" and field=="script":
                    nodes=json.loads(value)
                    initial=len(self.lines)
                    for i,node in enumerate(nodes):
                        if node["kind"]=="item":self.link(node,"a","item",f"{label}[{i}] · DATABASE_ITEM_ADD")
                        for extra in node.keys()-{"kind","lane","actor","text","a","b","c","time"}:
                            self.scan(node[extra],f"{label}[{i}].{extra}")
                    if len(self.lines)!=initial:fields[field]=json.dumps(nodes,ensure_ascii=False,separators=(",",":"))
            for extra in edit.keys()-{"prototype","fields"}:self.scan(edit[extra],key+"."+extra)
            target=f"{kind}/{new}"
            if target in rows:raise ValueError(target)
            rows[target]=edit
        doc["changes"]=rows
        for key in doc.keys()-{"format","build","changes"}:self.scan(doc[key],key)

    def quests(self,a,doc,before,after):
        from quest_editor import effective_row,find_quest
        for key,entry in doc["quests"].items():
            source,native=find_quest(a,int(key))
            row=effective_row(a,source,native,entry,before)
            fields=entry["fields"]
            for name in list(fields):
                label=f"#{key} · {name}"
                if name.endswith(".target_"):
                    match=re.fullmatch(r"event_\.occur_\.require_\[(\d+)\]\.target_",name)
                    rule=row["event_"]["occur_"]["require_"][int(match[1])] if match else row[name.split(".")[0]]
                    t=rule["type_"]
                    if t in (3,4,5,9):self.link(fields,name,"item" if t==9 else "story",label)
                    elif t==0:self.unknown(label,fields[name])
                elif name=="event_.event_id_":self.link(fields,name,"scene",label)
                elif name=="event_.locate_.data_[0]" and row["event_"]["locate_"]["timing_"]==7:
                    self.link(fields,name,"story",label)
                elif name=="target_.target_data_" and row["order_type_"] not in (1,3):
                    self.link(fields,name,"item",label)
            effective_row(a,source,native,entry,after)

    def dialogues(self,a,doc):
        from scene_commands import _COUNTS
        from quest_catalog import scene_index,scene_data,scene_delimiter
        from dialogue_editor import saved_scene
        sources={s["asset"]:(en,s) for (_,en),s in scene_index(a).items()}
        for name,entry in doc["scenes"].items():
            if not entry.get("commands"):continue
            en,source=sources[name]
            saved_scene(doc,source)
            raw=a.asset(name,"TextAsset")[1].read().m_Script
            sep=scene_delimiter(raw)
            for key,block in entry["commands"].items():
                lines=block.split("\n")
                for i,text in enumerate(lines):
                    cells=text.split(sep)
                    label=f"{name} · {key}[{i}] · {cells[0]}"
                    if cells[0]=="DATABASE_ITEM_ADD":
                        self.link(cells,1,"item",label)
                        lines[i]=sep.join(cells)
                    elif cells[0] not in _COUNTS:self.unknown(label,text)
                entry["commands"][key]="\n".join(lines)
            scene_data(raw,en,entry["lines"],entry["commands"])

    def scan(self,obj,path=""):
        # Unknown extensions cannot be safely patched by a global search and replace.
        if isinstance(obj,dict):
            for key,value in obj.items():
                label=path+"."+key
                if key in ("title","name","text","description","actor","sha256","build","pathID","asset","format"):continue
                if re.fullmatch(r"\d+",key):self.unknown(label,key)
                self.scan(value,label)
        elif isinstance(obj,list):
            for i,value in enumerate(obj):self.scan(value,f"{path}[{i}]")
        else:self.unknown(path,obj)

    def visit(self,a,doc,before,after):
        kind=self.file.lower().split(".")[-2]
        if kind=="svsquests":self.quests(a,doc,before,after)
        elif kind=="svsdialogue":self.dialogues(a,doc)
        elif kind=="svsmap":
            for key,chest in doc.get("treasures",{}).items():
                for i,item in enumerate(chest["items"]):self.link(item,"id","item",f"treasures.{key}.items[{i}]")
            self.possible(doc,"",{"treasures"})
        elif kind=="svsproject":
            for group in doc.get("encounters",[doc]):
                for i,enemy in enumerate(group.get("enemies",[group])):
                    if "item" in enemy.get("reward",{}):
                        self.link(enemy["reward"],"item","item",f"{group.get('battle')} · enemies[{i}].reward.item")
            self.possible(doc,"",{"reward"})
        elif kind=="svsskills":
            for skill,fields in doc["skills"].items():
                for key in fields:
                    if re.fullmatch(r"unusual_id_\[\d+\]",key):self.link(fields,key,"effect",skill+"."+key)
            for key in ("skills","assignments"):
                if key in doc:
                    mapped={}
                    for number,data in doc[key].items():
                        new=self.moves.get(("skill",int(number)),int(number))
                        if str(new) in mapped:raise ValueError(key+" · "+str(new))
                        if new!=int(number):self.note(key,int(number),new)
                        mapped[str(new)]=data
                    doc[key]=mapped
        elif kind=="svsforms":
            for hero,pair in doc["forms"].items():
                for mode in ("normal","hdd"):
                    slots=pair[mode]["skills"]
                    for i in range(len(slots)):self.link(slots,i,"skill",f"{hero}.{mode}.skills[{i}]")
        elif kind=="svsobjects":
            for entry in doc["entries"]:
                if entry["kind"]=="treasure":self.link(entry,"record","item","treasure · "+entry["id"])
                elif entry["kind"]=="trigger":self.unknown(entry["kind"],entry["record"])
        elif kind=="svsdata":self.scan(doc)
        else:self.possible(doc,"",set())

    def possible(self,obj,path,skip):
        if isinstance(obj,dict):
            for key,value in obj.items():
                if key in skip:continue
                label=path+"."+key
                if re.search(r"reference|target|effect|skill|quest|item|record|link|event|script|unknown|condition|custom|(?:^|_)id_?$",key,re.I):
                    self.scan(value,label)
                else:self.possible(value,label,skip)
        elif isinstance(obj,list):
            for i,value in enumerate(obj):self.possible(value,f"{path}[{i}]",skip)


def run(game,root,doc,request):
    from editor import json_bytes
    from world_review import read_metadata
    cmd=request["cmd"]
    if {key:ws.current(path) for key,path in ws.documents(root)}!=doc["files"]:
        raise ValueError(tr("Состав проекта изменился. Откройте его заново.","Project files changed. Reopen it."))
    if FILE not in doc["files"]:return dict(idRows=[],issues=[],plan=[])
    if not record_ids.enabled(root):raise ValueError(tr("Укажите библиотеку модов.","Select a mod library."))
    with game_assets(game) as a:
        data=json.loads(ws.historical(root,doc["files"][FILE]))
        db=Records(a,data)
        if cmd=="id-list":return dict(idRows=choices(db))
        plan=Plan(mapping(db,request["remap"]))
        plan.file=FILE
        table=copy.deepcopy(data)
        plan.tables(table)
        updated=Records(a,table)
        before,after=ids(db),ids(updated)
        profile=record_ids.sync(root,updated,check=True)
        changed={FILE:json_bytes(table)}
        for path,digest in sorted(doc["files"].items()):
            if path==FILE:continue
            plan.file=path
            try:
                entry=read_metadata(ws.safe(root,path))
                old=copy.deepcopy(entry)
                plan.visit(a,entry,before,after)
                if old!=entry:
                    if not path.lower().endswith(".json"):raise ValueError(path)
                    changed[path]=json_bytes(entry)
            except (ValueError,TypeError,KeyError,IndexError) as error:
                plan.errors.append(path+" · "+str(error))
        token=ws.revision(dict(project=ws.revision(doc),profile=profile,remap=request["remap"],
                               files={key:ws.fingerprint(raw) for key,raw in changed.items()}))
        if cmd=="id-preview":
            return dict(idRows=choices(db),plan=plan.lines,issues=plan.errors,
                        approval=token if not plan.errors else None,idProfile=profile)
        if plan.errors or token!=request.get("approval"):
            raise ValueError(tr("Обновите план замены.","Refresh the change plan."))
        if {key:ws.current(path) for key,path in ws.documents(root)}!=doc["files"]:
            raise ValueError(tr("Файлы изменились.","Files changed."))
        rows=choices(updated)
        record_ids.sync(root,updated,profile,prior=db)
        ws.publish_batch(root,doc,changed,"remap")
        return dict(idRows=rows,plan=plan.lines,issues=[],idProfile=profile)

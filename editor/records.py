"""Editable catalog records. Keep only changes in projects, verify native bundles at export."""
import copy
import story_scene
import record_camera
import hashlib
import json
import re
import tempfile
import uuid
from pathlib import Path
from catalog import GameAssets
from catalog_names import LOCALIZED,ORIGINAL
from editor_text import tr
from item_catalog import item_tables,item_names
from stand import BUILD,PROJECTS,MANAGER,export_folder
from skill_editor import CHOICES,FIELDS,SIGNED,SLOTS,checked_values
from skill_unlocks import UnlockTable

ITEMS=[("Расходники","Consumables"),("Оружие","Weapons"),("Броня","Armor"),("Костюмы","Costumes"),
       ("Аксессуары","Accessories"),("Диски","Discs"),("Материалы","Materials"),("Ключевые","Key items")]
KINDS={"item":("Предметы","Items"),"shop":("Магазины","Shops")}
SHOP=[("Предметы","Items"),("Оружие","Weapons"),("Аксессуары","Accessories"),("Арена","Arena")]
KINDS.update(effect=("Эффекты состояний","Status effects"),skill=("Навыки и EXE","Skills and EXE"))
KINDS.update(ai=("ИИ противников","Enemy AI"),reward=("Награды квестов","Quest rewards"))
KINDS.update(story=("Свои квесты и сцены","Custom quests and scenes"),camera=("Боевые камеры","Battle cameras"))
RANGES={"story":(80001,89999),"skill":(15000,19999),"effect":(31,999),"item":(600001,699999),"shop":(95000,99999)}


def field(key,ru,en,low=None,high=None,options=None):
    return dict(key=key,label=tr(ru,en),minimum=low,maximum=high,
                options=[dict(value=str(k),label=str(v)) for k,v in (options or {}).items()])


def validate(fields,values):
    if not isinstance(values,dict) or set(values)!={f["key"] for f in fields}:
        raise ValueError(tr("Состав полей изменился. Откройте запись заново.","Fields changed. Reopen this record."))
    result={}
    for f in fields:
        k=f["key"]
        raw=values[k]
        if not isinstance(raw,str):raise ValueError(k)
        choices=f["options"]
        if choices and raw not in {v["value"] for v in choices}:raise ValueError(f["label"]+" · "+raw)
        if f["minimum"] is None:
            if len(raw)>(262144 if k=="script" else 1024) or any(ord(c)<32 and c not in "\r\n" for c in raw):raise ValueError(k)
            result[k]=raw
        else:
            lo,hi=f["minimum"],f["maximum"]
            if not re.fullmatch(r"-?\d{1,10}",raw) or not lo<=int(raw)<=hi:
                raise ValueError(f["label"]+f" · {lo}…{hi}")
            result[k]=int(raw)
    return result


class Records:
    def __init__(self,a,document,*,positions=None):
        self.a=a
        self.changes=document["changes"]
        self.items={}
        self.assets={}
        self.tables={}
        self.sources={}
        for src,rows in item_tables(a):
            self.tables[src["asset"]]=rows
            for r in rows:
                self.items[r["id_"]]=r
                self.sources[r["id_"]]=src["asset"]
        self.local={r["id_"]:r for r in a.rows(LOCALIZED[:-6])[1]}
        self.english={r["id_"]:r for r in a.rows(ORIGINAL[:-6])[1]}
        self.texts=set(self.local)|set(self.english)
        self.shop=self.table("DbShop")
        self.base={"item":self.items,"shop":self.shop}
        self.titles={k:item_names(v["name_id_"],self.local,self.english) for k,v in self.items.items()}
        self.init_more()
        self.output={}
        self.resolved={}
        self.deleted=set()
        self.custom_names={}
        for kind in KINDS:
            for key,edit in self.changes.items():
                if key.startswith(kind+"/"):
                    number=int(key.split("/")[1])
                    if key!=f"{kind}/{number}":raise ValueError(key)
                    try:self.apply(kind,number,edit)
                    except (ValueError,TypeError,KeyError,IndexError,OverflowError) as error:
                        if positions is None:raise
                        raise ValueError(positions.get(key,key)+" · "+str(error)) from error
        if any(k.split("/")[0] not in KINDS for k in self.changes):raise ValueError("Record type")

    def init_more(self):
        self.effects=self.table("DbUnusual")
        self.unlocks={r["data_id_"]:r for r in self.a.rows("DbUnlock")[1] if r["type_"]==0}
        self.skills={k:r for k,r in self.table("DbSkill").items() if k in self.unlocks}
        self.base.update(effect=self.effects,skill=self.skills)
        self.heroes=self.table("DbCharaPlayer")
        self.bindings=[]
        self.extra_titles={}
        self.init_advanced()

    def init_advanced(self):
        from record_ai import Behaviors
        from quest_catalog import TABLES,QUEST_TEXT,ORDER_TEXT
        self.ai=Behaviors(self.a,self.table("DbCharaEnemy"))
        self.ai_changes={}
        self.scripts={}
        self.base["story"]={41010:self.table("DbQuestSub")[41010]}
        self.cam_path,self.cam_tree,self.base["camera"]=record_camera.settings(self.a)
        self.base["ai"]={n:self.ai.enemies[n] for n in self.ai.paths}
        self.base["reward"]={}
        self.reward_table={}
        self.quest_names={}
        for name in TABLES:
            orders=name=="DbTweetOrder"
            text={r["id_"]:tr(r["jpText_"],r["enText_"]) for r in self.a.rows(ORDER_TEXT if orders else QUEST_TEXT)[1]}
            for n,r in self.table(name).items():
                self.base["reward"][n]=r
                self.reward_table[n]=name
                self.quest_names[n]=text.get(r["title_id_" if orders else "name_id_"]) or f"#{n}"

    def advanced_description(self,kind,n):
        if kind=="story":return self.extra_titles.get(("story",n),tr("Новая история · шаблон","New story · template")),tr("Сцена","Scene"),"DbQuestSub"
        if kind=="camera":return tr("Режим ","Mode ")+str(n-1),"BattleCamera",self.cam_path
        if kind=="ai":
            r=self.ai.enemies[n]
            return self.native_name(r),tr("Действия ","Actions ")+str(r["chara_action_id_"]),self.ai.paths[n]
        name=self.reward_table[n]
        label={"DbQuestMain":("Сюжет","Story"),"DbQuestSub":("Побочные","Side quests"),
               "DbQuestSkit":("Сценки","Skits"),"DbTweetOrder":("Поручения","Orders")}[name]
        return self.quest_names[n],tr(*label),name

    def advanced_defaults(self,kind,row):
        if kind=="story":return dict(name="",map=102001,previous=0,bg=116,music=0,share=0,left="",right="",script=story_scene.DEFAULT)
        if kind=="camera":return record_camera.defaults(row)
        if kind=="ai":return {f["key"]:v for _,_,f,v,_,_ in self.ai.slots(row["id_"])}
        if "reward_" not in row:return dict(share=row["achieve_share_"])
        values={}
        for i,r in enumerate(row["reward_"]["reward_item_"]):
            values["item"+str(i)]=r["item_id_"]
            values["count"+str(i)]=r["count_"]
        return values

    def advanced_schema(self,kind,row):
        if kind=="story":return story_scene.fields(self)
        if kind=="camera":return [field(k,ru,en) for k,ru,en,lo,hi in record_camera.FIELDS]
        if kind=="ai":return [f for _,_,f,_,_,_ in self.ai.slots(row["id_"])]
        if "reward_" not in row:return [field("share","Доля веры","Shares",0,100)]
        options={0:tr("Нет","None")}
        options.update({n:f"#{n} · {self.title(n)}" for n in self.ids("item")})
        fields=[]
        for i in range(len(row["reward_"]["reward_item_"])):
            fields.append(field("item"+str(i),"Предмет "+str(i+1),"Item "+str(i+1),0,99999999,options))
            fields.append(field("count"+str(i),"Количество","Quantity",0,999))
        return fields

    def apply_advanced(self,kind,n,src,row,v,original):
        if kind=="story":
            row.update(story_scene.apply(self,n,v))
            return
        if kind=="camera":
            record_camera.apply(self.cam_tree,row,v)
            self.ai_changes[self.cam_path]=self.cam_tree
            return
        if kind=="ai":
            self.ai_changes[self.ai.paths[n]]=self.ai.apply(n,v)
            return
        if "reward_" not in row:row["achieve_share_"]=v["share"]
        else:
            for i,r in enumerate(row["reward_"]["reward_item_"]):
                item=v["item"+str(i)]
                count=v["count"+str(i)]
                if bool(item)!=bool(count):raise ValueError(tr("Укажите предмет и количество вместе.","Set both item and quantity."))
                r.update(item_id_=item,count_=count)
        self.write(self.reward_table[n],n,row)

    def native_name(self,r):
        return tr(*item_names(r["name_id_"],self.local,self.english)[:2])

    def more_defaults(self,kind,r):
        if kind=="effect":
            return dict(name=self.native_name(r),power=r["power_"],duration=r["time_"],interval=r["interval_"])
        if kind=="skill":
            unlock=self.unlocks[r["id_"]]
            values=dict(name=self.native_name(r),description=self.local.get(r["description_id_"],{}).get("jpText_",""),
                        action=r["id_"],hero=unlock["key_chara_id_"],level=unlock["key_level_"])
            for k,_,_ in FIELDS:values[k]=int(r[k])
            values.update({"status"+str(i):v for i,v in enumerate(r["unusual_id_"])})
            return values
        return self.advanced_defaults(kind,r)

    def more_schema(self,kind,row):
        if kind=="effect":
            return [field("name","Название","Name"),field("power","Сила","Power",-99999,99999),
                    field("duration","Длительность, кадров","Duration, frames",0,999999),
                    field("interval","Интервал, кадров","Interval, frames",0,999999)]
        if kind=="skill":
            animations={n:f"#{n} · {self.native_name(r)} · {r['action_name_']}" for n,r in self.skills.items()
                        if r["skill_type_"]==row["skill_type_"]}
            heroes={n:f"#{n} · {self.native_name(r)}" for n,r in self.heroes.items()}
            fields=[field("name","Название","Name"),field("description","Описание","Description"),
                field("action","Анимация и постановка","Animation and direction",1,99999,animations),
                field("hero","Герой для копии","Hero for copy",1,10,heroes),
                field("level","Уровень изучения","Learn at level",1,999)]
            for k,ru,en in FIELDS:
                options=dict(enumerate(tr(*CHOICES[k]).split("|"))) if k in CHOICES else {}
                fields.append(field(k,ru,en,-99999 if k in SIGNED else int(k=="hit_count_"),999999,options))
            statuses={0:tr("Нет","None")}
            for n in self.ids("effect"):statuses[n]=f"#{n} · "+self.more_description("effect",n)[0]
            for i in range(10):fields.append(field("status"+str(i),f"Состояние {i+1}",f"Status {i+1}",0,999, statuses))
            return fields
        return self.advanced_schema(kind,row)

    def apply_more(self,kind,n,src,row,v,original):
        if kind not in ("skill","effect"):return self.apply_advanced(kind,n,src,row,v,original)
        new=n!=src["id_"]
        text_base=(130000000 if kind=="effect" else 140000000)+2*n
        if new or v["name"]!=original["name"]:
            self.set_text(row,"name_id_",v["name"],text_base)
            self.extra_titles[kind,n]=v["name"]
        if kind=="effect":
            row.update(power_=v["power"],time_=v["duration"],interval_=v["interval"])
            if row["time_"] and row["interval_"]>row["time_"]:raise ValueError(tr("Интервал больше длительности.","Interval exceeds duration."))
            self.write("DbUnusual",n,row)
            return
        if new or v["description"]!=original["description"]:
            self.set_text(row,"description_id_",v["description"],text_base+1)
        if not new and v["hero"]!=original["hero"]:
            raise ValueError(tr("Для смены героя создайте копию навыка.","Create a copy to change the hero."))
        action=self.skills[v["action"]]
        for k in ("action_name_","target_effect_name_","base_direction_no_","trans_direction_no_","icon_name_"):
            row[k]=action[k]
        values={k:v[k] for k,_,_ in FIELDS}
        values.update({slot:v["status"+str(i)] for i,slot in enumerate(SLOTS)})
        for k,value in checked_values(src,values,set(self.ids("effect"))).items():
            if k in SLOTS:row["unusual_id_"][SLOTS.index(k)]=value
            else:row[k]=value
        if new or v["level"]!=original["level"] or v["action"]!=original["action"]:
            hero=v["hero"]
            table=UnlockTable(self.a)
            grant=next(g for g in table.grants(row,{str(hero):v["level"]}) if g["hero"]==hero)
            uid=grant["id"]
            u=copy.deepcopy(self.unlocks[src["id_"]])
            u.update(id_=uid,key_chara_id_=hero,key_level_=v["level"],data_id_=n)
            self.write("DbUnlock",uid,u)
            old=[i for i,r in self.skills.items() if self.unlocks[i]["key_chara_id_"]==hero and
                 r["skill_type_"]==row["skill_type_"] and r["action_name_"]==row["action_name_"]]
            if not old:raise ValueError(tr("У героя нет этой анимации.","Hero has no such animation."))
            if n not in old:self.bindings.append(dict(hero=hero,skill=n,unlock=uid,exe=row["skill_type_"]==4,originals=sorted(old)))
        self.write("DbSkill",n,row)

    def more_description(self,kind,n):
        r=self.row(kind,n)
        if kind=="effect":
            return self.extra_titles.get((kind,n),self.native_name(r)),tr("Тип ","Type ")+str(r["buff_type_"]),"DbUnusual"
        if kind=="skill":
            return self.extra_titles.get((kind,n),self.native_name(r)),tr(*CHOICES["type"]).split("|")[r["skill_type_"]],"DbSkill"
        return self.advanced_description(kind,n)


    def table(self,name):
        src,rows=self.a.rows(name)
        self.tables[src["asset"]]=rows
        return {r["id_"]:r for r in rows}

    def write(self,asset,number,row):
        if not asset.startswith("Assets/"):asset=self.a.rows(asset)[0]["asset"]
        self.output.setdefault(asset,{})[number]=row

    def set_text(self,row,attr,text,number):
        if not text.strip() and attr=="name_id_":raise ValueError(tr("Введите название.","Enter a name."))
        if number in self.texts:raise ValueError(f"StrDatabase #{number}")
        self.texts.add(number)
        row[attr]=number
        for src,index in [(LOCALIZED,self.local),(ORIGINAL,self.english)]:
            entry=copy.deepcopy(index[100001])
            entry.update(id_=number,jpText_=text,enText_=text,tag_="")
            self.write(src,number,entry)

    def title(self,n):
        if n in self.custom_names:return self.custom_names[n]
        ru,en,jp=self.titles[n]
        return tr(ru,en)

    def row(self,kind,number):
        if (kind,number) in self.resolved:return self.resolved[kind,number]
        return self.base[kind][number]

    def ids(self,kind):
        return sorted(set(self.base[kind])|{n for k,n in self.resolved if k==kind})

    def defaults(self,kind,row):
        if kind=="item":
            n=row["id_"]
            name=self.titles[n][0]
            desc=self.local.get(row["description_id_"],{}).get("jpText_","")
            if not desc:desc=self.english.get(row["description_id_"],{}).get("enText_","")
            values=dict(name=name,description=desc,stock=row["stock_max_"],buy=row["money_buy_"],sell=row["money_sell_"],model=n)
            values.update({k[:-1]:v for k,v in row["param_"].items()})
            values.update({"attr"+str(i):v for i,v in enumerate(row["attribute_"]["power_"])})
            return values
        if kind=="shop":
            return dict(item=row["item_id_"],shop=row["shop_type_"],active=1,condition=row["id_"])
        return self.more_defaults(kind,row)

    def schema(self,kind,row):
        if kind=="item":
            category=row["category_"]
            models={n:f"#{n} · {self.title(n)}" for n,r in self.items.items() if r["category_"]==category
                    and (category not in (1,3) or r["custom_"][0]==row["custom_"][0])}
            result=[field("name","Название","Name"),field("description","Описание","Description"),
                field("buy","Цена покупки","Buy price",0,99999999),field("sell","Цена продажи","Sell price",0,99999999),
                field("stock","В запасе до","Stock limit",1,999),
                field("model","Модель и привязки" if category else "Эффект предмета","Model and bindings" if category else "Item effect",1,99999999,models)]
            result.extend(field(k[:-1],k[:-1].upper(),k[:-1].upper(),-99999,99999) for k in row["param_"])
            for i in range(len(row["attribute_"]["power_"])):
                result.append(field("attr"+str(i),"Атрибут "+str(i+1),"Attribute "+str(i+1),-9999,9999))
            return result
        if kind=="shop":
            goods={n:f"#{n} · {self.title(n)} · {self.row('item',n)['money_buy_']}" for n in self.ids("item")}
            timing={0:tr("Сразу","Immediately")}
            for n,r in self.shop.items():
                timing[n]=f"#{n} · "+self.title(r["item_id_"])+" · "+" / ".join(
                    str(t["target_"]) for t in r["start_timing_require_"] if t["type_"])
            return [field("shop","Магазин","Shop",1,4,{i+1:tr(*v) for i,v in enumerate(SHOP)}),
                    field("item","Товар · цена","Item · price",1,99999999,goods),
                    field("condition","Доступность как у","Availability from",0,99999,timing),
                    field("active","В продаже","For sale",0,1,{1:tr("Да","Yes"),0:tr("Нет","No")})]
        return self.more_schema(kind,row)

    def apply(self,kind,n,edit):
        origin=edit["prototype"]
        if type(origin)!=int or origin not in self.base[kind]:raise ValueError(f"{kind} #{origin}")
        new=origin!=n
        if new:
            lo,hi=RANGES.get(kind,(0,-1))
            if not lo<=n<=hi or n in self.base[kind]:raise ValueError(f"ID · {lo}…{hi}")
        src=self.base[kind][origin]
        row=copy.deepcopy(src)
        row["id_"]=n
        original=self.defaults(kind,src)
        changes=edit["fields"]
        v=validate(self.schema(kind,src),{**{k:str(x) for k,x in original.items()},**changes})
        if kind=="item":
            for i,(k,attr) in enumerate([("name","name_id_"),("description","description_id_")]):
                if new or v[k]!=original[k]:
                    self.set_text(row,attr,v[k],110000000+2*n+i)
            if new or "name" in changes:self.custom_names[n]=v["name"]
            model=self.items[v["model"]]
            row.update(stock_max_=v["stock"],money_buy_=v["buy"],money_sell_=v["sell"],
                       custom_=copy.deepcopy(model["custom_"]),icon_name_=model["icon_name_"])
            row["param_"]={k:v[k[:-1]] for k in src["param_"]}
            row["attribute_"]["power_"]=[v["attr"+str(i)] for i in range(len(src["attribute_"]["power_"]))]
            self.write(self.sources[origin],n,row)
        elif kind=="shop":
            row.update(shop_type_=v["shop"],item_id_=v["item"])
            if v["condition"]:
                row["start_timing_require_"]=copy.deepcopy(self.shop[v["condition"]]["start_timing_require_"])
            else:
                for t in row["start_timing_require_"]:
                    for k in t:t[k]=0
            if not v["active"]:self.deleted.add((kind,n))
            self.write("DbShop",n,row if v["active"] else None)
        else:self.apply_more(kind,n,src,row,v,original)
        self.resolved[kind,n]=row

    def describe(self,kind,n):
        row=self.row(kind,n)
        if kind=="item":
            return self.title(n),tr(*ITEMS[row["category_"]]),self.sources.get(n) or self.sources[self.changes[f"item/{n}"]["prototype"]]
        if kind=="shop":
            i=row["item_id_"]
            title=f"{self.title(i)}  #{i}  ·  {self.row('item',i)['money_buy_']}"
            if (kind,n) in self.deleted:title=tr("Снято · ","Removed · ")+title
            return title,tr(*SHOP[row["shop_type_"]-1]),"DbShop"
        return self.more_description(kind,n)

    def listing(self,kind):
        options=[]
        for n in self.ids(kind):
            title,group,_=self.describe(kind,n)
            options.append(dict(id=n,title=title,group=group,changed=f"{kind}/{n}" in self.changes))
        return options

    def detail(self,kind,n):
        entry=self.changes.get(f"{kind}/{n}",dict(prototype=n,fields={}))
        origin=entry["prototype"]
        src=self.base[kind][origin]
        values={k:str(v) for k,v in self.defaults(kind,src).items()}
        title,group,source=self.describe(kind,n)
        if not source.startswith("Assets/"):source=self.a.rows(source)[0]["asset"]
        left,right=RANGES.get(kind,(0,-1))
        next_id=next((i for i in range(left,right+1) if i not in self.base[kind] and (kind,i) not in self.resolved),0)
        return dict(id=n,prototype=origin,title=title,group=group,source=source,next=next_id,fields=self.schema(kind,src),
                    original=values,values={**values,**entry["fields"]})

    def fields_export(self,folder):
        from editor import package,json_bytes
        from stand import MOD,PORTABLE
        entries=[]
        maps={"item":("DbItem",dict(buy="money_buy_",sell="money_sell_",stock="stock_max_")),
              "skill":("DbSkill",{k:k for k in ("cost_","skill_power_","break_power_","hit_count_")})}
        for key,edit in sorted(self.changes.items()):
            kind,num=key.split("/")
            n=int(num)
            if kind not in maps or n!=edit["prototype"] or edit["fields"].keys()-maps[kind][1].keys():
                raise ValueError(tr("Для этой правки нужен экспорт таблиц.","Use table export for this change.")+" "+key)
            table,names=maps[kind]
            for k,raw in sorted(edit["fields"].items()):
                field=names[k]
                value=int(raw)
                if not 0<=value<=2147483647:raise ValueError(field)
                entries.append(dict(format=1,table=table,record=n,field=field,original=self.base[kind][n][field],value=value))
        if not entries:raise ValueError(tr("Нет сохранённых изменений.","No saved changes."))
        target=folder/uuid.uuid4().hex[:12]
        adapter="local.svs.studio.fields"
        identity="local.svs.records."+hashlib.sha256(json_bytes(entries)).hexdigest()[:16]
        dll=(MOD if PORTABLE else MANAGER/"gui/bin")/"Editor/StudioFields.dll"
        files={f"StudioFields/Changes/{identity}/{i}.svsfield.json":json_bytes(e) for i,e in enumerate(entries)}
        folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            stage=Path(temp)/"mods"
            stage.mkdir()
            package(stage,adapter,"1.1.0",[],{"StudioFields/StudioFields.dll":dll.read_bytes()})
            package(stage,identity,"1.0.0",[(adapter,">=1.1.0 <2.0.0")],files)
            stage.rename(target)
        return dict(path=str(target),total=len(entries))

    def export(self,folder):
        import UnityPy
        if not self.output and not self.ai_changes:raise ValueError(tr("Нет сохранённых изменений.","No saved changes."))
        reader=GameAssets(self.a.game,self.a.db)
        bundles={}
        for asset,tree in self.ai_changes.items():
            src,obj=reader.asset(asset,"MonoBehaviour")
            obj.save_typetree(tree)
            bundles.setdefault(src["bundle"],[]).append((src,obj,tree))
        for asset,edits in self.output.items():
            src,obj=reader.asset(asset,"MonoBehaviour")
            tree=obj.read_typetree()
            existing={r["id_"] for r in tree["datas_"]}
            rows=[edits.get(r["id_"],r) for r in tree["datas_"] if edits.get(r["id_"],r) is not None]
            extra=[edits[n] for n in sorted(set(edits)-existing) if edits[n] is not None]
            cut=len(rows)
            while cut and not rows[cut-1]["id_"]:cut-=1
            rows[cut:cut]=extra
            tree["datas_"]=rows
            obj.save_typetree(tree)
            bundles.setdefault(src["bundle"],[]).append((src,obj,tree))
        folder.mkdir(parents=True,exist_ok=True)
        target=folder/uuid.uuid4().hex[:12]
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            stage=Path(temp)/"bundle"
            for rel,group in bundles.items():
                out=stage/rel
                out.parent.mkdir(parents=True,exist_ok=True)
                out.write_bytes(group[0][1].assets_file.parent.save("lz4"))
                bundle,=UnityPy.load(out.read_bytes()).files.values()
                members=list(bundle.files.values())
                for src,obj,tree in group:
                    if members[src["member"]].objects[int(src["pathID"])].read_typetree()!=tree:
                        raise ValueError(src["asset"])
            if self.scripts:
                folder=stage/"BepInEx/plugins/StudioStory"
                (folder/"Resources").mkdir(parents=True)
                for name,payload in self.scripts.items():
                    path=folder/"Resources"/name
                    path.write_bytes(payload)
                    if path.read_bytes()!=payload:raise ValueError(name)
                dll="StudioStory.dll"
                (folder/dll).write_bytes(((MANAGER.parents[1] if (MANAGER.parents[1]/"Planeptune.portable").is_file() else MANAGER/"gui/bin")/"Editor"/dll).read_bytes())
            if self.bindings:
                folder=stage/"BepInEx/plugins/StudioSkillAssignments"
                folder.mkdir(parents=True)
                (folder/"assignments.json").write_text(json.dumps(self.bindings,indent=2),"utf-8")
                dll="StudioSkillAssignments.dll"
                (folder/dll).write_bytes(((MANAGER.parents[1] if (MANAGER.parents[1]/"Planeptune.portable").is_file() else MANAGER/"gui/bin")/"Editor"/dll).read_bytes())
            stage.rename(target)
        return dict(path=str(target),total=len(self.changes),bundles=sorted(bundles))


def command(a,request,projects=PROJECTS,output=None):
    from editor import atomic,json_bytes
    import record_ids
    path=projects/"Records.svsdata.json"
    data=path.read_bytes() if path.exists() else b""
    doc=json.loads(data) if data else dict(format=1,build=BUILD,changes={})
    if doc.get("format")!=1 or doc.get("build")!=BUILD:raise ValueError(str(path))
    revision=hashlib.sha256(data).hexdigest()
    cmd=request["cmd"]
    if cmd=="story-fx":return story_scene.effect(a,request["id"])
    if cmd=="backdrop":return story_scene.backdrop(a,request["id"])
    if cmd!="list" and request.get("revision")!=revision:
        raise ValueError(tr("Проект изменился. Откройте его заново.","Project changed. Reopen it."))
    kind=request["kind"]
    n=request.get("id")
    if kind not in KINDS or (n is not None and type(n)!=int):raise ValueError("ID")
    key=f"{kind}/{n}"
    if cmd=="reset":doc["changes"].pop(key,None)
    db=Records(a,doc)
    if cmd in ("table-write","table-preview","table-apply"):
        import table_exchange
        return table_exchange.command(projects,db,doc,request)
    if cmd in ("ids","reserve","release"):
        return record_ids.query(projects,db,kind,"list" if cmd=="ids" else cmd,n,request.get("profile"))
    if cmd=="export":record_ids.sync(projects,db)
    if cmd=="fields":return db.fields_export(output or export_folder(projects/"Экспорт"/"Записи","Fields"))
    if cmd=="export":return db.export(output or export_folder(projects/"Экспорт"/"Записи","Records"))
    if cmd=="save":
        origin=request["prototype"]
        if type(origin)!=int or origin not in db.base[kind] or type(n)!=int:raise ValueError("ID")
        if request.get("create") and n in db.ids(kind):raise ValueError(f"ID #{n}")
        if not request.get("create") and origin!=doc["changes"].get(key,{}).get("prototype",n):raise ValueError("ID")
        src=db.base[kind][origin]
        values=request["values"]
        validate(db.schema(kind,src),values)
        defaults=db.defaults(kind,src)
        changes={k:v for k,v in values.items() if v!=str(defaults[k])}
        if changes or origin!=n:doc["changes"][key]=dict(prototype=origin,fields=changes)
        else:doc["changes"].pop(key,None)
        db=Records(a,doc)
    elif cmd not in ("list","detail","reset"):raise ValueError(cmd)
    if cmd in ("reset","save"):
        new=json_bytes(doc)
        if new!=data:
            if cmd=="save":record_ids.sync(projects,db,request.get("profile"))
            atomic(path,new)
        revision=hashlib.sha256(new).hexdigest()
    result=dict(path=str(path),revision=revision,total=len(doc["changes"]),registry=record_ids.enabled(projects))
    if cmd!="detail":
        result.update(rows=db.listing(kind),kinds=[dict(value=k,label=tr(*v)) for k,v in KINDS.items()])
    if n and (n in db.base[kind] or (kind,n) in db.resolved):result.update(detail=db.detail(kind,n))
    return result


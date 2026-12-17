"""Compile original scenes to the two command layouts supported by the game."""
import copy
import io
import base64
import json
import re
from pathlib import PurePosixPath
from editor_text import tr
from quest_catalog import QUEST_TEXT,scene_index,scene_data
from scene_commands import validate_command

LOCALES=[QUEST_TEXT,"Assets/Project/AppData/Language/EN/Game/Database/Data/Object/StrQuest"]
DEFAULT='[{"lane":0,"kind":"line","actor":"","text":"","a":0,"b":0,"c":0}]'


def backgrounds(a):
    choices={}
    for name,*_ in a.db.execute(a.query+"a.asset glob '*/Game/Event/Bg/[0-9]*.png' order by a.asset",("Texture2D",)):
        stem=PurePosixPath(name).stem
        if stem.isdecimal():choices[int(stem)]=name
    return choices


def backdrop(a,n):
    from PIL import Image
    image=a.asset(backgrounds(a)[n],"Texture2D")[1].read().image.convert("RGB")
    image.thumbnail((832,468),Image.Resampling.LANCZOS)
    buf=io.BytesIO()
    image.save(buf,"JPEG",quality=88)
    return dict(picture=base64.b64encode(buf.getvalue()).decode("ascii"))


def effect(a,n):
    from PIL import Image,ImageChops
    if type(n)!=int or not 0<=n<=999:raise ValueError("EV")
    key=f"EF_EV_{n:03}"
    names=list(a.db.execute(a.query+"a.asset glob ? order by a.asset",("GameObject",f"*/Game/Effect/EV/{key}/{key}.prefab")))
    if not names:raise ValueError(key)
    _,prefab=a.asset(names[-1][0],"GameObject")
    result=[]
    def visit(g,depth):
        if depth>64 or len(result)>=16:return
        components={c.component.type.name:c.component for c in g.m_Component}
        if "ParticleSystem" in components and "ParticleSystemRenderer" in components:
            raw=components["ParticleSystem"].read_typetree()
            module=raw["InitialModule"]
            for material in components["ParticleSystemRenderer"].read().m_Materials:
                if not material.path_id:continue
                props=dict(material.read().m_SavedProperties.m_TexEnvs)
                slot=props.get("Tex00") or props.get("_MainTex")
                if not slot or not slot.m_Texture.path_id:continue
                choices=list(a.db.execute(a.query+"a.path_id=?",("Texture2D",slot.m_Texture.path_id)))
                if len(choices)!=1:continue
                image=a.asset(choices[0][0],"Texture2D")[1].read().image.convert("RGBA")
                image.thumbnail((192,192),Image.Resampling.LANCZOS)
                if image.getchannel("A").getextrema()==(255,255):image.putalpha(image.convert("L"))
                color=module["startColor"]["maxColor"]
                tint=Image.new("RGBA",image.size,tuple(max(0,min(255,round(color[k]*255))) for k in "rgba"))
                buf=io.BytesIO()
                ImageChops.multiply(image,tint).save(buf,"PNG")
                result.append(dict(name=g.m_Name,picture=base64.b64encode(buf.getvalue()).decode("ascii"),
                    life=module["startLifetime"]["scalar"],speed=module["startSpeed"]["scalar"],
                    size=module["startSize"]["scalar"],rate=raw["EmissionModule"]["rateOverTime"]["scalar"]))
                break
        for child in components["Transform"].read().m_Children:visit(child.read().m_GameObject.read(),depth+1)
    visit(prefab.read(),0)
    if not result:raise ValueError(key)
    return result


def script(data,multi):
    sep=";" if multi else ","
    rows=[]
    def clean(raw,limit=240):
        if not isinstance(raw,str) or len(raw)>limit or any(ord(c)<32 and c not in "\r\n" for c in raw):
            raise ValueError(tr("Проверьте текст сцены.","Check scene text."))
        return raw.replace("\r","").replace("\n","\\n").replace(sep,"；" if multi else "，")
    def add(op,*args):
        line=sep.join([op,*map(str,args)])+sep
        if op not in ("eSTART","eEND","eTALK_SET_ALL"):validate_command(line,sep,len(rows)+1)
        rows.append(line)
    nodes=json.loads(data["script"])
    if not isinstance(nodes,list) or not 1<=len(nodes)<=250:raise ValueError("1–250")
    lanes={i:[] for i in range(4)}
    links=set()
    for node in nodes:
        if not isinstance(node,dict) or type(node.get("lane"))!=int or node["lane"] not in range(256):raise ValueError("Branch")
        if node.get("kind")=="choice":
            for k in ("a","b"):
                child=node.get(k)
                if type(child)!=int or not 4<=child<256 or child in links:raise ValueError("Branch ID")
                links.add(child)
        lanes.setdefault(node["lane"],[]).append(node)
    if set(lanes)-set(range(4))!=links:raise ValueError(tr("Заполните обе ветки выбора.","Fill both choice branches."))
    a,b=clean(data["left"],80).strip(),clean(data["right"],80).strip()
    if bool(a)!=bool(b) or bool(a)!=bool(lanes[1]) or bool(b)!=bool(lanes[2]) or (a and a==b):
        raise ValueError(tr("Для выбора нужны два разных ответа и действия в обеих ветках.","Supply two distinct answers and actions in both branches."))
    if not lanes[0] or not any(n.get("kind")=="line" for n in lanes[0]):
        raise ValueError(tr("Добавьте вступительную реплику.","Add an opening line."))
    visited=set()
    def fork(left,right,x,y,depth):
        left,right=clean(left,80).strip(),clean(right,80).strip()
        if not left or not right or left==right or depth>16 or len(visited)>62:
            raise ValueError(tr("Нужны разные ответы. До 32 развилок и 16 уровней.","Use distinct answers. Up to 32 choices and 16 levels."))
        if x in visited or y in visited:raise ValueError("Branch cycle")
        first=1+3*(len(visited)//2)
        visited.update((x,y))
        add("eUI_SELECT_SETUP",1)
        for i,value in enumerate((left,right),first):add("eUI_SELECT_SET_ANSWER",i,*([value]*5 if multi else [value,""]))
        add("eUI_SELECT_OPEN")
        add("eRUN")
        add("eROUTE_JUMP",first+2)
        add("eRUN")
        for i,k in enumerate((x,y),first):
            add("eROUTE_LABEL",i)
            render(lanes[k],depth)
            add("eROUTE_JUMP",first+2)
            add("eRUN")
        add("eROUTE_LABEL",first+2)
    def render(nodes,depth=0):
        for node in nodes:
            kind=node["kind"]
            def num(k,lo,hi):
                v=node.get(k,0)
                if type(v)!=int or not lo<=v<=hi:raise ValueError(f"{kind} · {k} · {lo}…{hi}")
                return v
            if kind=="line":
                actor=clean(node.get("actor",""),48)
                text=clean(node["text"],1000)
                if not text.strip():raise ValueError(tr("Пустая реплика.","Empty dialogue line."))
                add("eTALK_SET_ALL",0,0,"",*([actor]*5+[text]*5 if multi else [actor]*4+[text]*5))
                add("eRUN")
            elif kind=="choice":
                fork(node.get("actor"),node.get("text"),node["a"],node["b"],depth+1)
            elif kind=="wait":
                add("eWAIT_TIME",num("a",1,60000)/1000)
                add("eWAIT_WORK")
            elif kind=="shot":
                x,y,zoom=num("a",-1920,1920),num("b",-1080,1080),num("c",50,400)/100
                secs=num("time",0,30000)/1000
                add("eBG_SET_SCALE",1,zoom,zoom,secs)
                add("eBG_SET_POS",1,x,y,0,secs)
                add("eWAIT_WORK")
            elif kind=="item":
                add("DATABASE_ITEM_ADD",num("a",1,99999999),num("b",1,999),0)
                add("eWAIT_WORK")
            else:raise ValueError(str(kind))
    add("eSTART")
    add("eFADE_SETUP",0,0,0,0,0,0)
    add("eFADE_START",0)
    add("eWAIT_WORK")
    add("eBG_CREATE",1,0,data["bg"],0)
    add("eFADE_END",1)
    add("eWAIT_WORK")
    if data["music"]:add("eSOUND_BGM_PLAY",data["music"])
    render(lanes[0])
    if a:fork(a,b,1,2,1)
    render(lanes[3])
    if not links.issubset(visited):raise ValueError("Unreachable branch")
    add("eTALK_CLOSE")
    if data["music"]:add("eSOUND_BGM_STOP",0.5)
    add("eBG_DELETE",-1,0)
    add("eWAIT_WORK")
    add("eEND")
    raw="\ufeff"+"\r\n".join(rows)+"\r\n"
    if len(scene_data(raw,multi)["lines"])!=sum(n["kind"]=="line" for n in nodes):raise ValueError("eTALK_SET_ALL")
    return raw.encode("utf-8")


def fields(db):
    from records import field
    from locations import named_locations
    named=named_locations(db.a,[dict(map=n,fieldText=r["field_name_id_"],areaText=r["area_name_id_"]) for n,r in db.table("DbDungeon").items()])
    maps={r["map"]:f"#{r['map']} · "+tr(r["name"],r["en"]) for r in named}
    quests={0:tr("Без требования","No prerequisite")}
    quests.update({n:f"#{n} · {db.quest_names[n]}" for n in db.quest_names if db.reward_table[n]!="DbTweetOrder"})
    for key,edit in db.changes.items():
        if key.startswith("story/"):
            n=int(key.split("/")[1])
            quests[n]=f"#{n} · "+edit["fields"].get("name","")
    music={0:tr("Без музыки","No music")}
    for row in db.a.db.execute("select inner_path from cpk where inner_path like '%/Bgm/%.hca'"):
        k=int(PurePosixPath(row[0]).stem)
        music[k]=f"BGM #{k:03}"
    return [field("name","Заголовок","Title"),field("map","Вход на карту","Enter map",1,99999999,maps),
            field("previous","Завершён квест","Completed quest",0,99999999,quests),
            field("bg","Фон сцены","Backdrop",1,9999,{n:f"#{n:04}" for n in backgrounds(db.a) if n}),
            field("music","Музыка","Music",0,999,music),
            field("share","Доля веры","Shares",0,100),field("left","Ответ A","Answer A"),field("right","Ответ B","Answer B"),
            field("script","Постановка","Stage")]


def apply(db,n,v):
    if n==41010 or n in db.quest_names:raise ValueError(tr("Создайте копию с новым ID.","Create a copy with a new ID."))
    title=v["name"].strip()
    if not title or len(title)>100 or "\n" in title:raise ValueError(tr("Введите заголовок.","Enter a title."))
    scene=80000000+n
    if scene_index(db.a,scene):raise ValueError("Scene ID")
    for node in json.loads(v["script"]):
        if node["kind"]=="item" and node["a"] not in db.ids("item"):raise ValueError("DbItem")
    row=copy.deepcopy(db.base["story"][41010])
    row.update(id_=n,name_id_=6000000+n,achieve_share_=v["share"])
    previous=v["previous"]
    seen={n}
    target=previous
    while target and f"story/{target}" in db.changes:
        if target in seen:raise ValueError(tr("Цикл условий квестов.","Circular quest prerequisite."))
        seen.add(target)
        target=int(db.changes[f"story/{target}"]["fields"].get("previous",0))
    row["event_"]=dict(occur_=dict(require_=[dict(type_=5 if previous else 0,func_=int(bool(previous)),
        target_=previous,data_=int(bool(previous))),dict(type_=0,func_=0,target_=0,data_=0)]),
        locate_=dict(timing_=2,data_=[v["map"],0]),event_id_=scene)
    for name in LOCALES:
        rows=db.table(name)
        if row["name_id_"] in rows:raise ValueError("StrQuest")
        entry=copy.deepcopy(rows[36])
        entry.update(id_=row["name_id_"],jpText_=title,enText_=title,chText_=title,chs_text_=title,krText_=title)
        db.write(name+".asset",entry["id_"],entry)
    db.write("DbQuestSub",n,row)
    for multi,lang in enumerate(("jp","multi")):
        db.scripts[f"{scene}.{lang}.csv"]=script(v,bool(multi))
    db.extra_titles["story",n]=title
    return row


"""Compile declarative object events. Never serialize executable scripts from a source map."""
import json
from pathlib import Path
from catalog import game_assets
from editor_text import tr
from quest_catalog import scene_index
from item_catalog import BASE_ITEMS


def compile_events(game,placed,prop_ranges,route_ids):
    records={o["id"]:o for o in placed}
    if len(records)!=len(placed):raise ValueError("Duplicate world object")
    needed={k for k,o in records.items() if o.get("logic") or o["kind"] in ("trigger","switch","treasure") or o.get("blocksPath")}
    scenes=set()
    items=set()
    result=[]
    def require(ok,label):
        if not ok:raise ValueError(tr("Ошибка сценария","Invalid world event")+" · "+str(label))
    for k,o in records.items():
        logic=o.get("logic") or {}
        commands=logic.get("commands",[])
        require(isinstance(commands,list) and len(commands)<=32,k)
        before=logic.get("requires")
        if before:
            require(before in records and before!=k,k)
            needed.add(before)
        for c in commands:
            action=c["action"]
            if action in ("on","off"):
                require(c.get("target") in records,k)
                needed.add(c["target"])
            elif action=="scene":
                require(type(c.get("scene")) is int and c["scene"]>0,k)
                scenes.add(c["scene"])
            elif action=="message":
                require(isinstance(c.get("text"),str) and c["text"].strip() and len(c["text"])<=500,k)
            else:raise ValueError("World command "+k)
    for k,o in records.items():
        if k not in needed:continue
        logic=o.get("logic") or {}
        kind=o["kind"]
        when=logic.get("when","enter" if kind=="trigger" else "use")
        require(when=="use" or kind=="trigger" and when in ("enter","exit"),k)
        require(all(type(logic.get(b,False)) is bool for b in ("once","disabled")),k)
        rewards=[]
        if kind=="treasure":
            for entry in [o]+(o.get("bonus") or []):
                if entry is o and not entry.get("record"):continue
                require(type(entry["record"]) is int and entry["record"]>0 and type(entry["count"]) is int and 1<=entry["count"]<=9999,k)
                rewards.append([entry["record"],entry["count"]])
                items.add(entry["record"])
            require(len(rewards)<=33 and all(type(o.get(m,0)) is int and 0<=o.get(m,0)<=2147483647 for m in ("money","coins")),k)
        actions=[]
        for c in logic.get("commands",[]):
            a=c["action"]
            actions.append(dict(action=a,value=c.get({"message":"text","scene":"scene"}.get(a,"target"))))
        result.append(dict(id=k,kind=kind,position=[o[a] for a in "xyz"],radius=o["scale"],when=when,
            requires=logic.get("requires") or "",once=kind=="treasure" or logic.get("once",False),
            disabled=logic.get("disabled",False),commands=actions,items=rewards,
            money=o.get("money",0) if kind=="treasure" else 0,coins=o.get("coins",0) if kind=="treasure" else 0,
            tiles=prop_ranges.get(k,[0,0]),route=route_ids.get(k,-1),blocks=bool(o.get("blocksPath"))))
    if scenes or items:
        with game_assets(Path(game)) as assets:
            if scenes:
                available={n for n,_ in scene_index(assets)}
                for s in scenes:require(s in available or 80080001<=s<=80089999,"Scene #"+str(s))
            if items:
                _,obj=assets.asset(BASE_ITEMS+".asset","MonoBehaviour")
                ids={r["id_"] for r in obj.read_typetree()["datas_"]}
                for i in items:require(i in ids,"Item #"+str(i))
    if not result:return needed,b""
    raw=json.dumps(dict(version=1,events=result),ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    require(len(raw)<=8<<20,"8 MiB")
    return needed,raw

"""Only bind source skills whose native combat implementation is compatible."""
from game_maker_gear import data
import game_maker as gm
from editor_text import tr

STATS="hp str vit int men agi tec spd luk".split()
POWER=("cost_","skill_power_","break_power_","hit_count_")


def require(ok,field):
    if not ok:raise ValueError(tr("Несовместимые данные героя · ","Incompatible hero data · ")+field)


def native(assets,i):
    grants={}
    for v in assets.rows("DbUnlock")[1]:
        if v["key_chara_id_"]==i and v["type_"]==0:
            require(v["data_id_"] not in grants,"DbUnlock")
            grants[v["data_id_"]]=v["id_"]
    return {r["id_"]:(r,grants[r["id_"]]) for r in assets.rows("DbSkill")[1] if r["id_"] in grants}


def table_path(source,used):
    keys=[k for k in source.ids if k.endswith("/"+gm.DATABASE.rsplit("/",1)[1]) and "/HIGH/Database/Data/Object/" in k]
    used["DbCharaPlayer"]=max(keys,key=lambda k:int(k.split("/Patch/")[1].split("/")[0]) if "/Patch/" in k else 0,default=gm.DATABASE)
    return used["DbCharaPlayer"]


def build(source,assets,i):
    if source.game in (18,19):
        import switch_progression
        return switch_progression.build(source,assets,i)
    require(source.game==6 and i in range(1,9),"Game Maker #1–8")
    paths_used={}
    def table(name):
        paths=[k for k in source.ids if k.endswith(f"/{name}_{i:05}.asset") and "/HIGH/" in k and "/Localized/" not in k]
        def version(k):return int(k.split("/Patch/")[1].split("/")[0]) if "/Patch/" in k else 0
        paths.sort(key=version,reverse=True)
        require(paths and (len(paths)==1 or version(paths[0])>version(paths[1])),name)
        paths_used[name]=paths[0]
        return data(source,paths[0])
    row,=[p for p in data(source,table_path(source,paths_used)) if p["id_"]==i]
    target,=[p for p in assets.rows("DbCharaPlayer")[1] if p["id_"]==i]
    require(row["base_icon_key_name_"]==target["base_icon_key_name_"] and
            row["status_table_id_"]==target["status_table_id_"]==i,"DbCharaPlayer")
    here=table("DbCharaLevelUp")
    there=assets.rows(f"DbCharaLevelUp_{i:05}")[1]
    require(len(here)==len(there)==99 and all(a["id_"]==b["id_"] and a["exp_"]==b["exp_"] and
        all(a["param_"][k+"_"]==b["param_"][k+"_"] for k in STATS) for a,b in zip(here,there)),"DbCharaLevelUp")
    skills=native(assets,i)
    levels={}
    for g in table("DbUnlock"):
        if g["type_"]!=0:continue
        require(g["key_chara_id_"]==i and g["data_id_"] not in levels,"DbUnlock")
        levels[g["data_id_"]]=g["key_level_"]
    entries=[]
    skipped=[]
    for r in table("DbSkill"):
        name=r["extend"]["unique_name_"]
        kind=r["skill_type_"]
        src=r["id_"]
        found=[(v,key) for v,key in skills.values() if name and v["extend"]["UniqueName_"]==name and v["skill_type_"]==kind]
        if src not in levels or kind not in range(5) or len(found)!=1 or any(r[k]!=found[0][0][k] for k in POWER):
            reason="unlock" if src not in levels else "type" if kind not in range(5) else "match" if len(found)!=1 else "power"
            skipped.append(dict(source=src,name=name,reason=reason))
            continue
        v,key=found[0]
        entries.append(dict(source=src,target=v["id_"],kind=kind,name=name,unlock=key,
                            level=levels[src],power=[r[k] for k in POWER]))
    result=dict(game=6,owner=i,paths=paths_used,level=row["level_"],stats={k:row["param_"][k+"_"] for k in STATS},
                skills=entries,skipped=skipped)
    validate(assets,i,result)
    return result


def validate(assets,i,p):
    require(isinstance(p,dict) and p.get("game") in (6,18,19) and i in range(1,9) and p.get("owner")==i,"Owner")
    if p["game"] in (18,19):
        from switch_progression import OWNERS
        src=p.get("sourceOwner")
        require(type(src)==int and (src if p["game"]==18 else OWNERS.get(src))==i,"Source")
        curve=p.get("levels")
        require(type(curve)==list and len(curve)==99,"Levels")
        last=-1
        for row in curve:
            require(type(row)==list and len(row)==10 and all(type(x)==int for x in row) and last<row[0]<=2147483647
                    and all(0<=x<=99999 for x in row[1:]),"Level values")
            last=row[0]
        require(curve[0][0]==0,"Level 1")
    def level(v):return type(v) is int and 1<=v<=99
    require(level(p.get("level")) and isinstance(p.get("stats"),dict) and set(p["stats"])==set(STATS)
            and all(type(x) is int and 1<=x<=99999 for x in p["stats"].values()),"DbParam")
    skills=native(assets,i)
    seen=set()
    ids=set()
    types=set()
    require(isinstance(p.get("skills"),list) and isinstance(p.get("skipped"),list),"DbSkill")
    for e in p["skills"]:
        require(isinstance(e,dict) and all(type(e.get(k)) is int for k in ("source","target","kind","unlock")) and
                e["source"]>0 and e["source"] not in seen and e["target"] in skills and level(e.get("level")),"DbUnlock")
        v,key=skills[e["target"]]
        require(key==e["unlock"] and key not in ids and e.get("name") and v["extend"]["UniqueName_"]==e["name"]
                and v["skill_type_"]==e["kind"] and e["kind"] in range(5) and
                e.get("power")==[v[k] for k in POWER],"DbSkill #"+str(e["target"]))
        seen.add(e["source"])
        ids.add(key)
        types.add(e["kind"])
    if p["game"]==6:require(types==set(range(5)),"EXE / SP / Combo")
    else:ids.update(key for _,key in skills.values())  # preserve unmatched native move slots
    return ids

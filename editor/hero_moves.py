"""Link a set of source clips to verified SvS action events, per form."""
import hashlib
import json
from pathlib import Path
import re
import sys
from editor_text import tr
from hero_progression import POWER,native,require


def targets(assets,owner,progression=None):
    levels={r["id_"]:r["key_level_"] for r in assets.rows("DbUnlock")[1]}
    linked={r["target"]:r for r in (progression or {}).get("skills",[])}
    output=[]
    for skill,(v,key) in native(assets,owner).items():
        if v["skill_type_"] not in range(5):continue
        name=v["action_name_"]
        code=int(name[:5]) if re.match(r"^(3\d{4}|50000)_",name) else 0
        imported=linked.get(skill)
        unlocked=bool(imported or not progression or progression["game"]!=6)
        output.append(dict(skill=skill,name=v["extend"]["UniqueName_"],code=code,action=name,
            power=[v[k] for k in POWER],level=imported["level"] if imported else levels[key],
            sourceSkill=imported["source"] if imported else 0,unlocked=unlocked,
            parameters="matched" if imported and progression["game"] in (6,18) else "SvS"))
    for row in output:
        row["available"]=bool(row["unlocked"] and row["code"] and
            sum(x["code"]==row["code"] and x["unlocked"] for x in output)==1)
    return output


def plan(assets,draft,options,profile):
    selections=options.get("moves")
    if not selections:return {}
    require(not options.get("battle") and isinstance(selections,dict) and set(selections)<=set(profile["forms"]),"Motion set")
    table=targets(assets,draft["prototype"],draft.get("progression"))
    allowed={r["skill"]:r["code"] for r in table if r["available"]}
    for kind,rows in selections.items():
        require(isinstance(rows,list) and 1<=len(rows)<=len(allowed),"Motion count")
        used=set()
        for row in rows:
            require(isinstance(row,dict) and type(row.get("skill")) is int and type(row.get("code")) is int and
                row["skill"] not in used and allowed.get(row["skill"])==row["code"] and
                isinstance(row.get("clip"),str) and 0<len(row["clip"])<=256 and
                type(row.get("percent")) is int and 0<=row["percent"]<=99,"Skill / event / clip")
            used.add(row["skill"])
    return selections


def compile_set(source,form,view,target,animation,rows,folder,kind,profile):
    from donor_motion import sample,validate
    from motion_catalog import UNITY,build_motion
    pool=None
    if source.game in UNITY:
        import unity_motion
        pool=unity_motion.clips(source,form["mesh"],True)
    cache={}
    for row in rows:
        key=row["clip"]
        if key in cache:continue
        try:
            if pool is not None:
                require(key in pool,"Source motion")
                data=unity_motion.bake(pool[key],animation)
            elif source.game<=5:
                require(re.fullmatch(r"[0-9]{3,4}",key),"CL3")
                path=form["mesh"].rsplit("/",1)[0]+f"/motion/{int(key):03}.cl3"
                entry=source.choose(path,form.get("meshArchive"))
                raw=source.read(entry)
                data=sample(raw,view,target)
                profile["sources"].append(source.provenance(entry,raw))
            else:
                data=build_motion(source,form,view,target,key,animation)
            validate(data)
        except Exception as e:
            raise ValueError(f"{kind} · #{row['skill']} · {key} · {e}") from e
        cache[key]=hashlib.sha256(data).hexdigest()
        (folder/(cache[key]+".svsanim")).write_bytes(data)
    if source.game>5:profile["sources"]=list(source.sources.values())
    return cache


def attach(store,source,folder,kind,rows,compiled,rig,report,table):
    from resource_pool import publish
    from donor_motion import path,validate
    from import_checks import motion
    import battle_fx
    ready={}
    for row in rows:
        digest=compiled[row["clip"]]
        data=(folder/(digest+".svsanim")).read_bytes()
        motion(report,rig["address"],validate(data)[0],kind)
        publish(path(store,digest),data)
        fx=dict(code=row["code"],percent=row["percent"])
        if row.get("effect"):
            holder={kind+"Rig":dict(motion=digest)}
            battle_fx.attach(store,holder,source,dict(slot=kind,battle=True,battleCode=row["code"],
                fxTime=row["percent"],effect=row["effect"]))
            fx=holder[kind+"Rig"]["attack"]
        ready[row["skill"]]=dict(clip=row["clip"],motion=digest,fx=fx)
    rig["moves"]=[dict(t,game=source.game,**ready.get(t["skill"],{})) for t in table]


def verify(store,assets,draft,forms,reports):
    import battle_fx,donor_motion
    from import_checks import motion
    table=None
    checked=set()
    for slot,rig in forms.items():
        original=(draft.get("extraRigs") or [])[int(slot[8:])] if slot.startswith("extraRig") else draft[slot]
        rows=original.get("moves")
        if rows is None:continue
        if table is None:table=targets(assets,draft["prototype"],draft.get("progression"))
        require(isinstance(rows,list) and len(rows)==len(table) and not rig.get("attack"),"Motion set")
        result=[]
        for t,row in zip(table,rows):
            require(isinstance(row,dict) and row.get("skill")==t["skill"] and row.get("code")==t["code"] and
                type(row.get("game")) is int and 1<=row["game"]<=21,"Skill / event")
            item=dict(t,game=row["game"])
            if "motion" in row:
                require(t["available"] and isinstance(row.get("clip"),str) and 0<len(row["clip"])<=256,"Motion")
                meta=row["fx"]
                require(isinstance(meta,dict) and meta.get("code")==t["code"],"Animation event")
                if t["code"]==50000:
                    require(set(meta)=={"code","percent"} and type(meta["percent"]) is int and 0<=meta["percent"]<=99,"EXE effect")
                    fx=meta
                else:fx=battle_fx.validate(store,meta)
                key=row["motion"]
                require(isinstance(key,str),"Motion SHA")
                if (slot,key) not in checked:
                    motion(reports[rig["sha"]],rig["address"],donor_motion.read(store,key,details=True)[0],slot)
                    checked.add((slot,key))
                item.update(motion=key,clip=row["clip"],fx=fx)
            else:require("clip" not in row and "fx" not in row,"Missing motion")
            result.append(item)
        require(any("motion" in r for r in result),"Empty motion set")
        rig["moves"]=result


if __name__=="__main__":
    from catalog import game_assets
    from catalog_names import LOCALIZED,ORIGINAL
    with game_assets(Path(sys.argv[1])) as a:
        data=targets(a,int(sys.argv[2]))
        ru={v["id_"]:v["jpText_"].strip() for v in a.rows(LOCALIZED[:-6])[1]}
        en={v["id_"]:v["enText_"].strip() for v in a.rows(ORIGINAL[:-6])[1]}
        labels={r["id_"]:r["name_id_"] for r in a.rows("DbSkill")[1]}
        for row in data:
            name=labels[row["skill"]]
            row.update(ru=ru.get(name) or row["name"],en=en.get(name) or row["name"])
        print(json.dumps(data))

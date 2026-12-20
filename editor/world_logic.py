"""Convert Unity dungeon tables and locator assets into editable Studio logic.
Original layouts stay in the archive. Foreign IDs never address the PC catalogue.
"""
import json
import math
import re
import hashlib
from collections import defaultdict
from pathlib import Path
from donor_world import check
from locations import field_creatures,patch_revision

TABLES=("DbDungeon","DbTreasure","DbNpcLayout","DbNpc","DbQuestMain","DbQuestSkit","DbQuestSub")


def database(s):
    if s.game==18:
        from svs_switch import DB,AA
        if not s.loose and not hasattr(s,"world_metadata"):
            keys=sorted((k for k in s.files if re.fullmatch(AA+r"share_map_\d{4}_\d{3}_metadata_assets_all.bundle",k)),key=s.files.get)
            check(sum(s.files[k][1] for k in keys)<=64<<20,"locator budget")
            cache={}
            with s.stream() as f:
                # The outer archive is forward-only. Adjacent files can share a compressed block.
                end=0
                for k in keys:
                    start,size=s.files[k]
                    if start>=end:
                        end=s.keys[s.blocks_for(start,size).stop]
                        block=s.read(f,start,end-start)
                        offset=start
                    elif start+size>end:
                        new_end=s.keys[s.blocks_for(start,size).stop]
                        block=block[start-offset:]+s.read(f,end,new_end-end)
                        offset,end=start,new_end
                    cache[k]=block[start-offset:start+size-offset]
            s.world_metadata=cache
        return {Path(k).stem:r.deref().read_typetree()["datas_"] for k,r in s.open(DB).container.items()
                if Path(k).stem in TABLES}
    data={}
    for name in TABLES+("DbGimmick","DbRequire"):
        asset=address(s,"/Database/Data/Object/"+name+".asset","database_"+name.lower())
        if asset:
            obj=tree(s,asset,name)
            if obj:data[name]=obj["datas_"]
    return data


def address(s,end,stem):
    if s.game==19:
        names=[p for p in s.ids if re.search("/"+stem+"__qual_(low|high)_assets_all.bundle$",p)]
        return max(names,key=lambda p:"__qual_high_" in p,default=None)
    keys=[p for p in s.ids if "/HIGH/" in p and p.endswith(end)]
    return max(keys,key=lambda p:(patch_revision(p),"/MULTI/" in p,"/Localized/" not in p),default=None)


def tree(s,key,name):
    env=s.open(key)
    matches=[o for o in env.objects if o.type.name=="MonoBehaviour" and o.peek_name()==name]
    if len(matches)==1:return matches[0].read_typetree()
    if key in env.container:return env.container[key].deref().read_typetree()
    return None


def locator(s,code,cell,dungeon):
    if s.game!=18:
        number=dungeon["map_locator_num_"]
        key=address(s,f"/MapLocator/{number:08}/Locator/Locator.asset",f"map_locator_{number:08}")
        if key:return key,tree(s,key,"Locator")
        return "",None
    import UnityPy
    from svs_switch import AA
    key=AA+f"share_map_{code}_{cell}_metadata_assets_all.bundle"
    if key not in s.files:return "",None
    if s.loose:
        path=(s.path/key).resolve(strict=True)
        check(path.is_relative_to(s.path) and 0<path.stat().st_size<=64<<20,key)
        raw=path.read_bytes()
    else:
        raw=s.world_metadata[key]
    env=UnityPy.load(raw)
    for path,ref in env.container.items():
        if path.endswith(f"/Map/{code}/{cell}/Locator/Locator.asset"):
            return path,ref.deref().read_typetree()
    return key,None


def bind_mechanisms(db,controls):
    """Only import locally resolvable, untimed switch/door pairs."""
    defaults={r["id_"]:r for r in db.get("DbGimmick",())}
    conditions={r["id_"]:r["require_data_"] for r in db.get("DbRequire",())}
    by_id=defaultdict(list)
    for obj,source,tag,opt in controls:
        ref=source["locator"].get("gimmick_id_")
        if not ref:continue
        row=defaults.get(ref,{})
        source["mechanism"]=row
        requirements=list(row.get("access_require_id_",[]))
        requirements.append(source["locator"].get("db_gimmick_locate_",{}).get("open_control_require_id_",0))
        source["conditions"]={str(k):conditions.get(k) for k in requirements if k}
        by_id[ref].append((obj,source,tag,opt))
    def ready(src):
        state=src["mechanism"]
        return (state.get("default_status_")==0 and not state.get("auto_off_time_") and
                not state.get("repeat_time_") and not state.get("scene_information_id_") and
                all(c and c["type_"]==0 for c in src["conditions"].values()))
    converted=[]
    for ref,group in by_id.items():
        if len(group)!=1:continue
        switch,source,tag,opt=group[0]
        if tag!="switch" or opt.get("switch_type_")!=0 or opt.get("use_item_id_") or not ready(source):continue
        link=source["locator"].get("db_gimmick_locate_",{})
        target=link.get("link_same_gimmick_id_")
        if not target or len(by_id.get(target,()))!=1 or any(v for k,v in link.items() if k.startswith("link_") and k!="link_same_gimmick_id_"):continue
        door,dest,kind,detail=by_id[target][0]
        if kind!="door" or not ready(dest) or detail.get("automatic_close_time_use_"):continue
        if any(v for k,v in dest["locator"].get("db_gimmick_locate_",{}).items() if k.startswith("link_")):continue
        if any(o.get("locator",{}).get("gimmick_id_")!=ref and
               o["locator"].get("db_gimmick_locate_",{}).get("link_same_gimmick_id_")==target for _,o,_,_ in controls):continue
        radius=detail.get("collider_interact_",{}).get("radius_") or 1
        switch["logic"]=dict(when="use",once=True,commands=[dict(action="off",target=door["id"])])
        door.update(blocksPath=True,scale=max(1,min(6,radius*2)),
                    logic=dict(when="use",once=True,requires=switch["id"],commands=[]))
        switch["origin"]+=f" · #{ref} → #{target}"
        door["origin"]+=f" · #{target} ← #{ref}"
        converted.append(dict(source=ref,target=target,control=switch["id"],obstacle=door["id"]))
    return converted


def locator_tag(locator):
    active=next((k[5:-1] for k,v in locator.items() if k.startswith("type_") and v),None)
    if active:return active
    # Battle pins in Unlimited are empty marker records with names and transforms.
    name=locator.get("name_","")
    return "battle_pin" if re.fullmatch(r"MapLocator_BATTLE_PIN_\d+",name) else "unknown"


def convert(game,db,dungeon,path,groups):
    mid=dungeon["id_"]
    native=game==18
    loot={r["locate_"]:r for r in db.get("DbTreasure",[]) if r.get("dungeon_id_")==mid}
    people={r["id_"]:r for r in db.get("DbNpc",[])}
    slots=defaultdict(list)
    for r in db.get("DbNpcLayout",[]):
        if r.get("dungeon_id_")==mid:slots[r["locate_"]].append(r)
    events=defaultdict(list)
    for table in TABLES[4:]:
        for q in db.get(table,[]):
            e=q.get("event_",{})
            at=e.get("locate_",{})
            data=at.get("data_",[])
            if len(data)==2 and data[0]==mid and at["timing_"] in (1,2,3):
                events["skit_event" if at["timing_"]==1 else "in",data[1]].append(
                    dict(quest=q["id_"],table=table,event=e))
    entries=[]
    sources=[]
    controls=[]
    switches={}
    gates=[]
    for group in groups:
        for r in group["locator_type_"]:
            tag=locator_tag(r)
            opt=next(iter(r.get("type_"+tag+"_",[])),{})
            idx=r["number_"]
            q=r["quaternion_"]
            yaw=math.degrees(math.atan2(2*(q["w"]*q["y"]+q["x"]*q["z"]),1-2*(q["x"]**2+q["y"]**2)))
            name=r["name_"]
            origin=dict(locator=r,events=events[tag,idx])
            sources.append(origin)
            def emit(kind,record=0,coords=None,detail="",**fields):
                token=f"{game}:{mid}:{len(sources)}:{len(entries)}"
                p=coords or r["position_"]
                v=dict(id=hashlib.sha256(token.encode()).hexdigest()[:32],kind=kind,
                       record=record if native else 0,count=1,scale=1,yaw=yaw,
                       origin=f"#{mid} · {name}"+detail,x=p["x"],y=p["y"],z=p["z"])
                v.update(fields)
                origin.setdefault("entryKeys",[]).append(v["id"])
                entries.append(v)
                return v
            if tag=="enemy":
                groupset=opt.get("db_battle_locates_",[])
                if groupset and len(groupset)==len(opt.get("enemy_set_",[])) and all("enemy_" in t and "ratio_" in t for t in groupset):
                    pins=list(field_creatures(r,name,dict(asset=path,bundle="",pathID=0)))
                    if pins:
                        origin["pins"]=[{k:p[k] for k in ("variant","slot","sourceId","x","y","z")} for p in pins]
                        choice=pins[0]["variant"]
                        for pin in pins:
                            if pin["variant"]==choice:
                                emit("enemy",pin["sourceId"],pin,f' · {choice}/{len(groupset)} · #{pin["sourceId"]}')
                        continue
                emit("enemy")
            elif tag=="bike_battle_enemy":
                enemy=opt.get("enemy_id_",0)
                emit("enemy",detail=f" · #{enemy}" if enemy else "")
            elif tag in ("closed_enemy","correct_enemy"):
                symbol=opt.get("symbol_enemy_",{})
                battle=symbol.get("db_battle_number_")
                emit("enemy",detail=f" · db_battle_number_ #{battle}" if battle else "")
            elif tag=="npc_walker":
                emit("npc")
            elif tag=="lost_property":
                item=opt.get("item_id_",0)
                number=opt.get("amount_",0)
                label=f" · #{item}" if item else f" · lost_property_type_ {opt.get('lost_property_type_',0)}"
                emit("treasure",detail=label+(f" × {number}" if number else ""))
            elif tag=="treasure":
                t=loot.get(idx,{})
                origin["loot"]=t
                items=[dict(record=k,count=n) for k,n in zip(t.get("item_id_",[]),t.get("item_stock_",[])) if k>0 and n>0]
                text="".join(f' · #{v["record"]} × {v["count"]}' for v in items)
                chest=emit("treasure",detail=text,money=t.get("money_",0),coins=t.get("disc_coin_",0))
                if items and native:
                    chest.update(items[0],bonus=items[1:])
                gate=opt.get("anti_object_",{}).get("switch_gimmick_id_")
                if gate:gates.append((chest,gate))
            elif tag=="npc":
                origin["layouts"]=slots[idx]
                npc=next(iter(slots[idx]),{}).get("npc_id_",0)
                hero=people.get(npc,{}).get("database_chara_id_",0)
                emit("npc",hero if 1<=hero<=10 else 0,detail=f" · NPC #{npc}" if npc else "")
            elif tag in ("warp","in"):
                dest=opt.get("dungeon_id_",mid)
                point=opt.get("dungeon_in_point_",opt.get("destination_warp_locator_",0))
                emit("warp",detail=f" → #{dest} / {point}" if dest and point else "")
            elif tag in ("switch","safe_area","destroy_object","door","barricade"):
                v=emit("switch" if tag in ("door","barricade") else tag)
                controls.append((v,origin,tag,opt))
                anti=opt.get("anti_object_",{}).get("switch_gimmick_id_")
                if anti and tag=="switch":gates.append((v,anti))
                if tag=="switch" and r.get("gimmick_id_"):switches[r["gimmick_id_"]]=v["id"]
            else:
                col=opt.get("collider_start_") or opt.get("collider_") or opt.get("collider_interact_") or {}
                radius=col.get("radius_") or opt.get("radius_") or max(col.get("size_",{}).values(),default=2)/2
                commands=[]
                # Keep quest predicates and foreign scene references in the original layout.
                links=origin["events"]
                if native and len(links)==1:
                    e=links[0]["event"]
                    if e.get("event_id_",0)>0 and not any(a["type_"] for a in e.get("occur_",{}).get("require_",[])):
                        commands.append(dict(action="scene",scene=e["event_id_"]))
                detail="".join(f' · Q#{e["quest"]}' for e in links)
                emit("trigger",scale=max(.05,min(100,radius)),detail=detail,
                     logic=dict(when="enter",once=True,commands=commands))
    converted=bind_mechanisms(db,controls) if game in (6,7,19) else []
    for target,gate in gates:
        if gate in switches and switches[gate]!=target["id"]:
            target.setdefault("logic",dict(when="use",once=True,commands=[]))["requires"]=switches[gate]
    check(len(entries)<=4096,"map logic limit")
    return dict(map=mid,path=path,dungeon=dungeon,records=sources,entries=entries,mechanisms=converted)


def mechanism_index(game,layout):
    """Keep unknown locators visible. Older layouts used the same deterministic entry keys."""
    entries=layout["entries"]
    live={v["id"] for v in entries}
    out=[]
    cursor=0
    for i,source in enumerate(layout["records"]):
        locator=source["locator"]
        tag=locator_tag(locator)
        keys=source.get("entryKeys")
        if keys is None:
            keys=[]
            while cursor<len(entries):
                token=f"{game}:{layout['map']}:{i+1}:{cursor}"
                uid=hashlib.sha256(token.encode()).hexdigest()[:32]
                if entries[cursor]["id"]!=uid:break
                keys.append(uid)
                cursor+=1
        else:cursor+=len(keys)
        check(isinstance(keys,list) and all(k in live for k in keys),"locator entry IDs")
        link=locator.get("db_gimmick_locate_") or {}
        opts=(locator.get("type_"+tag+"_") or [{}])[0]
        command="type_"+tag+"_" if tag!="unknown" else locator.get("name_") or "unknown"
        ref=locator.get("gimmick_id_",0)
        if ref:command+=f" · gimmick_id_ #{ref}"
        for field,value in link.items():
            if field.startswith("link_") and value:command+=f" · {field} #{value}"
        for field in ("dungeon_id_","dungeon_in_point_","destination_warp_locator_","switch_type_","use_item_id_",
                      "enemy_id_","lost_property_type_","item_id_","amount_","effect_id_","model_path_"):
            if field in opts:command+=f" · {field} {opts[field]}"
        pins=source.get("pins",[])
        if pins:
            command+=" · "+"  ".join(f'{pin["variant"]}/{pin["slot"]+1} #{pin["sourceId"]}' for pin in pins)
        out.append(dict(index=i,tag=tag,number=locator.get("number_",0),name=locator.get("name_",""),
            command=command,keys=keys))
    return out


def inspect_mechanisms(path,key,layout_index,source_index=-1):
    from world_project import manifest
    from zipfile import ZipFile
    with ZipFile(path) as z:
        doc=manifest(z)
        row,=[r for r in doc["cells"] if r["id"]==key]
        layouts=read(z,row)
        check(0<=layout_index<len(layouts),"layout index")
        layout=layouts[layout_index]
        if source_index>=0:
            check(source_index<len(layout["records"]),"locator index")
            return dict(raw=json.dumps(layout["records"][source_index],ensure_ascii=False,indent=2))
        return dict(path=layout["path"],map=layout["map"],rows=mechanism_index(doc["game"],layout))


def attach(source,code,sections):
    if not hasattr(source,'world_tables'):source.world_tables=database(source)
    db=source.world_tables
    for key,(objects,images,meta) in sections:
        layouts=[]
        selected=meta.pop("_locator",None)
        rows=selected["rows"] if selected else db.get("DbDungeon",[])
        cache={}
        for d in rows:
            if not selected and (d.get("map_category_num_"),d.get("map_model_num_"))!=(int(code),int(key)):continue
            ref=d.get("map_locator_num_",0)
            if ref not in cache:
                if selected and selected.get("asset"):
                    path=selected["asset"]
                    cache[ref]=path,tree(source,path,"Locator")
                else:
                    cache[ref]=locator(source,code,key,d)
            path,obj=cache[ref]
            if obj and "map_locator_" in obj:
                groups=obj["map_locator_"]["locator_type_list_"]
                if any(g["locator_type_"] for g in groups):
                    layouts.append(convert(source.game,db,d,path,groups))
        if layouts:
            layouts.sort(key=lambda t:(t["map"]>=90000000,t["map"]))
            meta["_logic"]=layouts
        yield key,(objects,images,meta)


def write(z,put,key,meta):
    layouts=meta.pop("_logic",None)
    if not layouts:return
    raw=json.dumps(layouts,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":")).encode()
    check(len(raw)<=32<<20,"logic size")
    put(z,"logic/"+key+".json",raw,True)
    compact=json.dumps([dict(map=t["map"],entries=t["entries"]) for t in layouts],
                       ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":")).encode()
    check(len(compact)<=4<<20,"editable layout size")
    put(z,"objects/"+key+".json",compact,True)
    base=layouts[0]
    meta["logic"]=dict(sha=hashlib.sha256(raw).hexdigest(),maps=[t["map"] for t in layouts],
                       mechanisms=len(base.get("mechanisms",[])),total=len(base["entries"]),unbound=sum(v["kind"] in ("npc","enemy","treasure") and not v["record"] for v in base["entries"]))


def read(z,c):
    if "logic" not in c:return []
    k="logic/"+c["id"]+".json"
    check(z.getinfo(k).file_size<=32<<20,"logic size")
    raw=z.read(k)
    check(hashlib.sha256(raw).hexdigest()==c["logic"]["sha"],"logic SHA-256")
    layouts=json.loads(raw)
    check([t["map"] for t in layouts]==c["logic"]["maps"],"layout list")
    path="objects/"+c["id"]+".json"
    check(z.getinfo(path).file_size<=4<<20 and json.loads(z.read(path))==
          [dict(map=t["map"],entries=t["entries"]) for t in layouts],"editable layouts")
    return layouts

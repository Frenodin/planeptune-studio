"""Join indexed source files to player forms and compatible equipment without exporting a project."""
import json
import sys
from pathlib import Path
from donor_people import rows, unity_players, cat_players, ninja_players, sd_players, display
from rebirth_build import open_donor


# Item type -> texture stem, local-space meshes and their rig anchors.
PROCESSOR={
    0:("tex",(("r_weapon","R_weapon"),("l_weapon","L_weapon"))),
    6:("head",(("head","head"),)),
    7:("arm",(("equip_02_l","L_elbow"),("equip_02_r","R_elbow"))),
    8:("hip",(("equip_03_l","root"),("equip_03_r","root"))),
    9:("wing",(("equip_04_l","spine_02"),("equip_04_r","spine_02"))),
    10:("foot",(("l_foot_01","L_foot_01"),("r_foot_01","R_foot_01")))}


def players(source):
    n=source.game
    if n<=5:
        return rows(source,lambda k,archive=None:source.read(source.choose(k,archive)),preview=True)
    if n in (6,7):
        from game_maker_gear import catalog
        items=catalog(source)
        def unity():
            for p in unity_players(source,preview=True):
                p["gear"]={kind:[i for i in items if i["kind"]==kind and i["owner"] in (0,p["playerId"])]
                           for kind in ("costume","weapon","accessory")}
                yield p
        return unity()
    if n in (8,9):return cat_players(source)
    if n==10:return ninja_players(source)
    if n==11:return sd_players(source)
    if n==12:
        from virtual_stars import characters
        return characters(source)
    if n in (15,16,17):
        from donor_console_gear import players as console_players
        return console_players(source)
    return source.characters()


def processor_meshes(source,p):
    console=source.game in (15,16,17)
    if console:
        files=source.table("GAME2" if source.game==17 else "game")
        sizes={k.lower():v[-1] for k,v in files.items()}
    for item in p.get("processor",p["forms"].get("hdd",{}).get("modules",[])):
        stem,parts=PROCESSOR[item["kind"]]
        for file,socket in parts:
            path=item["folder"]+file+".ism2"
            if console:
                if sizes.get(path,0)<=100 or item["textureRoot"]+stem+"_c.tid" not in sizes:continue
            elif not any(r.size>100 for r in source.entries.get(path,())):continue
            yield item,path,socket,stem


def sd_weapons(source):
    import re
    from noire import DB
    from collections import defaultdict
    parts=defaultdict(dict)
    # A name in STSC is followed by the normal model and, when available, the HDD model.
    for row in re.finditer(rb"([^\0]{1,96})\0((?:w\d{3}[a-z]_\d\d\0){1,2})",source.read(DB)):
        name=row[1].decode("utf8",errors="replace")
        for code in row[2].decode().strip("\0").split("\0"):
            path="Model/Weapon/"+code+".pck"
            if (source.root/path).is_file():
                parts[int(code[1:4])].setdefault(path,name)
    return parts


def action_parts(source):
    """Keep only files whose exact form code occurs in the donor's own file table."""
    import re
    from collections import defaultdict
    parts=defaultdict(list)
    if source.game==13:
        for path in sorted(source.rows):
            m=re.fullmatch(r"wep/([ng]\d\d)/[^/]+/[^/]+/\1wep\d\d_\d\d(?:_[lr])?\.uasset",path,re.I)
            if m:parts[m[1]].append(("weapon",path))
    elif source.game==10:
        for path in sorted((source.root/"mdl/tmd").glob("pl*_weapon*.tmd2")):
            m=re.fullmatch(r"(pl\d{3})_weapon\d\d_\d\d_([RL])",path.stem,re.I)
            if m and (source.root/"mdl/tex"/(path.stem+".lds")).is_file():
                parts[m[1].lower()].append(("weapon",path.relative_to(source.root).as_posix()))
    else:
        for table in ("CharaP","Weapon"):
            raw=source.read("Fnames/"+table+".fnm")
            for name in dict.fromkeys(re.findall(rb"[A-Za-z0-9_/.]+\.cat",raw)):
                path=name.decode()
                m=re.fullmatch(r"(?:cos/|chara/\d\d/)([ng]\d\d)(cos|c|h|head|wep)\d\d(?:_\d\d)?\.cat",path,re.I)
                if m:
                    kind={"wep":"weapon","head":"head","h":"head"}.get(m[2].lower(),"costume")
                    code=m[1]
                else:
                    m=re.fullmatch(r"weapon/wep\d\d_([ng]\d\d)\.cat",path,re.I)
                    if not m:continue
                    kind,code="weapon",m[1]
                if (source.root/path).is_file():parts[code].append((kind,path))
    return parts


def action_set(source,form,selected):
    import io
    from action_u import directory,dds
    from donor_static import attach
    if source.game==10:from ninja_mesh import geometry,decode
    else:from action_u_mesh import geometry,decode
    parts=action_parts(source)[form["modelId"]]
    weapons=[path for kind,path in parts if kind=="weapon"]
    for kind,path in parts:
        if path==selected and kind!="weapon":
            form["mesh" if kind=="costume" else kind]=path
    view,images=geometry(source,form)
    details=[Path(form["mesh"]).stem,Path(form["head"]).stem]
    if weapons:
        chosen=selected if selected in weapons else weapons[0]
        if source.game==10:
            weapons=[path for path in weapons if path[:-7]==chosen[:-7]]
        else:weapons=[chosen]
    for path in weapons:
        raw=source.read(path)
        if source.game==10:
            side=Path(path).stem[-1].upper()
            part=decode(raw)
            tex=source.read(path.replace("/tmd/","/tex/")[:-5]+".lds")
        else:
            side="R"
            chunks={kind:raw[p:p+size] for kind,i,p,size in directory(io.BytesIO(raw),len(raw)) if i==0}
            part=decode(chunks[0])
            tex=chunks[1]
        textures={str(k)+"_c":dds(tex,k) for k in part["parts"]}
        part["parts"]={str(k):idx for k,idx in part["parts"].items()}
        attach(view,images,part,textures,"weapon_"+side,side+"_hand")
        details.append(Path(path).stem)
    return view,images,details


def catalogue(source):
    # Preserve all owners and all colour variants of a shared model.
    if source.game==12:
        from virtual_stars_gear import catalogue as stars_catalogue
        return stars_catalogue(source)
    if source.game==21:
        from viir_people import catalogue as viir_catalogue
        return viir_catalogue(source)
    links=[]
    actions=action_parts(source) if source.game in (8,9,10,13) else {}
    sd=sd_weapons(source) if source.game==11 else {}
    for p in players(source):
        def link(path,kind,title="",ident=0,default=True,resource=None):
            if path:
                details = {}
                if resource and isinstance(resource.get("modelId"),int):
                    details["modelId"]=resource["modelId"]
                if source.game in (1,2,3,4,5,15,16,17) and resource:
                    for key in ("textureRoot", "portrait"):
                        if isinstance(resource.get(key), str):
                            details[key] = resource[key]
                links.append(dict(**details,path=path,player=str(p["playerId"]),name=display(p["player"]),alias=p["player"],
                                  slot=slot,kind=kind,title=title or "",id=ident,primary=default,
                                  archiveId=0))
        for slot,f in p["forms"].items():
            title=f.get("item") or f.get("label") or ""
            if title==p["player"]:title=""
            costume_id=f.get("itemId",0) if title and source.game in (1,2,3,4,5,15,16,17) else 0
            link(f["mesh"],"body",title,costume_id if isinstance(costume_id,int) else 0,resource=f)
            for path,label in sd.get(f.get("modelId"),{}).items():link(path,"weapon",label)
            for kind,path in actions.get(f["itemId"] if source.game==13 else f.get("modelId"),[]):
                if path not in (f["mesh"],f.get("head")):link(path,kind,Path(path).stem)
            if source.game==14:
                from profile_parts import original
                part=original(source,f)
                if part:link(part["mesh"],"weapon",part["name"],part["id"])
            if source.game in (18,19):
                from switch_gear import outfit
                for kind,item in outfit(source,p["playerId"],slot).items():
                    for part in item["parts"]:
                        link(part["mesh"],kind.split("_")[0],part["prefab"],item["id"])
            for prop in ("head","face","hair","processor","weapon"):
                link(f.get(prop),prop)
            for part in f.get("meshes",[]):
                if part!=f["mesh"]:link(part,"hair" if "hair" in part.lower() else "face")
            for part in f.get("outfit",[]):link(part["mesh"],part["kind"],part["name"],part["id"])
            for part in f.get("equipment",{}).values():link(part.get("archive"),"processor")
            if slot=="hdd":
                for item,path,_,_ in processor_meshes(source,p):
                    link(path,"weapon" if item["kind"]==0 else "processor",item["name"],item["id"],resource=item)
            if slot!="normal":continue
            for kind,items in p.get("gear",{}).items():
                for item in items:
                    primary=p["defaults"].get(kind)==item["id"]
                    if kind=="costume" and primary and title:continue
                    link(item["mesh"],kind,item["name"],item["id"],primary,resource=item)
                    for part in item.get("parts",[]):
                        if part["mesh"]!=item["mesh"]:link(part["mesh"],kind,item["name"],item["id"],primary,resource=item)
    return links


def add_rigid(view,images,load,decode,mesh,root,kind,socket,stem,ps3=False):
    from donor_static import rigid,attach
    geometry=rigid(load(mesh),ps3=ps3,bind_pose=True)
    image=decode(load(root+stem+"_c.tid"))
    image.info["sourceTid"]=root+stem+"_c.tid"
    if socket not in view["bones"] and socket.endswith("_weapon"):
        socket=socket[0]+"_hand"
    attach(view,images,geometry,{stem+"_c":image},kind,socket)


def preview_modules(source, person, view, images, load, decode, details, ps3=False):
    """Report absent optional files without losing the usable part of a preview."""
    missing=view.setdefault("missingParts",[])
    labels=view.setdefault("partLabels",{})
    modules=person.get("processor",person["forms"].get("hdd",{}).get("modules",[]))
    available=list(processor_meshes(source,person))
    for item in modules:
        stem,sides=PROCESSOR[item["kind"]]
        paths={path:socket for owner,path,socket,_ in available if owner is item}
        texture=item["textureRoot"]+stem+"_c.tid"
        if source.game in (15,16,17):
            files=source.table("GAME2" if source.game==17 else "game")
            if not any(k.lower()==texture.lower() for k in files):
                missing.append(texture)
                continue
        else:
            try:
                source.choose(texture,person["forms"]["hdd"].get("meshArchive"))
            except ValueError:
                missing.append(texture)
                continue
        for side,_ in sides:
            mesh=item["folder"]+side+".ism2"
            if mesh not in paths:
                # Single-handed weapons normally have only one side.
                if item["kind"]!=0 or not paths:missing.append(mesh)
                continue
            before=set(view["parts"])
            add_rigid(view,images,load,decode,mesh,item["textureRoot"],
                      "processor_"+side,paths[mesh],stem,ps3)
            for key in view["parts"].keys()-before:
                labels[key]=item["name"]+" #"+str(item["id"])
            if item["name"] not in details:details.append(item["name"])


def rebirth_set(source,person,slot,options):
    from donor_people import resolve
    from rebirth_ism import parse
    from donor_static import equip
    from rebirth_tid import texture
    from megadimension import tid
    images={}
    p=resolve(source,int(person),lambda key,portrait,tex:images.update(tex),options,preview_slot=slot)
    f=p["forms"][slot]
    def load(path):return source.read(source.choose(path,f["meshArchive"]))
    view=parse(load(f["mesh"]),vii=source.game==4)
    if slot=="normal" and p.get("missingDefaults"):
        view["missingParts"]=[path for kind,paths in p["missingDefaults"].items()
                              if kind not in f.get("attachments",{}) and not (kind=="costume" and f["itemId"]!=p["defaults"][kind])
                              for path in paths]
    if f.get("attachments"):
        equip(source,p,f,view,images,preview=True)
    details=[f["item"]]
    details.extend(v["name"] for v in f.get("attachments",{}).values())
    if slot=="hdd":
        preview_modules(source,p,view,images,load,tid if source.game==5 else texture,details)
    from donor_image import material_maps
    view["sourceMaps"]={}
    for key in view["parts"]:
        image=images.get(key+"_c")
        if image is None:continue
        path=image.info.get("sourceTid")
        if path:view["sourceMaps"][key]=material_maps(source,f["meshArchive"],path)
    return view,images,details


def assemble(source,person,slot,options=None,selected=None):
    """Only preview uses the game's default outfit. Project load/save remains explicit."""
    n=source.game
    if n<=5:return rebirth_set(source,person,slot,options)
    if n==12:
        from virtual_stars_gear import assemble as stars_assemble
        return stars_assemble(source,person,slot,options,selected)
    if n==21:
        from viir_mesh import assemble as viir_assemble
        return viir_assemble(source,person,slot,options,selected)
    from donor_people import selected_profile
    if n in (6,7):
        from game_maker_mesh import geometry
        import game_maker_gear
        p,=[x for x in unity_players(source,preview=True) if x["playerId"]==int(person)]
        if slot=="normal":
            from game_maker_gear import catalog
            items=catalog(source)
            choices={"slot":"normal"}
            for kind,ident in p["defaults"].items():
                if any(i["id"]==ident and i["kind"]==kind and i["owner"] in (0,p["playerId"]) for i in items):
                    choices[kind]=ident
            if options and options.get("slot")==slot:
                choices.update({k:v for k,v in options.items() if v})
            game_maker_gear.select(source,p,choices,items=items)
    elif n in (15,16,17):
        p,=[x for x in source.characters(preview=True) if x["playerId"]==int(person)]
        if slot=="normal":
            import donor_console_gear
            donor_console_gear.select(source,p,options if (options or {}).get("slot")==slot else {},preview=True)
        if n==17:from reverse_ps5 import geometry
        else:from ps3_mesh import geometry
    else:
        p,_=selected_profile(source,person,False)
        if n in (18,19):from svs_switch import geometry
        elif n==20:from super_rpg import geometry
        elif n==14:from ps3_mesh import geometry
        elif n==13:from four_go_mesh import geometry
        elif n==11:from noire_mesh import geometry
        elif n in (8,9,10):return action_set(source,p["forms"][slot],selected)
        else:raise ValueError("Unknown source")
    form=p["forms"][slot]
    if n in (18,19):
        import game_maker_gear
        from switch_gear import outfit
        form["wearables"]=outfit(source,person,slot)
        if n==18:source.preload([part["mesh"] for item in form["wearables"].values() for part in item["parts"]])
    if n==11:
        weapons=sd_weapons(source)[form["modelId"]]
        weapon=selected if selected in weapons else next(iter(weapons),None)
        view,images=geometry(source,form,weapon=weapon)
        return view,images,[form["itemId"]]+([weapons[weapon]] if weapon else [])
    if n==13:
        weapons=[path for _,path in action_parts(source)[form["itemId"]]]
        weapon=selected if selected in weapons else next(iter(weapons),None)
        pair=[path for path in weapons if Path(path).parent==Path(weapon).parent]
        view,images=geometry(source,form,weapons=pair)
        return view,images,[form["label"]]+[Path(path).stem for path in pair]
    view,images=geometry(source,form)
    details=[form.get("label") or ("C%04d" % form["modelId"] if n in (18,19) else str(form["itemId"]))]
    if n in (15,16,17) and slot=="normal":
        from donor_people import console_face
        donor_console_gear.equip(source,form,view,images)
        details.extend(item["name"] for item in form["outfit"])
        if (options or {}).get("slot")==slot:
            console_face(source,form,options,images)
        return view,images,details
    if n==14:
        from profile_parts import equip
        part=equip(source,form,view,images)
        if part:details.append(part["name"]+(" #"+str(part["id"]) if part["id"] else ""))
    if form.get("wearables"):
        game_maker_gear.equip(source,form,view,images)
        details.extend(v["name"] for v in form["wearables"].values())
    if form.get("outfit") or form.get("modules"):
        from donor_world import console_texture
        from reverse_ps5 import texture as reverse_texture
        key="GAME2" if n==17 else "game"
        files={k.lower():k for k in source.table(key)}
        def load(path):return source.read(key,files[path.lower()])
        for item in form.get("outfit",[]):
            weapon=item["kind"]=="weapon"
            add_rigid(view,images,load,reverse_texture if n==17 else console_texture,item["mesh"],item["textureRoot"],
                      item["kind"],"R_weapon" if weapon else "head","tex" if weapon else "acce",n!=17)
            details.append(item["name"])
        if slot=="hdd":
            preview_modules(source,p,view,images,load,reverse_texture if n==17 else console_texture,details,n!=17)
    if n in (6,7,18,19):
        from game_maker_mesh import preview
        view=preview(view)
    return view,images,details


if __name__=="__main__":
    root,reader,n=sys.argv[1:4]
    source=open_donor(dict(game=int(n),folder=root),Path(reader).parent)
    links=catalogue(source)
    if "--categories" in sys.argv:
        from donor_categories import metadata
        links.extend(metadata(source))
    print(json.dumps(links,separators=(",",":")))

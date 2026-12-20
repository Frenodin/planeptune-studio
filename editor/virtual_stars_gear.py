"""Virtual Stars equipment. Resolve DbItem -> attachment record -> socket and original mesh."""
import struct
from virtual_stars import check,characters,path_for
from virtual_stars_index import namespace,key


def table(source,i,address,width):
    from donor_gbin import Gbin
    j = source.find(i,"gbin",address)
    if j is None:
        return
    raw = source.read(i,j,"gbin")
    db = Gbin(raw,"utf-8")
    check(db.kind=="GBNL" and db.stride==width,"equipment layout")
    return raw,db


def links(source):
    if not hasattr(source,"stars_links"):
        # Base attachment dictionary followed by named expansion blocks and
        # the later player table. Only read their typed 15-short records.
        ids = [(51,0x4533a760),(1,0x16f97000),(1,0x16f97001),(5,0x2bcf8abd)]
        for lo,hi in ((0x87ef3e8d,0x87ef3e96),(0x87ef3eb2,0x87ef3ebb),(0x87ef3ed7,0x87ef3edb)):
            ids.extend((5,address) for address in range(lo,hi+1))
        ids.extend(((8,0x31840c8c),(8,0x5ca7991f),(8,0x5ca79924)))
        result = {}
        for i,address in ids:
            data = table(source,i,address,30)
            if data is None:
                continue
            raw,db = data
            check(db.types==dict.fromkeys(range(0,30,2),2),"attachment layout")
            for pos in db.positions():
                ref,_,_,_,kind,*parts = struct.unpack_from("<15H",raw,pos)
                if kind in (0,2):
                    result[ref,kind] = tuple(zip(parts[::2],parts[1::2]))
        source.stars_links = result
    return source.stars_links


def mesh(source,path,owners):
    for i in owners:
        j = source.find(i,"mdl",key(namespace(i)+path.removesuffix(".mdl")))
        if j is not None:
            source.register(i)
            check(source.label(i,j)==path,"equipment identity")
            return dict(mesh=path,archive=i,index=j)


def attachment(source,ref,weapon=False):
    parts = links(source).get((ref,0 if weapon else 2),())
    result = []
    for pos,(anchor,code) in enumerate(parts):
        if not code:
            continue
        if weapon:
            check(not anchor and pos<=1,"weapon hand")
            stem = f"W{code:04}"
            socket = ("LOC_WL01","LOC_WR01")[pos]
        else:
            check(1<=anchor<=15,"accessory socket")
            stem = f"A{code:04}"
            socket = f"LOC_A{anchor:02}"
        part = mesh(source,f"MODEL/ATTACH/{stem}/{stem}.mdl",(54,1,5,6,7,8,9,10))
        if not part:
            return []
        result.append(dict(part,socket=socket,modelId=code))
    return result


def items(source):
    if not hasattr(source,"stars_items"):
        ids = [(1,0x450e3d7c),(57,0x2e5aaaf9),(57,0x2e5aaafa)]
        # Additional English items are kept in separate tables. A few outfits
        # and accessories exist only in the installed Japanese add-on records.
        for lo,hi in ((0x929c8870,0x929c8874),(0x929c8878,0x929c8879),(0x929c8895,0x929c889e),
                      (0x929c88ba,0x929c88be)):
            ids.extend((1,address) for address in range(lo,hi+1))
        ids.extend(((5,0x1ac94bf0),(8,0xede00e8f),(8,0xede00e90),(8,0xede00e91),
                    (10,0x91116ac9),(10,0x91116acb)))
        result = {}
        for i,address in ids:
            data = table(source,i,address,80)
            if data is None:
                continue
            raw,db = data
            check(db.types.get(48)==5 and db.types.get(6)==2,"DbItem")
            for pos in db.positions():
                number,_,_,kind = struct.unpack_from("<4H",raw,pos)
                if kind not in (15,16):
                    continue
                title = db.labels[db.value(pos,48)]
                if not title or title=="DUMMY":
                    continue
                code,variant,player,_,extra,colour = struct.unpack_from("<6H",raw,pos+20)
                if kind==15:
                    owners = (54,1,7,9,8,10)
                    body = mesh(source,path_for(code),owners)
                    if not body:
                        continue
                    face = mesh(source,path_for(code,True),owners)
                    parts = attachment(source,extra) if extra else []
                    if extra and not parts:
                        continue
                    entry = dict(body,role="costume",owner=player,modelId=code,variant=colour,pieces=parts,
                                 face=face and face["mesh"],faceArchive=face and face["archive"])
                else:
                    parts = attachment(source,code)
                    if not parts:
                        continue
                    entry = dict(parts[0],role="accessory",owner=0,variant=variant,pieces=parts)
                result[number] = dict(entry,id=number,title=title)
        source.stars_items = result
    return source.stars_items


def available(source,profile,slot):
    pid = profile.get("playerId",profile.get("heroId"))
    form = profile["forms"][slot]
    if slot=="normal":
        for v in items(source).values():
            if v["owner"] in (0,pid):
                yield v
    ref = form.get("weaponId")
    if ref:
        parts = attachment(source,ref,True)
        if parts:
            title = " + ".join(f'W{v["modelId"]:04}' for v in parts)
            yield dict(parts[0],id=ref,title=title,owner=pid,role="weapon",variant=1,pieces=parts)


def choices(source,rows):
    people = {p["playerId"]:p for p in characters(source)}
    for row in rows:
        gear = list(available(source,people[int(row["id"])],"normal"))
        row["gear"] = {role:[dict(id=item["id"],name=item["title"],mesh=item["mesh"])
            for item in gear if item["role"]==role] for role in ("costume","weapon","accessory")}
    return rows


def catalogue(source):
    from donor_people import display
    result = []
    for p in characters(source):
        for slot,form in p["forms"].items():
            def add(path,role,title,number,model,archive,primary):
                if path:
                    result.append(dict(path=path,player=str(p["playerId"]),name=display(p["player"]),
                        alias=p["player"],slot=slot,kind=role,title=title,id=number,modelId=model,
                        archiveId=archive,primary=primary))
            add(form["mesh"],"body",form["itemId"],0,form["modelId"],form["archive"],True)
            add(form["face"],"face",form["itemId"],0,form["modelId"],form["archive"],True)
            for item in available(source,p,slot):
                role = item["role"]
                primary = role=="weapon" or item["mesh"]==form["mesh"]
                if role=="costume" and not primary:
                    add(item["mesh"],role,item["title"],item["id"],item["modelId"],item["archive"],False)
                    add(item["face"],"face",item["title"],item["id"],item["modelId"],item["faceArchive"],False)
                for part in item["pieces"]:
                    add(part["mesh"],"accessory" if role=="costume" else role,item["title"],item["id"],
                        part["modelId"],part["archive"],primary)
    return result


def select(source,profile,settings):
    settings = settings or {}
    slot = settings.get("slot","normal")
    if slot not in profile["forms"]:
        return
    form = profile["forms"][slot]
    gear = list(available(source,profile,slot))
    equipped = []
    for role in ("costume","accessory","weapon"):
        number = settings.get(role)
        if number:
            chosen = [x for x in gear if x["role"]==role and x["id"]==int(number)]
            check(len(chosen)==1,"gear "+role)
            item = chosen[0]
        elif role=="costume":
            item = next((x for x in gear if x["role"]==role and x["mesh"]==form["mesh"]),None)
            if item is None:
                continue
        else:
            continue
        if role=="costume":
            form.setdefault("motionMesh",form["mesh"])
            form.update(mesh=item["mesh"],modelId=item["modelId"],archive=item["archive"],
                        label=item["title"],itemId=item["id"],faceArchive=form.get("faceArchive",form.get("archive",54)))
            if item["face"]:
                form.update(face=item["face"],faceArchive=item["faceArchive"])
        if item["pieces"]:
            equipped.append(item)
    form["equipmentParts"] = equipped


def assemble(source,person,slot,options=None,selected=None):
    from virtual_stars import person_profile
    from virtual_stars_mesh import geometry
    profile,_ = person_profile(source,person,False)
    form = profile["forms"][slot]
    settings = dict(options) if options and options.get("slot",slot)==slot else {}
    settings["slot"] = slot
    for item in available(source,profile,slot):
        if settings.get(item["role"]):
            continue
        if (item["role"]=="weapon" or item["mesh"]==selected or (selected and item.get("face")==selected)
                or any(x["mesh"]==selected for x in item["pieces"])):
            settings[item["role"]] = item["id"]
    select(source,profile,settings)
    view,images = geometry(source,form)
    details = [form.get("label") or str(form["itemId"])]
    details.extend(x["title"] for x in form.get("equipmentParts",[]) if x["role"]!="costume")
    return view,images,details


def variant(source,i,refs,item):
    from virtual_stars_material import locate,reference
    number = item["variant"]
    result = []
    for ref in refs:
        path = ref.get("original","").removesuffix(".dds")
        alt = path.replace("/TEXTURE/001/",f"/TEXTURE/{number:03}/")
        chosen = None
        if path.startswith("MODEL/ATTACH/A3073/TEXTURE/001/") and number in (1,2):
            # The stock red bag uses /001/. The five black maps have a separate
            # key sequence between the red and blue sets in the base archive.
            if number==1 and i==54 and source.find(i,"tex",0x35cd4cbd) is not None:
                rows = source.table(i)[1]
                pos = ref["index"]-source.starts[i]
                match = source.find(i,"tex",key(path.replace("/001/","/003/")))
                if (match==pos+10 and rows[pos+5][2:4]==rows[pos][2:4]
                        and rows[pos+5][4] in (0x35cd4cbd,0xf3fa02e3,0x35cd4cc8,0xb6dfc469,0x57b89996)):
                    chosen = reference(source,i,pos+5,path,ref["role"])
        elif alt!=path:
            chosen = locate(source,i,alt,ref["role"])
        result.append(chosen or ref)
    return result


def attach(source,view,images,item):
    from donor_static import attach as rigid
    from virtual_preview import surface
    from virtual_stars_material import colour
    for part in item["pieces"]:
        i,j = part["archive"],part["index"]
        source.register(i)
        check(source.label(i,j)==part["mesh"],"equipment identity")
        matches = [bone for bone in view["bones"] if bone.split("_G",1)[0]==part["socket"]]
        check(len(matches)==1,"gear socket")
        mesh,labels = surface(source,i,j)
        kind = item["role"]+"_"+part["socket"]
        textures = {}
        for k,index in enumerate(mesh["parts"]):
            refs = variant(source,i,labels[index][1],item)
            textures[f"{index}_c"] = colour(source,refs)
            name = f"donor_{kind}_{k}"
            check(name not in view["parts"],"duplicate equipment")
            view["sourceMaps"][name] = [r for r in refs if r["role"]!="constant"]
            view.setdefault("partLabels",{})[name] = item["title"]
        mesh["parts"] = {str(k):f for k,f in mesh["parts"].items()}
        # Signal rigid handling even for non-skinned props.
        mesh["rest"] = view["rest"][:1]
        rigid(view,images,mesh,textures,kind,matches[0])

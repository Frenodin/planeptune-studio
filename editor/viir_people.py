"""VIIR DbCharaPlayer -> DbItem -> CSH models, variants and status portraits."""
import struct
from rebirth_hero import table
from viir import check,DB
from viir_names import key
from viir_gear import equip


def database(source,code,width):
    j = source.find(63,"gbin",code)
    check(j is not None, "database key")
    return table(source.read(63,j,"gbin"),width)


def text(row,strings):
    offset, = struct.unpack_from("<I",row,8)
    check(offset < len(strings), "GBNL text")
    return strings[offset:strings.index(0,offset)].decode("utf8")


def enemies(source):
    return {struct.unpack_from("<H",row,16)[0] for row in database(source,0xf4b732ac,168)[0]}-{0}


def items(source):
    data,strings = database(source,0xd70f96a5,160)
    result = {}
    for row in data:
        number, = struct.unpack_from("<H",row,2)
        kind, = struct.unpack_from("<I",row,32)
        if kind not in (1,3,4,5,6,7,8,9,10):
            continue
        model,trans,extra,color,hdd,next_color = struct.unpack_from("<6H",row,48)
        result[number] = dict(id=number,kind=kind,owner=row[39],title=text(row,strings),
                              models=(model,trans,extra),variants=(color,hdd,next_color))
    return result


def mesh(source,i,stem):
    for ext in ("mdlx","mdl"):
        j = source.find(i,ext,key(stem))
        if j is not None:
            return stem+"."+ext


def portrait_id(person,slot):
    # The three 768x768 portrait groups in GDAT 051 use decimal player numbers.
    prefix = {"normal":0xf40b4cfc,"hdd":0x8bb675d0,"next":0x8bd30ec1}[slot]
    return prefix+(person//10)*37+person%10-1


def portrait_name(person,slot):
    return f"PICTURE/CHARA/{slot}/{person:03}.tex"


def model(source,person,slot,code,item,label,variant,offset):
    stem = f"C{code:03}"
    folder = f"MODEL/CHARA/{stem}/"
    path = mesh(source,55,folder+stem)
    if not path:
        return None
    def attachment(*codes):
        return next((part for code in codes if (part:=mesh(source,55,folder+code+"/"+stem+"_"+code))),None)
    face = attachment("FA001","FA002")
    shoes = attachment("F001")
    return dict(modelId=code,itemId=item,mesh=path,label=label,archive=55,face=face,shoes=shoes,
                portrait=portrait_name(person,slot),textureSet=variant,linkOffset=offset,
                nextArmor=slot=="next",scale=1,entries=[])


def characters(source):
    players,strings = database(source,0x8bb56e67,168)
    gear = items(source)
    for k,row in enumerate(players):
        pid, = struct.unpack_from("<H",row,4)
        code,variant,next_id,next_variant = struct.unpack_from("<4H",row,16)
        weapon,_,costume,accessory,core = struct.unpack_from("<5H",row,48)
        name = text(row,strings)
        check(pid and name and costume in gear, "player")
        if pid==12 and name=="Neptune":
            name = "NeptuneA"
        forms = {}
        for slot,item,field,expected in (("normal",costume,0,3),("hdd",core,1,5)):
            if not item:
                continue
            entry = gear[item]
            check(entry["kind"]==expected and entry["owner"] in (0,pid), "equipped item")
            number,color = entry["models"][field],entry["variants"][field]
            if not field:
                check((number,color)==(code,variant), "default model")
            form = model(source,pid,slot,number,item,entry["title"],color,k*168+52+field*4)
            if form:
                if field:
                    modules = []
                    for kind,ref in enumerate(struct.unpack_from("<5H",row,58),6):
                        if not ref:
                            continue
                        part = gear[ref]
                        check(part["kind"]==kind and part["owner"] in (0,pid),"processor item")
                        module = equip(source,number,part,field)
                        if module:
                            modules.append(module)
                    form["modules"] = modules
                forms[slot] = form
        # NEXT has its own rig. Gold Third shares the base rig, with one
        # processor set linked directly by the transformation record.
        if next_id and next_id < 1000:
            form = model(source,pid,"next",next_id,0,f"NEXT C{next_id:03}",next_variant,k*168+20)
            if form:
                forms["next"] = form
        elif next_id and "normal" in forms and "hdd" not in forms:
            title = f"{name} · {next_id}"
            module = equip(source,code,dict(kind=0,id=next_id,title=title,models=(0,next_id,0),
                                          variants=(0,next_variant,0)),1)
            if module:
                forms["hdd"] = dict(forms["normal"],modules=[module],portrait=portrait_name(pid,"hdd"),
                                    label=title,linkOffset=k*168+20,entries=[])
        if forms:
            yield dict(format=1,app=source.app,game=source.game,database=DB,playerId=pid,player=name,
                       defaults=dict(weapon=weapon,costume=costume,accessory=accessory,core=core),forms=forms)


def person_profile(source,person,pictures=True):
    from viir_image import texture
    profile, = (p for p in characters(source) if p["playerId"]==int(person))
    images = {}
    if pictures:
        for slot,form in profile["forms"].items():
            j = source.find(51,"tex",portrait_id(profile["playerId"],slot))
            if j is None:
                continue
            source.labels[51,j] = form["portrait"]
            image = texture(source.read(51,j,"tex"))
            check(image.size==(768,768), "status portrait")
            images[slot] = image
    return profile,images


def options(source,profile,slot,gear):
    """Include shared items only where the attachment table names this actor's rig."""
    pid = profile["playerId"]
    field = ("normal","hdd","next").index(slot)
    form = profile["forms"][slot]
    for entry in gear.values():
        if entry["owner"] not in (0,pid) or not entry["models"][field]:
            continue
        kind = entry["kind"]
        if kind in (1,4,6,7,8,9,10):
            part = equip(source,form["modelId"],entry,field)
            if part:
                yield part
        elif (kind==3 and field==0) or (kind==5 and field==1):
            code = entry["models"][field]
            path = mesh(source,55,f"MODEL/CHARA/C{code:03}/C{code:03}") if code else None
            if path:
                yield dict(entry,role="costume",mesh=path,modelId=code,archive=55,variant=entry["variants"][field])


def catalogue(source):
    from donor_people import display
    links = []
    gear = items(source)
    for p in characters(source):
        for slot,form in p["forms"].items():
            def add(path,role,title,number,model_id,archive,primary):
                if path:
                    links.append(dict(path=path,player=str(p["playerId"]),name=display(p["player"]),alias=p["player"],
                        slot=slot,kind=role,title=title,id=number,modelId=model_id,archiveId=archive,primary=primary))
            for field,role in (("mesh","body"),("face","face"),("shoes","costume")):
                add(form[field],role,form["label"],form["itemId"],form["modelId"],55,True)
            for item in options(source,p,slot,gear):
                if item["role"]=="costume" and item["id"]==form["itemId"]:
                    continue
                primary = (p["defaults"].get(item["role"])==item["id"] or
                           any(v["id"]==item["id"] for v in form.get("modules",[])))
                for part in item.get("pieces",[item]):
                    add(part["mesh"],item["role"],item["title"],item["id"],part["modelId"],part["archive"],primary)
            for item in form.get("modules",[]):
                if item["kind"]==0:
                    for part in item["pieces"]:
                        add(part["mesh"],"processor",item["title"],item["id"],part["modelId"],part["archive"],True)
    return links


def choices(source,rows):
    gear = items(source)
    profiles = {p["playerId"]:p for p in characters(source)}
    for row in rows:
        available = list(options(source,profiles[int(row["id"])],"normal",gear))
        row["gear"] = {role:[dict(id=item["id"],name=item["title"],mesh=item["mesh"])
            for item in available if item["role"]==role] for role in ("costume","weapon","accessory")}
    return rows


def select(source,profile,settings):
    if not settings:
        return
    requested = [role for role in ("costume","weapon","accessory","processor") if settings.get(role)]
    moving = settings.get("expressive") and settings.get("motion")
    if not requested and not moving:
        return
    slot = settings["slot"]
    form = profile["forms"][slot]
    wearables = {}
    if requested:
        gear = list(options(source,profile,slot,items(source)))
        for role in requested:
            matching = [v for v in gear if v["role"]==role and v["id"]==int(settings[role])]
            if not matching and role=="accessory" and slot=="normal" and int(settings[role])==profile["defaults"][role]:
                # E-Sha's default ear post is part of her actor. DbItem has no attach ID.
                base = items(source).get(int(settings[role]))
                if base and base["kind"]==4 and not any(base["models"]):
                    continue
            check(len(matching)==1,"gear "+role)
            item = matching[0]
            if role=="costume":
                default = form["mesh"]
                outfit = model(source,profile["playerId"],slot,item["modelId"],item["id"],
                               item["title"],item["variant"],form["linkOffset"])
                check(outfit and outfit["mesh"]==item["mesh"],"costume")
                form.update(outfit,motionMesh=default)
            elif role=="processor":
                form["modules"] = [v for v in form.get("modules",[]) if v["kind"]!=item["kind"]]+[item]
            else:
                wearables[role] = item
    if wearables:
        form["wearables"] = wearables
    if moving and form.get("face") and "/FA001/" in form["face"]:
        # VR mouths use a jaw rig. The parallel FA002 export has the same
        # player skeleton and the game's own two-dimensional speech atlas.
        path = form["face"].replace("FA001","FA002")
        check(mesh(source,55,path.rsplit(".",1)[0])==path,"speech face")
        form["face"] = path

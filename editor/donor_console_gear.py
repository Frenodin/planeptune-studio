"""Explicit item and colour selections from mk2, Victory and ReVerse."""
from donor_costume_motion import outfit_clips,replace_mesh
from donor_gbin import Gbin,require


KINDS = {0:"weapon",3:"costume",4:"accessory"}


def archive(source):
    require(source.game in (15,16,17),"Console installation")
    return "GAME2" if source.game==17 else "game"


def records(source):
    ps5,mk2 = source.game==17,source.game==15
    files = source.table(archive(source))
    system = "SYSTEM" if ps5 else "system"
    prefix = "database_en/" if source.game==16 else "database/"
    characters = Gbin(source.read(system,prefix+"stCharaPlayer.gbin"))
    items = Gbin(source.read(system,prefix+"stItem.gbin"))
    require(characters.stride==(1128 if mk2 else 1288) and items.stride==(
            420 if ps5 else 408 if mk2 else 292),"Equipment table stride")
    paths = {}
    for path in files:
        if path.startswith(("MODEL/CHARA/","MODEL/ACCESSORY/","MODEL/WEAPON/")):
            key = path.lower()
            paths[key] = path if key not in paths else None

    def resource(path):
        actual = paths.get(path.lower())
        if actual and files[actual][-1]>100:
            return actual

    kind_at = 288 if ps5 else 160
    at = 180 if mk2 else 184
    masks,gear,missing = {},{},{}
    for pos in items.positions():
        ident = items.value(pos,4)
        if not ident:
            continue
        require(ident not in masks,"Duplicate equipment ID")
        mask = masks[ident] = items.value(pos,kind_at-4)
        kind = KINDS.get(items.value(pos,kind_at))
        if not kind or not mask:
            continue
        model,colour = items.value(pos,12),items.value(pos,14)
        title = items.labels.get(items.value(pos,8))
        if not (model and colour and title) or "<BLANK>" in title:
            continue
        folder = "chara" if kind=="costume" else kind
        root = f"model/{folder}/{model:03}/"
        prefix = root+f"texture/{colour:03}/"
        stems = {"costume":("002",),"weapon":("r_weapon","l_weapon"),
                 "accessory":("head","equip_06")}[kind]
        body = {"costume":"body","weapon":"tex","accessory":"acce"}[kind]
        image = resource(prefix+body+"_c.tid")
        if not image and kind in ("accessory","costume"):
            image = resource(prefix+body+".tid")
        parts = []
        for stem in stems:
            mesh = resource(root+stem+".ism2")
            if mesh:
                parts.append(dict(mesh=mesh,stem=stem))
        if not parts or not image:
            missing[ident] = []
            if not parts:
                missing[ident].append(root+stems[0]+".ism2")
            if not image:
                missing[ident].append(prefix+body+"_c.tid")
            continue
        gear[ident] = dict(id=ident,kind=kind,name=title,mesh=parts[0]["mesh"],
                           modelId=model,textureSet=colour,parts=parts,texture=image,
                           textureRoot=image.rsplit("/",1)[0]+"/",linkOffset=pos)
    for pos in characters.positions():
        pid = characters.value(pos,4)
        base = characters.value(pos,at)
        if not pid or not base:
            continue
        defaults = dict(costume=base,weapon=characters.value(pos,at-12),accessory=characters.value(pos,at+4))
        # ReVerse has an extra Neptune record (ID 31). Its three starting
        # items all refer to the first player's bit, just like ID 1.
        bit = masks.get(base,0)
        require(bit and bit&(bit-1)==0 and
                (pid<=32 and bit==1<<(pid-1) or ps5 and pid==31 and bit==1 and
                 all(masks.get(k)==bit for k in defaults.values())),"Equipment owner")
        options = {k:[] for k in KINDS.values()}
        for ident,entry in gear.items():
            if masks[ident]&bit:
                options[entry["kind"]].append(entry)
        yield pid,dict(gear=options,defaults=defaults,missingDefaults={
            key:missing[ident] for key,ident in defaults.items() if ident in missing})


def inventory(source):
    if not hasattr(source,"_console_gear"):
        entries = list(records(source))
        require(len(entries)==len(dict(entries)),"Player equipment identity")
        source._console_gear = dict(entries)
    return source._console_gear


def choices(source,rows,paths):
    by_player = inventory(source)
    for player in rows:
        if "normal" not in player["forms"]:
            continue
        personal = by_player[int(player["id"])]
        # Keep motion choices per player even if two rows share one item.
        gear = {kind:[dict(item) for item in group] for kind,group in personal["gear"].items()}
        outfit_clips(gear["costume"],player["forms"]["normal"],paths)
        player["gear"] = gear
    return rows


def players(source):
    by_player = inventory(source)
    for record in source.characters(preview=True):
        if "normal" in record["forms"]:
            record.update(by_player[record["playerId"]])
            form = record["forms"]["normal"]
            form.pop("outfit",None)
            base = next((e for e in record["gear"]["costume"] if e["id"]==form["itemId"]),None)
            if base:
                require(form["mesh"]==base["mesh"],"Default costume")
                form["textureRoot"] = base["textureRoot"]
        yield record


def select(source,profile,options,*,preview=False):
    selected = {k:int(options[k]) for k in KINDS.values() if (options or {}).get(k)}
    if not selected and not preview:
        return
    require("normal" in profile["forms"] and (not selected or options.get("slot")=="normal"),
            "Equipment · normal")
    form = profile["forms"]["normal"]
    record = inventory(source)[profile.get("playerId",profile.get("heroId"))]
    require(record["defaults"]["costume"]==form["itemId"],"Equipment source")
    form["outfit"] = []
    for kind,entries in record["gear"].items():
        ident = selected.get(kind) or (record["defaults"][kind] if preview else 0)
        if not ident:
            continue
        item = next((entry for entry in entries if entry["id"]==ident),None)
        if not item and kind not in selected:
            form.setdefault("missingParts",[]).extend(record["missingDefaults"].get(kind,[]))
            continue
        require(item is not None,f"{kind} · {ident}")
        if kind=="costume":
            replace_mesh(form,item)
            form.update(itemId=item["id"],label=item["name"],linkOffset=item["linkOffset"])
        else:
            form["outfit"].append(item)


def weapon_grip(view,side):
    grip = side+"_weapon"
    hand = side+"_hand"
    if grip not in view["bones"]:
        return hand,None
    parent = view["parents"][view["bones"].index(grip)]
    # Some Victory and ReVerse grips are world-space children of 'point'.
    # Keep their bind transform but make the corresponding hand carry them.
    # Other grips are already parented to the actual hand, even in the
    # few cases with swapped left/right names.
    return grip,hand if parent>=0 and view["bones"][parent]=="point" else None


def equip(source,form,view,images):
    """Load both sides of a set from the same item and colour directory."""
    from console_tid import texture
    from donor_static import attach,rigid
    key = archive(source)
    def load(path):
        b = source.read(key,path)
        index = source.sources[key,path]["index"]
        if index not in form["entries"]:
            form["entries"].append(index)
        return b

    if form.get("missingParts"):
        view.setdefault("missingParts",[]).extend(form["missingParts"])
    for item in form.get("outfit",[]):
        image = texture(load(item["texture"]),source.game)
        image.info["sourceTid"] = item["texture"]
        for p in item["parts"]:
            stem = p["stem"]
            part = rigid(load(p["mesh"]),ps3=source.game!=17,bind_pose=True)
            socket,driver = "head",None
            if item["kind"]=="weapon":
                socket,driver = weapon_grip(view,stem[0].upper())
            if source.game==15:
                # The same scene units and 0.71 target scale apply to the
                # mk2 costume, its inverse binds and its local equipment.
                part["vertices"] *= view["motionScale"]
            before = set(view["parts"])
            label = item["kind"]+"_"+stem
            attach(view,images,part,{"colour":image},label,socket,rigid_part=True,driver=driver)
            for slot in view["parts"].keys()-before:
                view.setdefault("partLabels",{})[slot] = f'{item["name"]} #{item["id"]}'
    form.update(vertices=len(view["vertices"]),triangles=sum(map(len,view["parts"].values())),
                textures={k:list(image.size) for k,image in images.items()})

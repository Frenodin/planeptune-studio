"""Resolve player and outfit references using the selected game's own tables."""
import json
import sys
from struct import unpack_from
from pathlib import Path
from rebirth import Install


def number(data,offset,width=2):
    return unpack_from({1:"B",2:"<H",4:"<I"}[width],data,offset)[0]


def rows(source,read,preview=False):
    from rebirth_hero import table
    n=source.game
    vii=n==4
    shg=n==5
    off=4 if n==3 else 0
    prefix="database_en/db" if vii else "database/st"
    pack="data/SYSTEM00000.pac" if shg else None
    players,text=table(read(prefix+"charaplayer.gbin",pack),[1288,1288,1308,208,1528][n-1])
    items,labels=table(read(prefix+"item.gbin",pack),128 if vii else 296 if shg else 292)
    catalog={number(r,2 if vii else 4,2 if vii else 4):r for r in items}
    attachments={}
    if vii:
        data=read("database_en/dbattach.gbin")
        if data[-64:-60]!=b"GBNL" or number(data,len(data)-36,4)!=28:raise ValueError("dbAttach")
        for i in range(number(data,len(data)-40,4)):
            key,a,b,_,_,acc,_,weapon=unpack_from("<8H",data,i*28)
            attachments.setdefault(key,[]).append((a,b,acc,weapon))
    for p in players:
        pid=number(p,8 if shg else 4+off)
        if not pid:continue
        pos=14 if shg else 8+off
        name=(text[number(p,8,4):] if vii else p[pos:pos+36]).partition(b"\0")[0].decode("cp932")
        portrait=pid if vii else number(p,60 if shg else 48+off)
        forms={}
        for slot in ("normal","hdd","next"):
            hdd=slot=="hdd"
            if slot=="next":
                if not vii or not number(p,94) or not number(p,20):continue
                model,variant=number(p,20),p[22]
                item_id=None
                label="NEXT"
            else:
                item_id=number(p,90+4*hdd) if vii else number(p,(372 if shg else 184+off)+8*hdd,4)
                if not item_id:continue
                item=catalog[item_id]
                label=labels[number(item,8,4):].partition(b"\0")[0].decode("cp932","replace")
                if vii:
                    model=number(item,46 if hdd else 44)
                    variant=item[51 if hdd else 50]
                else:
                    model=number(item,14+2*pid if hdd else 12)
                    variant=number(item,78+2*pid if hdd else 14)
            root=f"model/chara/{model:03}/"
            sub="trans02/" if slot=="next" else ("trans01/" if vii else "trans/") if hdd else ""
            picture=f"picture/chara/{sub}{portrait:03}.tid"
            folder=root+f"texture/{variant:03}"
            forms[slot]=dict(itemId=item_id,item=label,modelId=model,mesh=root+"002.ism2",
                meshArchive="data/GAME200000.pac" if shg else None,portrait=picture,
                textureSet=variant,textureRoot=folder+(".cl3" if vii else "/"))
        if "normal" in forms:
            gear={"costume":[],"accessory":[],"weapon":[]}
            unavailable={}
            for ident,r in catalog.items():
                model=number(r,44 if vii else 12)
                color=r[50] if vii else number(r,14)
                if not model or not color:continue
                if vii:
                    if r[35]!=pid:continue
                    kind={4:"costume",5:"accessory",1:"weapon"}.get(r[25])
                    if not kind:continue
                else:
                    if pid>32 or not (number(r,156,4)&(1<<(pid-1))):continue
                    kind={3:"costume",4:"accessory",0:"weapon"}.get(number(r,160,4))
                    if not kind or (kind=="weapon" and not 0<number(r,164)<35):continue
                if kind=="costume":
                    root=f"model/chara/{model:03}/"
                    path=root+"002.ism2"
                elif vii:
                    code=next((v[2 if kind=="accessory" else 3] for v in attachments.get(model,[])
                        if v[0]<=forms["normal"]["modelId"]<=v[1]),0)
                    if not code:continue
                    root=f"model/attach/{kind[0]}{code:04}/"
                    path=root+"model.ism2"
                else:
                    root=f"model/{kind}/{model:03}/"
                    path=root+("head.ism2" if kind=="accessory" else "r_weapon.ism2")
                socket=None
                expected=path
                parts=[]
                if not vii and kind in ("weapon","accessory"):
                    # Preserve both halves of a paired item. Some left-handed
                    # weapons and hairpieces have no right or head file.
                    candidates=(("r_weapon","R_hand"),("l_weapon","L_hand")) if kind=="weapon" else (
                                ("head","head"),("equip_06","head"))
                    for stem,anchor in candidates:
                        asset=root+stem+".ism2"
                        try:
                            record=source.choose(asset,"data/GAME200000.pac" if shg else None)
                        except ValueError:
                            continue
                        if record.size>100:parts.append(dict(mesh=asset,socket=anchor))
                    if parts:
                        path=parts[0]["mesh"]
                        if path!=expected:socket=parts[0]["socket"]
                prefix=root+f"texture/{color:03}"
                tex=prefix+(".cl3" if vii else "/")
                required=tex if vii else tex+{"costume":"body","weapon":"tex","accessory":"acce"}[kind]+"_c.tid"
                if (path not in source.entries or required not in source.entries or
                        not vii and kind in ("weapon","accessory") and not parts):
                    if preview:
                        unavailable[ident]=([expected] if path not in source.entries else [])+(
                            [required] if required not in source.entries else [])
                    continue
                label=labels[number(r,8,4):].partition(b"\0")[0].decode("cp932","replace")
                if not label or "<BLANK>" in label:continue
                gear[kind].append(dict(id=ident,name=label,mesh=path,textureRoot=tex,textureSet=color,modelId=model,
                                       **({"socket":socket} if socket else {}),**({"parts":parts} if len(parts)>1 else {})))
            result=dict(playerId=pid,player=name,forms=forms,gear=gear)
            if preview:
                base=90 if vii else 372 if shg else 184+off
                width=2 if vii else 4
                defaults={kind:number(p,base+delta*width,width)
                          for kind,delta in (("costume",0),("accessory",1),("weapon",-3))}
                result["defaults"]=defaults
                result["missingDefaults"]={k:unavailable[v] for k,v in defaults.items() if v in unavailable}
                if not vii and pid<=32 and "hdd" in forms:
                    parts=[]
                    for ident in [defaults["weapon"]]+[number(p,base+i*width,width) for i in range(3,8)]:
                        if not ident or ident not in catalog:continue
                        r=catalog[ident]
                        model,color=number(r,14+2*pid),number(r,78+2*pid)
                        kind=number(r,160,4)
                        if not model or not color or kind not in (0,6,7,8,9,10):continue
                        folder=f"model/{'weapon' if kind==0 else 'processor'}/{model:03}/"
                        label=labels[number(r,8,4):].partition(b"\0")[0].decode("cp932","replace")
                        parts.append(dict(id=ident,kind=kind,name=label,folder=folder,textureRoot=folder+f"texture/{color:03}/"))
                    result["processor"]=parts
            yield result


def expression(anm,read,pose=0,blink=False,speech=0):
    """Composite the texture cells referenced by a face ANM 1.3 or 1.4 pose."""
    from rebirth_motion import region,label
    from rebirth_tid import Image
    order="<" if anm[3]==63 else ">"
    version,count=unpack_from(order+"fI",anm)
    if round(version,3) not in (1.3,1.4) or not 0<=pose<count<=4096:raise ValueError("ANM pose")
    pos=8+count*96
    total,=unpack_from(order+"I",anm,pos)
    table=pos+4+57*total
    num,=unpack_from(order+"I",anm,table)
    if not 0<num<=64 or total>8192:raise ValueError("ANM layers")
    layers={}
    name_by_id={}
    dest=None
    for i in unpack_from(order+"8i",anm,8+pose*96):
        if i==-1:continue
        if not 0<=i<total:raise ValueError("ANM index")
        tex,part,cols,rows,cell,x,y,w,h=unpack_from(order+"5I4f",anm,pos+4+i*57)
        if tex>=num or not (0<cols<=32 and 0<rows<=32 and cell<cols*rows):raise ValueError("ANM grid")
        if tex not in layers:
            name=label(region(anm,table+4+32*tex,32))
            if not name.endswith(".tid") or any(c in name for c in "/\\:"):raise ValueError("ANM path")
            name_by_id[tex]=name
            layers[tex]=read(name)
        combined=name_by_id[tex].startswith("parts_")
        if blink and part in (3,4) and (combined or name_by_id[tex].startswith("eyelid_")):
            if cols*rows<10:raise ValueError("ANM eyelid")
            cell=(48 if combined else 8)+cell%2
        if speech and part==7 and (combined or name_by_id[tex].startswith("mouth_")):
            cell=unpack_from(order+"i",anm,8+pose*96+48+speech*4)[0]
            if combined:
                if not 0<=cell<total:raise ValueError("ANM mouth record")
                tx,channel,c,r,cell=unpack_from(order+"5I",anm,pos+4+cell*57)
                if (tx,channel,c,r)!=(tex,part,cols,rows):raise ValueError("ANM mouth grid")
            if not 0<=cell<cols*rows:raise ValueError("ANM mouth")
        img=layers[tex]
        tw,th=img.width//cols,img.height//rows
        if not (0<w<=2048 and 0<h<=2048 and w==int(w) and h==int(h) and 0<=x<=4096 and 0<=y<=4096):raise ValueError("ANM cell size")
        if dest is None:dest=Image.new("RGBA",(int(w),int(h)))
        u,v=(cell%cols)*tw,(cell//cols)*th
        dest.alpha_composite(img.crop((u,v,u+tw,v+th)).resize((int(w),int(h))),(int(x-w/2),int(y-h/2)))
    if dest is None:raise ValueError("ANM empty")
    return dest


def face_atlas(image,game):
    # Re;Birth and SHG use bottom-up face TIDs. VII already reverses V
    # when decoding the face mesh. Apply this only to ANM composites.
    from PIL import Image
    return image if game==4 else image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def extra_mouth(images,raw,layer,pose,game):
    # Keep indices 0..5 compatible with three-position clips.
    try:
        extra=[face_atlas(expression(raw,layer,pose,blink,mouth),game)
               for blink in (False,True) for mouth in (1,3)]
    except ValueError:
        return
    if len({v.tobytes() for v in [images["animated0"],images["animated1"],images["animated2"],*extra[:2]]})<4:return
    for i,cell in enumerate(extra,6):images["animated"+str(i)]=cell


def console_face(source,form,options,images):
    """mk2, Victory and ReVerse use big-endian ANM and their own TID layouts."""
    from functools import lru_cache
    from console_tid import texture as console_texture
    from editor_text import tr
    pose=int(options.get("pose") or 0)
    moving=options.get("expressive") and options.get("motion")
    if not moving and not pose:return
    archive="GAME2" if source.game==17 else "game"
    root=form["mesh"].rsplit("/",1)[0]+"/"
    def read(key):
        path=root+key
        data=source.read(archive,path)
        i=source.sources[archive,path]["index"]
        if i not in form["entries"]:form["entries"].append(i)
        return data
    if "face_c" not in images or root+"face.anm" not in source.table(archive):
        raise ValueError(tr("Для этой формы нет лицевой анимации.","No facial animation for this form."))
    raw=read("face.anm")
    @lru_cache(maxsize=12)
    def layer(name):
        prefix=f"TEXTURE/{form.get('textureSet',1):03}/"
        return console_texture(read(prefix+name),source.game)
    def frame(i):return face_atlas(expression(raw,layer,pose,i>=3,i%3*2),source.game)
    if moving:
        cells=[frame(i) for i in range(6)]
        if any(cells[a].tobytes()==cells[b].tobytes() for a,b in ((0,3),(0,2))):
            raise ValueError(tr("У этой позы нет движения век или рта. Попробуйте позу 0.",
                                "This pose has no eye or mouth movement. Try pose 0."))
        for i,cell in enumerate(cells):images["animated"+str(i)]=cell
        extra_mouth(images,raw,layer,pose,source.game)
    else:
        images["expression" if options.get("motion") else "face_c"]=frame(0)


def resolve(source, player_id=None, collect=None, options=None, *, preview_slot=None):
    records=[]
    def load(name,archive=None):
        record=source.choose(name,archive)
        payload=source.read(record)
        records.append(source.provenance(record,payload))
        return payload
    roster=list(rows(source,load,preview=bool(preview_slot)))
    if player_id is None:return roster
    person,=[row for row in roster if row["playerId"]==player_id]
    if preview_slot:
        options=dict(options or {}) if (options or {}).get("slot")==preview_slot else {}
        options["slot"]=preview_slot
        if preview_slot=="normal":
            for key,ident in person["defaults"].items():
                if not options.get(key) and any(c["id"]==ident for c in person["gear"][key]):
                    options[key]=ident
    if options:
        selected={}
        for kind,choices in person["gear"].items():
            if not options.get(kind):continue
            if options.get("slot")!="normal":raise ValueError("Equipment · normal")
            item,=[c for c in choices if c["id"]==int(options[kind])]
            if kind=="costume":
                from donor_costume_motion import replace_mesh
                normal=person["forms"]["normal"]
                replace_mesh(normal,item)
                normal.update(itemId=item["id"],item=item["name"])
            else:selected[kind]=item
        person["forms"]["normal"]["attachments"]=selected
    from rebirth_tid import texture
    from megadimension import tid,colors
    vii=source.game==4
    shg=source.game==5
    decode=tid if vii or shg else texture
    for kind,form in person["forms"].items():
        if preview_slot and preview_slot!=kind:continue
        root=form["mesh"].rsplit("/",1)[0]+"/"
        opt=options if options and options.get("slot")==kind else {}
        pose=int(opt.get("pose") or 0)
        mesh=load(form["mesh"],form["meshArchive"])
        if mesh[:4]!=b"ISM2" or number(mesh,16,4)!=len(mesh):raise ValueError(form["mesh"])
        portrait=None if preview_slot else decode(load(form["portrait"],"data/GAME00000.pac" if shg else None))
        prefix=form["textureRoot"]
        if vii:
            images=colors(load(prefix))
            images["face_c"]=expression(load(root+"face.anm"),lambda name:tid(load(root+"face/001/"+name)),pose)
            images.setdefault("special_01_c",images["hair_c"])
            if "parts_c" in images:images.setdefault("special_02_c",images["parts_c"])
        else:
            images={key[len(prefix):-4]:decode(load(key,form["meshArchive"]))
                    for key in sorted(source.entries) if key.startswith(prefix) and key.endswith("_c.tid")}
        if preview_slot and not vii:
            for image_key,img in images.items():img.info["sourceTid"]=prefix+image_key+".tid"
        if "face_c" not in images or (pose and not vii):
            images["face_c"]=face_atlas(expression(load(root+"face.anm",form["meshArchive"]),
                lambda name:decode(load(prefix+name,form["meshArchive"])),pose),source.game)
        if opt.get("expressive") and opt.get("motion"):
            from functools import lru_cache
            raw=load(root+"face.anm",None if vii else form["meshArchive"])
            @lru_cache(maxsize=16)
            def layer(name):
                return tid(load(root+"face/001/"+name)) if vii else decode(load(prefix+name,form["meshArchive"]))
            for index in range(6):
                cell=expression(raw,layer,pose,index>=3,(index%3)*2)
                images["animated"+str(index)]=face_atlas(cell,source.game)
            extra_mouth(images,raw,layer,pose,source.game)
            if images["animated0"].tobytes()==images["animated3"].tobytes():
                raise ValueError("Для этой позы нет отдельного слоя век. Выберите другую позу.")
            if images["animated0"].tobytes()==images["animated2"].tobytes():
                raise ValueError("У этой позы неподвижный рот. Выберите позу 0.")
        if pose and opt.get("motion"):
            images["expression"]=images["face_c"]
            if vii:
                images["face_c"]=expression(load(root+"face.anm"),lambda name:tid(load(root+"face/001/"+name)))
            elif (prefix+"face_c.tid") in source.entries:
                images["face_c"]=decode(load(prefix+"face_c.tid",form["meshArchive"]))
            else:
                images["face_c"]=face_atlas(expression(load(root+"face.anm",form["meshArchive"]),
                    lambda name:decode(load(prefix+name,form["meshArchive"]))),source.game)
        if "tex_c" in images and "weapon_c" not in images:
            images["weapon_c"]=images["tex_c"]
        for key in ("skin","body1","special_02","special_03"):
            if key+"_c" not in images and "body_c" in images:
                images[key+"_c"]=images.get("parts_c",images["body_c"])
        form["textures"]={k:list(v.size) for k,v in images.items()}
        if collect:collect(kind,portrait,images)
    return dict(format=1,app=source.app,game=source.game,sources=records,**person)


def unity_players(source,preview=False):
    import game_maker as gm
    import riders as ri
    riders=source.game==7
    database=ri.DATABASE if riders else gm.DATABASE
    db,=[r for k,r in source.open(database).container.items()
         if k==source.container_key(database) and r.type.name=="MonoBehaviour"]
    for row in db.read_typetree()["datas_"]:
        specs={}
        for slot,prefix in [("normal","base"),("hdd","trans")]:
            if riders and slot=="hdd":continue
            code=row[prefix+"_model_num_"]
            color=row[prefix+"_color_num_"]
            icon=row[prefix+"_icon_key_name_"]
            basename=f"C{code:04}"
            path=f"Model/Chara/{basename}/Prefab/{basename}_{color:03}.prefab"
            mesh=next((base+path for base in (gm.HIGH,ri.HIGH) if base+path in source.ids),None)
            portrait=(ri.HIGH+"Interface/Icon/Textures/CharaUpShot/IconUS_" if riders else gm.ICONS)+icon+".png"
            if mesh is None or portrait not in source.ids:raise ValueError(path+" · "+portrait)
            specs[slot]=dict(modelId=code,textureSet=color,portrait=portrait,mesh=mesh,
                itemId=row["equip_costume_" if slot=="normal" else "trans_parts_attach_"])
        name=row["map_icon_key_name_"].removeprefix("icon_map_") if riders else row["base_icon_key_name_"]
        yield dict(format=1,app=source.app,game=source.game,playerId=row["id_"],
                   player="Neptune" if name=="Nepu" else name,forms=specs,database=database,
                   databasePathId=db.path_id,catalogSha256=source.digest,sources=[],
                   **({"defaults":dict(costume=row["equip_costume_"],weapon=row["equip_weapon_"])} if preview else {}))


def unity_profile(source,person,pictures=True):
    profile,=[row for row in unity_players(source) if row["playerId"]==int(person)]
    portraits={}
    if pictures:
        for slot,spec in profile["forms"].items():
            addr=spec["portrait"]
            obj,=[r for n,r in source.open(addr).container.items()
                    if n==source.container_key(addr) and r.type.name=="Texture2D"]
            pic=obj.read().image.convert("RGBA")
            bounds=pic.getchannel("A").getbbox()
            if not bounds:raise ValueError(addr)
            portraits[slot]=pic.crop(bounds)
    return profile,portraits


def cat_players(source):
    from megatag import character_table
    mega=source.game==9
    table="Fnames/CharaP.fnm"
    raw=source.read(table)
    catalog=character_table(raw) if mega else {}
    names=("Neptune","Noire","Blanc","Vert","Nepgear","Uni","Rom","Ram","Dengekiko","Famitsu",
           "Plutia","Peashy","Uzume","Tamsoft")
    for idx,name in enumerate(names[:14 if mega else 10]):
        forms={}
        for slot,prefix in (("normal","n"),("hdd","g")):
            code=f"{prefix}{idx:02}"
            if mega:
                def path(group):
                    match=[rel for k,c,rel in catalog if k==group and c==code and (source.root/rel).is_file()]
                    if not match:raise ValueError(code+" "+group)
                    if group=="CHARACOS" and slot=="normal":
                        return next((rel for rel in match if rel.endswith("Cos02_00.cat")),match[0])
                    return match[0]
                body=path("CHARACOS")
                spec=dict(mesh=body,head=path("CHARA"),portrait="ui/comtex.cat",
                          portraitSlot=(19 if slot=="hdd" else 5)+idx)
                if slot=="hdd":spec["processor"]=path("PPARTS")
            else:
                body=f"cos/{code}c00.cat"
                spec=dict(mesh=body,head=f"chara/{code}h00.cat",portrait=f"ui/action/act_face_{code}.gxt")
                for field in ("mesh","head"):
                    pos=raw.find(spec[field].encode()+b"\0")
                    if pos<128 or raw[pos-128:pos-125]!=code.encode():raise ValueError(code+" CharaP")
            spec.update(itemId=Path(body).stem,modelId=code)
            forms[slot]=spec
        yield dict(format=1,app=source.app,game=source.game,playerId=idx,player=name,
                   database=table,forms=forms,sources=[])


def cat_profile(source,person,pictures=True):
    import io
    from action_u import directory,dds
    profile,=[row for row in cat_players(source) if row["playerId"]==int(person)]
    portraits={}
    if pictures:
        for slot,spec in profile["forms"].items():
            data=source.read(spec["portrait"])
            if source.game==9:
                (at,size),=[(at,size) for k,i,at,size in directory(io.BytesIO(data),len(data)) if (k,i)==(1,0)]
                image=dds(data[at:at+size],spec["portraitSlot"])
            else:
                image=dds(data,0).crop((0,160,300,512))
            bounds=image.getchannel("A").getbbox()
            if not bounds:raise ValueError(spec["portrait"])
            portraits[slot]=image.crop(bounds)
    return profile,portraits


def ninja_players(source):
    from ninja_wars import ADF,LINK,catalog,connection
    import hashlib
    with source.path(LINK).open("rb") as f:
        raw=f.read(4+34*12+6148)
        f.seek(0)
        source.sources[LINK]=dict(archive=LINK,bytes=source.path(LINK).stat().st_size,
                                   sha256=hashlib.file_digest(f,"sha256").hexdigest())
    entries=catalog(source.read(ADF))
    for idx,name in enumerate(("Purple Heart","Black Heart","White Heart","Green Heart",
                               "Asuka","Homura","Yumi","Miyabi","Yuuki","Goh")):
        rows=connection(raw,idx)
        code=f"pl{idx:03}"
        spec=dict(modelId=code,itemId=rows["mesh"]["stem"],records=rows,
                  facial=f"mot/facial/{code}_face.tmo2",portrait=f"ui/en/swap/action_default_face{idx:02}.cat")
        for key,row in rows.items():
            for field,path in [(key,"mdl/tmd/"+row["stem"]+".tmd2"),(key+"Tex","mdl/tex/"+row["stem"]+".lds")]:
                spec[field]=path
                row[field]=entries[path][0]
        yield dict(format=1,app=source.app,game=source.game,database=LINK,playerId=idx,player=name,
                   forms={"hdd" if idx<4 else "normal":spec},sources=[],portraits={},
                   normalModel="SvS #1" if idx<4 else code)


def ninja_profile(source,person,pictures=True):
    import io
    from action_u import directory,dds
    profile,=[row for row in ninja_players(source) if row["playerId"]==int(person)]
    portraits={}
    if pictures:
        for slot,spec in profile["forms"].items():
            data=source.read(spec["portrait"])
            (at,size),=[(at,size) for k,i,at,size in directory(io.BytesIO(data),len(data),ninja=True) if (k,i)==(6,1)]
            image=dds(data[at:at+size],0)
            bounds=image.getchannel("A").getbbox()
            if not bounds:raise ValueError(spec["portrait"])
            portraits[slot]=image.crop(bounds)
            profile["portraits"][slot]=dict(archive=spec["portrait"],offset=at,length=size,rect=list(bounds))
    return profile,portraits


def sd_players(source):
    from noire import DB,ACCESSORIES
    import re
    db=source.read(DB)
    if db[:4]!=b"STSC":raise ValueError(DB)
    for match in re.finditer(rb"([A-Za-z0-9 .'-]+)\x00Character/c([0-9]{3})a\x00",db):
        name=match[1].decode("ascii").strip()
        pid=int(match[2])
        if not name or not (1<=pid<=4 or 11<=pid<=30):continue
        forms={}
        for slot in (("normal","hdd") if pid<=4 else ("normal",)):
            code=pid+5 if slot=="hdd" else pid
            prefix=f"Model/Proc/PROC{code:02}A_"
            path=prefix+"C.pck" if slot=="hdd" else f"Model/Character/c{code:03}a.pck"
            offset=db.index(path[6:-4].encode()+b"\0")
            gear={}
            if slot=="hdd":
                for key in ACCESSORIES:
                    archive=prefix+key+".pck"
                    if (source.root/archive).is_file():
                        gear[key]=dict(archive=archive,offset=db.index((prefix[6:]+key[0]).encode()+b"\0"))
            forms[slot]=dict(mesh=path,modelId=code,itemId=Path(path).stem,equipment=gear,linkOffset=offset,
                             portrait=f"Data/Battle/Char/char{code:02}.tex")
        yield dict(format=1,app=source.app,game=source.game,database=DB,playerId=pid,player=name,forms=forms)


def sd_profile(source,person,pictures=True):
    from noire import texture
    profile,=[row for row in sd_players(source) if row["playerId"]==int(person)]
    return profile,{k:texture(source.read(v["portrait"])) for k,v in profile["forms"].items()} if pictures else {}


def selected_profile(source,person,pictures=True):
    if source.game>=13:return source.person_profile(person,pictures)
    if source.game==12:
        from virtual_stars import person_profile
        return person_profile(source,person,pictures)
    reader={6:unity_profile,7:unity_profile,8:cat_profile,9:cat_profile,10:ninja_profile,11:sd_profile}[source.game]
    return reader(source,person,pictures)


def display(name):
    from editor_text import tr
    local={"Neptune":"Нептун","NeptuneA":"Взрослая Нептун","Noire":"Ноар","Blanc":"Блан","Vert":"Верт","Nepgear":"Непгир",
           "Uni":"Юни","Ram":"Рам","Rom":"Ром","Compa":"Компа","Plutia":"Плутия","Uzume":"Узумэ"}
    return tr(local.get(name,name),name)


def roster(root,cli,game):
    if 1<=game<=5:
        source=Install(cli,root)
        if source.game!=game:raise ValueError("Steam AppID")
        from donor_costume_motion import directory,outfit_clips,pc_paths
        clips=pc_paths(source)
        people=resolve(source)
        for p in people:
            outfit_clips(p["gear"]["costume"],p["forms"]["normal"]["mesh"],clips)
        return [dict(id=str(p["playerId"]),name=display(p["player"]),forms={k:f["mesh"] for k,f in p["forms"].items()},
                     gear=p["gear"],clips={k:sorted(clips.get(directory(f["mesh"]),{})) for k,f in p["forms"].items()})
                for p in people]
    if game in (6,7):
        from game_maker import GameMaker
        from riders import Riders
        source=(Riders if game==7 else GameMaker)(root)
        from motion_catalog import choices
        rows=choices(source,[dict(id=str(p["playerId"]),name=display(p["player"]),forms={k:f["mesh"] for k,f in p["forms"].items()})
                for p in unity_players(source)])
        from game_maker_gear import choices as wardrobe
        return wardrobe(source,rows)
    if game in (8,9):
        from action_u import ActionU
        from megatag import MegaTag
        source=(ActionU if game==8 else MegaTag)(root)
        from motion_catalog import choices
        return choices(source,[dict(id=str(p["playerId"]),name=display(p["player"]),forms={k:f["mesh"] for k,f in p["forms"].items()})
                for p in cat_players(source)])
    if game==10:
        from ninja_wars import NinjaWars
        from motion_catalog import choices
        source=NinjaWars(root)
        return choices(source,[dict(id=str(p["playerId"]),name=display(p["player"]),forms={k:f["mesh"] for k,f in p["forms"].items()})
                for p in ninja_players(source)])
    if game==11:
        from noire import Noire
        from motion_catalog import choices
        source=Noire(root)
        return choices(source,[dict(id=str(p["playerId"]),name=display(p["player"]),forms={k:f["mesh"] for k,f in p["forms"].items()})
                for p in sd_players(source)])
    if game==12:
        from virtual_stars import VirtualStars,characters
        from motion_catalog import choices
        source=VirtualStars(root,cli)
        return choices(source,[dict(id=str(p["playerId"]),name=display(p["player"]),forms={k:f["mesh"] for k,f in p["forms"].items()})
                for p in characters(source)])
    if game>=13:
        from rebirth_build import open_donor
        source=open_donor(dict(game=game,folder=root),cli.parent)
        from motion_catalog import choices
        return choices(source,[dict(id=str(p["playerId"]),name=display(p["player"]),forms={k:f["mesh"] for k,f in p["forms"].items()})
                for p in source.characters()])
    raise ValueError(str(game))


if __name__=="__main__":
    print(json.dumps(roster(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]))))

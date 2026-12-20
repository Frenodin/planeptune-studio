"""Game-backed playable hero projects. The character package contains data only."""
import base64
import hero_assets
import hero_media
import json
import re
from pathlib import Path
from zipfile import ZipFile

from editor_text import tr
from stand import BUILD, MANAGER, MOD, PROJECTS, export_folder
from catalog import game_assets, sha

RUNTIME="local.svs.studio.heroes"
VERSION="1.17.1"


def manual_version(value):
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}", value):
        raise ValueError(tr("Укажите версию пакета, например 1.0.2, или оставьте поле пустым.",
                            "Enter a package version such as 1.0.2 or leave this field empty."))
    return value


def hero_version(draft, required, assets):
    """Derive a stable local version when no release number is assigned in the wizard."""
    override = manual_version(draft.get("packageVersion"))
    if override is not None:
        return override
    from hashlib import sha256
    # Keep both components within the six-digit limit of the Studio version fields.
    # Only exported content matters. No paths, timestamps or project history enter the ID.
    identity = [BUILD, required, [(name, sha256(body).hexdigest()) for name, body in assets.items()]]
    value = int.from_bytes(sha256(json.dumps(identity,separators=(",",":")).encode()).digest()[:8], "big")
    return f"1.{1 + value // 1000000 % 999999}.{value % 1000000}"


def next_mode(config,forms):
    limits={"duration":(1,300),"recharge":(1,600),"attack":(100,300),"defense":(100,300)}
    if "nextRig" not in forms or "hddRig" not in forms:
        raise ValueError(tr("Для боевой формы NEXT нужны модели HDD и NEXT.","Battle NEXT requires HDD and NEXT models."))
    if (type(config)!=dict or set(config)!=set(limits) or
        any(type(config[k])!=int or not lo<=config[k]<=hi for k,(lo,hi) in limits.items())):
        raise ValueError(tr("NEXT · действие 1–300 с, перезарядка 1–600 с, атака и защита 100–300%.",
                            "NEXT · duration 1–300 s, recharge 1–600 s, attack and defense 100–300%."))
    return dict(config)


def definition(a, draft):
    if not isinstance(draft,dict) or draft.get("format")!=1 or draft.get("build")!=BUILD:
        raise ValueError(tr("Неизвестный формат героя.","Unknown hero format."))
    number=draft.get("id")
    if type(number) is not int or not 15<=number<=99:
        raise ValueError(tr("ID 1–14 заняты или зарезервированы. Выберите от 15 до 99.","IDs 1–14 are reserved. Choose 15 to 99."))
    prototype=draft.get("prototype")
    heroes={r["id_"]:r for r in a.rows("DbCharaPlayer")[1]}
    if type(prototype) is not int or prototype not in heroes:
        raise ValueError(tr("Выберите прототип.","Choose a prototype."))
    src=heroes[prototype]
    if src["base_model_num_"]==src["trans_model_num_"]:
        raise ValueError(tr("Нужен прототип с отдельной HDD-моделью.","Choose a prototype with an HDD model."))
    if number in heroes or any(r["id_"]==number for r in a.rows("DbCharaEnemy")[1]):
        raise ValueError("ID #"+str(number))
    def title(field,limit):
        s=draft.get(field)
        if not isinstance(s,str) or not 1<=len(s.strip())<=limit or any(ord(c)<32 for c in s):
            raise ValueError(tr("Проверьте имя и описание.","Check name and description."))
        return s.strip()
    def color(field):
        s=draft.get(field)
        if not isinstance(s,str) or not re.fullmatch("#?[0-9a-fA-F]{6}",s):
            raise ValueError(tr("Цвет должен быть в формате #RRGGBB.","Use #RRGGBB colors."))
        return s.lstrip("#").upper()
    rows=a.rows("DbUnlock")[1]
    ids=[r["id_"] for r in rows if r["key_chara_id_"]==prototype]
    base=74000000+number*10000
    if not ids or len(ids)!=len(set(ids)) or max(ids)>=10000 or set(base+i for i in ids).intersection(r["id_"] for r in rows):
        raise ValueError("DbUnlock")
    if type(draft.get("decorateModel")) is not bool:
        raise ValueError("decorateModel")
    label=7300000+number*2
    hero=dict(id=number,prototype=prototype,sort=number,name=title("name",48),description=title("description",240),
              nameId=label,descriptionId=label+1,firstUnlock=base,prototypeUnlocks=ids,decorateModel=draft["decorateModel"],
              crystal=color("crystal"),metal=color("metal"))
    if draft.get("progression") is not None:
        from hero_progression import validate
        allowed=validate(a,prototype,draft["progression"])
        hero["prototypeUnlocks"]=[r["id_"] for r in rows if r["key_chara_id_"]==prototype and
                                  (r["type_"]!=0 or r["id_"] in allowed)]
        hero["progression"]=draft["progression"]
    if draft.get("combat") is not None:
        from hero_combat import resolve
        hero["combat"]=resolve(a,hero,draft["combat"])
    if draft.get("tactics") is not None:
        from hero_combat import tactics
        hero["tactics"]=tactics(a,draft["tactics"])
    for field,limits in (
        ("growth",dict(start=99,early=1000,middle=1000,late=1000)),
        ("resources",dict(ap=999,cap=999,tactical=100000,recovery=10000,exe=1000000,gain=1000,drain=1000))
    ):
        obj=draft.get(field)
        if obj is None:continue
        if not isinstance(obj,dict) or set(obj)!=set(limits) or any(type(obj[k])!=int or not 1<=obj[k]<=limit for k,limit in limits.items()):
            raise ValueError(tr("Проверьте параметры героя","Check hero settings")+" · "+field)
        if field=="resources" and (obj["ap"]>obj["cap"] or obj["exe"]<100):
            raise ValueError("AP / EXE")
        hero[field]=obj
    return src,hero


def export_hero(a, draft, bin_dir, destination,store,forms,media):
    from editor import cli,package,json_bytes
    import incremental
    manual_version(draft.get("packageVersion"))
    def stamp(path):
        st=path.stat()
        return (st.st_ino,st.st_size,st.st_mtime_ns)
    previous={p:stamp(p) for p in destination.glob("*.svsmod") if p.is_file()}
    src,hero=definition(a,draft)
    generated={}
    forms={slot:dict(ref) for slot,ref in forms.items()}
    for ref in forms.values():
        if ref.get("shape") or ref.get("colors") or ref.get("joints") or ref.get("painted"):
            payload,_=hero_assets.derived(store,ref)
            ref.pop("shape",None)
            ref.pop("joints",None)
            ref.pop("painted",None)
            ref.pop("colors",None)
            ref["sha"]=hero_assets.digest(payload)
            generated[ref["sha"]]=payload
    hero.update(forms)
    if draft.get("formRoutes"):hero["formRoutes"]=draft["formRoutes"]
    if draft.get("nextMode") is not None:hero["nextMode"]=next_mode(draft["nextMode"],forms)
    number=hero["id"]
    root=f"StudioHeroes/Resources/hero{number}"
    normal=base64.b64decode(a.portrait(src,512))
    hdd=base64.b64decode(a.portrait(dict(src,base_icon_key_name_=src["trans_icon_key_name_"]),512))
    normal=media.get("normal",normal)
    hdd=media.get("hdd",hdd)
    assets={root+"-normal.png":normal,root+"-hdd.png":hdd,root+"-card.png":media.get("card",normal)}
    if "nextRig" in forms and "next" in media:assets[root+"-next.png"]=media["next"]
    for suffix in ("card","damage","dead"):
        if suffix in media or "hdd-"+suffix in media:
            assets[root+"-"+suffix+".png"]=media.get(suffix,normal)
            assets[root+"-hdd-"+suffix+".png"]=media.get("hdd-"+suffix,hdd)
    for slot,rig in forms.items():
        for action in rig.get("moves",[]):
            if "motion" in action:
                import donor_motion
                key=action["motion"]
                name=root+"-move-"+key+".svsanim"
                if name not in assets:assets[name]=donor_motion.read(store,key)
        if rig.get("motion"):
            import donor_motion
            import hero_timeline
            clip=hero_timeline.bake(donor_motion.read(store,rig["motion"]),rig.pop("timeline",None))
            rig["motion"]=hero_assets.digest(clip)
            assets[root+"-"+slot+".svsanim"]=clip
    hero["voices"]=[]
    for slot,data in media.items():
        if slot.startswith("voice-"):
            _,form,category=slot.split("-")
            voice=dict(hdd=form=="1",category=int(category))
            if slot in draft.get("lipSync",{}):voice["cues"]=draft["lipSync"][slot]["cues"]
            hero["voices"].append(voice)
            assets[root+"-"+slot+".wav"]=data
    assets[root+".json"]=json_bytes(hero)
    dependencies=[incremental.publish_sdk(MOD,destination,identifier)
                  for identifier in ("local.svs.extender","local.svs.heroes")]
    runtime=package(destination,RUNTIME,VERSION,[("local.svs.heroes",">=1.2.0 <2.0.0")],
        {"StudioHeroes/StudioHeroes.dll":(bin_dir/"Editor/StudioHeroes.dll").read_bytes()})
    dependencies.append(runtime)
    required=[(RUNTIME,f">={VERSION} <2.0.0")]
    resources={v["sha"] for v in forms.values()}
    resources.update(v["attack"]["sha"] for v in forms.values() if "sha" in v.get("attack",{}))
    resources.update(move["fx"]["sha"] for v in forms.values() for move in v.get("moves",[]) if "sha" in move.get("fx",{}))
    for key in sorted(resources):
        name="local.svs.studio.rig."+key[:32]
        data=generated.get(key) or hero_assets.asset_path(store,key).read_bytes()
        if hero_assets.digest(data)!=key:raise ValueError("SHA-256")
        dependencies.append(package(destination,name,"1.0.0",[],{f"StudioHeroes/Resources/{key}.bundle":data}))
        required.append((name,">=1.0.0 <2.0.0"))
    assets=dict(sorted(assets.items()))
    version=hero_version(draft,required,assets)
    archive=package(destination,f"local.svs.studio.hero.{number}",version,required,assets)
    cli(bin_dir,"verify",*dependencies,archive)
    with ZipFile(archive) as z:
        if any(z.read("payload/BepInEx/plugins/"+k)!=v for k,v in assets.items()):
            raise ValueError("Hero archive")
    files=dependencies+[archive]
    return dict(archive=str(archive),packageVersion=version,size=archive.stat().st_size,files=[str(p) for p in files],
                totalBytes=sum(p.stat().st_size for p in files),packageCount=len(files),
                reused=sum(previous.get(p)==stamp(p) for p in files))


def command(verb,game,bin_dir,request,projects=PROJECTS,output=None):
    from editor import atomic,json_bytes
    store=projects/"Heroes"
    if verb=="hero-rebirth":
        from rebirth_build import import_project
        return import_project(game,bin_dir,request,projects)
    if verb=="hero-media":return hero_media.add(store,request)
    if verb=="hero-import":
        if "blender" in request:
            import blender_hero
            return blender_hero.command(game,store,request)
        return hero_assets.import_bundle(store,request)
    if verb=="hero-preview":
        if "prototype" not in request:return hero_assets.preview(store,request)
        from model_preview import assembled
        with game_assets(game) as a:
            hero=request["prototype"]
            if type(hero)!=int or not 1<=hero<=8 or request.get("form") not in ("normal","hdd"):
                raise ValueError("Prototype")
            row=next(r for r in a.rows("DbCharaPlayer")[1] if r["id_"]==hero)
            prefix="trans" if request["form"]=="hdd" else "base"
            key="C%04d_%03d"%(row[prefix+"_model_num_"],row[prefix+"_color_num_"])
            source,=[m for m in a.character_prefabs[key] if "/Language/" not in m["asset"]]
            return assembled(a,source["asset"],[])
    def path(n):
        return store/f"{n}.svshero.json"
    if verb=="hero-list":
        entries=[]
        for n in range(15,100):
            source=path(n)
            if source.is_file():
                record=json.loads(source.read_text("utf-8-sig"))
                if record.get("id")!=n or record.get("format")!=1 or record.get("build")!=BUILD:
                    raise ValueError(str(source))
                entries.append(dict(record,revision=sha(source)))
        from hero_combat import attacks
        with game_assets(game) as a:
            moves=list(attacks(a))
            experience={str(i):[r["exp_"] for r in a.rows(f"DbCharaLevelUp_{i:05}")[1]] for i in range(1,9)}
        return dict(entries=entries,experience=experience,attacks=moves,categories=hero_media.CATEGORIES,mediaFolder=str(store/"Assets"))
    version=manual_version(request.get("packageVersion"))
    with game_assets(game) as a:
        src,hero=definition(a,request)
        target=path(hero["id"])
        previous=request.get("revision") or ""
        if (sha(target) if target.exists() else "")!=previous:
            raise ValueError(tr("ID занят или проект изменился. Откройте мастер заново.","ID in use or project modified. Reopen the wizard."))
        draft=dict(format=1,build=BUILD,**{k:hero[k] for k in ("id","prototype","name","description","decorateModel","crystal","metal")})
        if version is not None:draft["packageVersion"]=version
        for key in ("growth","resources"):
            if key in hero:draft[key]=hero[key]
        if "progression" in hero:draft["progression"]=hero["progression"]
        if "tactics" in hero:draft["tactics"]=hero["tactics"]
        if "combat" in hero:draft["combat"]=request["combat"]
        forms,reports=hero_assets.validate_forms(store,request)
        import hero_moves
        hero_moves.verify(store,a,request,forms,reports)
        draft.update({k:v for k,v in forms.items() if not k.startswith("extraRig")},rigs=list(reports.values()),media=request.get("media") or {})
        if request.get("nextMode") is not None:draft["nextMode"]=next_mode(request["nextMode"],forms)
        if request.get("fitting"):
            from cross_fitting import recipe
            draft["fitting"]=recipe(request["fitting"],forms)
        extras=[v for k,v in forms.items() if k.startswith("extraRig")]
        if extras:draft["extraRigs"]=extras
        if request.get("formRoutes"):draft["formRoutes"]=request["formRoutes"]
        media=hero_media.read(store,draft["media"])
        tracks=hero_media.lip_sync(request.get("lipSync"),media)
        if tracks:draft["lipSync"]=tracks
        data=json_bytes(draft)
        revision=hero_assets.digest(data)
        result=dict(path=str(target),revision=revision,unlocks=len(hero["prototypeUnlocks"]),
                    normal=src["base_model_num_"],hdd=src["trans_model_num_"])
        if verb=="hero-export":
            root=output or export_folder(store/"Экспорт","Heroes")
            result.update(export_hero(a,draft,bin_dir,root/f"{hero['id']}-{revision[:12]}",store,forms,media))
        if target.exists():
            if target.read_bytes()!=data:atomic(target,data)
        else:
            store.mkdir(parents=True,exist_ok=True)
            with target.open("xb") as f:f.write(data)
        return result

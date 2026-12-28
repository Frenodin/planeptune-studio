"""Convert only the selected outfit and HDD. Share identical visual payloads."""
import io
import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from stand import MOD,SOURCE
from catalog import game_assets
from rebirth import Install
from rebirth_hero import neptune
from rebirth_ism import parse
from rebirth_rig import convert,prototype
from hero_assets import inspect_bundle

TOOLS=Path(__file__).parent/"Rebirth"
def unity_editor():
    custom=os.environ.get("PLANEPTUNE_UNITY_2021")
    if custom:
        return Path(custom)
    hub=Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Unity/Hub/Editor/2021.2.5f1/Editor/Unity.exe"
    local=MOD.parent/"Мод SVS/build/Unity-2021.2.5f1/Editor/Unity.exe"
    return local if local.is_file() and not (MOD/"Planeptune.portable").is_file() else hub


UNITY=unity_editor()


def serialize(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":")).encode()


def png(image):
    buf=io.BytesIO()
    image.save(buf,"PNG")
    return buf.getvalue()


def prepare(source,assets,folder,person=None,options=None,bin_dir=None,*,inspect_rig=False,draft=None,track_report=None):
    mapping=(options or {}).get("boneMap")
    if inspect_rig or mapping is not None:
        if source.game not in (1,2,3,4,5,8,9,10,14,15,16,17,21):
            raise ValueError("Unsupported skeleton")
        from rebirth_rig import layout
    images={}
    portraits={}
    def collect(kind,picture,textures):
        images[kind]=textures
        portraits[kind]=picture
    if person is not None and source.game<=5:
        from donor_people import resolve
        profile=resolve(source,int(person),collect,options)
        if options and options.get("slot") not in profile["forms"]:raise ValueError("Form")
    elif 6 <= source.game <= 21:
        import game_maker_mesh
        if person is not None:
            from donor_people import selected_profile
            profile,portraits=selected_profile(source,person)
        else:
            profile,portraits=source.profile()
    else:
        profile=neptune(source,collect)
    if (inspect_rig or mapping is not None or options and options.get("motion")) and (options or {}).get("slot") not in profile["forms"]:
        raise ValueError("Motion form")
    if source.game in (6,7):
        import game_maker_gear
        game_maker_gear.select(source,profile,options)
    if source.game==12:
        import virtual_stars_gear
        virtual_stars_gear.select(source,profile,options)
    if source.game in (15,16,17):
        import donor_console_gear
        donor_console_gear.select(source,profile,options)
    if source.game==21 and options:
        import viir_people
        viir_people.select(source,profile,options)
    fit=(options or {}).get("fitting")
    moves={}
    if folder is not None and (options or {}).get("moves"):
        import hero_moves
        moves=hero_moves.plan(assets,draft,options,profile)
        profile["moveTable"]=hero_moves.targets(assets,draft["prototype"],draft.get("progression"))
    if fit:
        from donor_sets import assemble,catalogue
        from cross_fitting import apply,UNITY as unity_sources
        slot=options["slot"]
        if slot not in profile["forms"] or not any(
            x["player"]==str(person) and x["slot"]==slot and x["path"]==options["targetPath"]
            and x["kind"] in ("body","costume") and (x["id"] if x["kind"]=="costume" and
                (source.game<=7 or source.game in (12,15,16,17,21)) else 0)==options.get("costume",0)
            for x in catalogue(source)):
            raise ValueError("Outfit target")
    for kind,form in profile["forms"].items():
        if folder is None and kind!=options["slot"]:continue
        if not inspect_rig:target,animation=prototype(assets,kind!="normal")
        def bind_view(fn,*args):
            if mapping is not None and options["slot"]==kind:view["boneMap"]=mapping
            return fn(view,target,*args)
        use_fit=fit and kind==slot
        if use_fit:
            view,images[kind],_=assemble(source,person,kind,options,options["targetPath"])
            apply(source.game,view,images[kind],fit,bin_dir)
            if source.game in unity_sources:
                game_maker_mesh.preview(view)  # Return to Unity coordinates before binding.
        if 11 <= source.game <= 21:
            if source.game==21:
                from viir_mesh import geometry as read_model,bind
            elif source.game==20:
                from super_rpg import geometry as read_model,bind
            elif source.game==19:
                from unlimited_switch import geometry as read_model,bind
            elif source.game==18:
                from svs_switch import geometry as read_model,bind
            elif source.game==17:
                from reverse_ps5 import geometry as read_model,bind
            elif source.game in (14,15,16):
                from ps3_mesh import geometry as read_model,bind
            elif source.game==13:
                from four_go_mesh import geometry as read_model,bind
            elif source.game==12:
                from virtual_stars_mesh import geometry as read_model,bind
            else:
                from noire_mesh import geometry as read_model,bind
            if not use_fit:view,images[kind]=read_model(source,form)
            if source.game in (15,16,17) and options and options.get("slot")==kind:
                from donor_people import console_face
                if not use_fit and form.get("outfit"):
                    donor_console_gear.equip(source,form,view,images[kind])
                console_face(source,form,options,images[kind])
            if source.game==21 and options and options.get("slot")==kind:
                from viir_face import select as select_face
                select_face(source,form,options,images[kind])
            if inspect_rig:return layout(view)
            spec,geometry,rig=bind_view(bind,form)
            profile["sources"]=list(source.sources.values())
        elif source.game in (8,9,10):
            if source.game==10:
                from ninja_mesh import geometry as read_model
            else:
                from action_u_mesh import geometry as read_model
            if not use_fit:view,images[kind]=read_model(source,form)
            if inspect_rig:return layout(view)
            spec,geometry,rig=bind_view(convert)
            profile["sources"]=list(source.sources.values())
        elif source.game in (6,7):
            if not use_fit:
                view,images[kind]=game_maker_mesh.geometry(source,form)
                if form.get("wearables"):game_maker_gear.equip(source,form,view,images[kind])
            spec,geometry,rig=game_maker_mesh.convert(view,target)
            profile["sources"]=list(source.sources.values())
        else:
            if not use_fit:view=parse(source.read(source.choose(form["mesh"],form.get("meshArchive"))),vii=source.app=="460120")
            if not use_fit and form.get("attachments"):
                from donor_static import equip
                equip(source,profile,form,view,images[kind])
            if inspect_rig:return layout(view)
            spec,geometry,rig=bind_view(convert)
            if options and options.get("slot")==kind and options.get("motion"):
                from donor_motion import sample
                from donor_costume_motion import pc_entry
                entry=pc_entry(source,form,options["motion"])
                raw=source.read(entry)
                if track_report is not None:track_report.append("source|"+entry.name)
                clip=sample(raw,view,target,report=track_report)
                profile["sources"].append(source.provenance(entry,raw))
        if options and options.get("slot")==kind and options.get("motion"):
            from donor_motion import validate
            if source.game>5:
                from motion_catalog import build_motion
                clip=build_motion(source,form,view,target,options["motion"],animation)
                profile["sources"]=list(source.sources.values())
            from donor_motion import with_faces
            if "animated0" in images[kind]:
                faces=[png(images[kind]["animated"+str(i)]) for i in range(6)]
                if "animated9" in images[kind] and clip[:4] in (b"SVM1",b"SVM4"):
                    more=faces+[png(images[kind]["animated"+str(i)]) for i in range(6,10)]
                    candidate=clip
                    if clip[:4]==b"SVM1":
                        count=int.from_bytes(clip[6:8],"little")
                        candidate=b"SVM4"+clip[4:]+bytes(count*12+1)
                    if len(candidate)+sum(len(v)+4 for v in more)<=4<<20:
                        faces=more
                        clip=candidate
                clip=with_faces(clip,faces)
            elif "expression" in images[kind]:
                clip=with_faces(clip,[png(images[kind]["expression"])])
            validate(clip)
            if folder is not None:(folder/(kind+".svsanim")).write_bytes(clip)
        if folder is None:
            return spec,geometry,images[kind],clip
        if kind in moves:
            form["compiled"]=hero_moves.compile_set(source,form,view,target,animation,moves[kind],folder,kind,profile)
        digest=hashlib.sha256(serialize(spec))
        for filename in ["Builder.cs","Rebirth.shader"]:
            digest.update((TOOLS/filename).read_bytes())
        digest.update(geometry)
        textures={}
        for part in spec["parts"]:
            name=part["name"]
            textures[name]=png(images[kind][name+"_c"])
            digest.update(textures[name])
        key="rb_"+digest.hexdigest()[:32]
        form.update(key=key,rig=rig,target=animation["prefab"])
        spec.update(animation,key=key)
        (folder/f"{key}.form.json").write_bytes(serialize(spec))
        (folder/f"{key}.bin").write_bytes(geometry)
        for label,image in textures.items():
            (folder/f"{key}-{label}.png").write_bytes(image)
    return profile,portraits


def build(folder,unity=UNITY):
    if not unity.is_file() or unity.name.casefold()!="unity.exe":
        raise FileNotFoundError("Unity Editor 2021.2.5f1 · Windows x64 · PLANEPTUNE_UNITY_2021 → Unity.exe")
    project=folder/"Unity"
    for path in ["Assets/Editor","ProjectSettings","Packages"]:
        (project/path).mkdir(exist_ok=True,parents=True)
    (project/"ProjectSettings/ProjectVersion.txt").write_text("m_EditorVersion: 2021.2.5f1\n",encoding="utf8")
    (project/"Packages/manifest.json").write_bytes(serialize(dict(dependencies={
        "com.unity.modules."+n:"1.0.0" for n in ("animation","assetbundle","physics","jsonserialize","imageconversion")})))
    shutil.copyfile(TOOLS/"Builder.cs",project/"Assets/Editor/Builder.cs")
    shutil.copyfile(TOOLS/"Rebirth.shader",project/"Assets/Rebirth.shader")
    log=folder/"build.log"
    proc=subprocess.run([unity,"-batchmode","-nographics","-quit","-buildTarget","Win64",
                         "-projectPath",project,"-logFile",log,"-executeMethod","RebirthBuilder.Build"],
                        env=dict(os.environ,PLANEPTUNE_RB_INPUT=str(folder)),timeout=600,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if proc.returncode or not (folder/"Output/Output").is_file():
        last=log.read_text(encoding="utf8",errors="replace") if log.exists() else ""
        errors=[s for s in last.splitlines() if "error CS" in s or "Exception:" in s or "Error:" in s]
        raise ValueError(f"Unity {proc.returncode} "+"\n".join(errors[-6:] or last.splitlines()[-8:]))


def verify(folder,form):
    key=form["key"]
    report=json.loads((folder/f"{key}.qa.json").read_bytes())
    expected=len(form["rig"]["mapping"])
    if not (expected>=52 and report["joints"]==expected and report["vertexMotion"]>.001 and report["maxWeightError"]<.0005
            and max(report[k] for k in ("handError","footError","gripError"))<.01):
        raise ValueError(report)
    bundle=folder/"Output"/f"{key}.bundle"
    _,inspection=inspect_bundle(bundle.read_bytes())
    if len(inspection["models"])!=1 or inspection["models"][0]["address"]!=f"assets/{key}.prefab":
        raise ValueError(inspection)
    form.update(motion=report,bundle=inspection)
    return bundle


def open_donor(request,bin_dir,strict=False):
    if request["game"]==22:
        if strict:
            raise ValueError("Producing Perfection: character transfer unavailable")
        from producing_perfection import ProducingPerfection
        return ProducingPerfection(request["folder"])
    if request["game"]==21:
        from viir import VIIR
        source=VIIR(request["folder"],bin_dir/"svs-mod-manager.exe")
    elif request["game"]==20:
        from super_rpg import SuperRPG
        source=SuperRPG(request["folder"])
    elif request["game"]==19:
        from unlimited_switch import Unlimited
        source=Unlimited(request["folder"])
    elif request["game"]==18:
        from svs_switch import Switch
        source=Switch(request["folder"])
    elif request["game"]==17:
        from reverse_ps5 import Reverse
        source=Reverse(request["folder"],bin_dir/"svs-mod-manager.exe")
    elif request["game"] in (14,15,16):
        from ps3_disc import Disc
        source=Disc(request["folder"],bin_dir/"svs-mod-manager.exe",request["game"])
    elif request["game"]==13:
        from four_go import FourGO
        source=FourGO(request["folder"],bin_dir/"svs-mod-manager.exe")
    elif request["game"]==12:
        from virtual_stars import VirtualStars
        source=VirtualStars(request["folder"],bin_dir/"svs-mod-manager.exe")
    elif request["game"]==11:
        from noire import Noire
        source=Noire(request["folder"])
    elif request["game"]==10:
        from ninja_wars import NinjaWars
        source=NinjaWars(request["folder"])
    elif request["game"]==9:
        from megatag import MegaTag
        source=MegaTag(request["folder"])
    elif request["game"]==8:
        from action_u import ActionU
        source=ActionU(request["folder"])
    elif request["game"]==7:
        from riders import Riders
        source=Riders(request["folder"])
    elif request["game"]==6:
        from game_maker import GameMaker
        source=GameMaker(request["folder"])
    else:
        source=Install(bin_dir/"svs-mod-manager.exe",request["folder"],check_cpk=strict)
    if source.game!=request["game"]:
        raise ValueError("Steam AppID")
    return source


def import_project(game,bin_dir,request,projects):
    """Prepare a draft. Only an explicit save in the wizard publishes the hero."""
    from stand import BUILD
    from editor import atomic
    from hero_editor import definition
    from hero_assets import load_rig,import_bundle
    from hero_media import add
    from editor_text import tr
    source=open_donor(request,bin_dir,True)
    store=projects/"Heroes"
    cache=store/"Rebirth"
    edition={4:"Megadimension VII",5:"Sega Hard Girls",6:"Game Maker REvolution",7:"Riders VS Dogoos",8:"Action Unleashed",9:"MegaTagmension",10:"Ninja Wars",11:"Hyperdevotion Noire",12:"Virtual Stars",13:"4 Goddesses Online",14:"PS3 2010",15:"PS3 mk2",16:"PS3 Victory",17:"ReVerse PS5",18:"SvS Switch",19:"Unlimited Switch",20:"Super Neptunia RPG",21:"Megadimension VIIR"}.get(source.game,f"Re;Birth{source.game}")
    name=tr("Нептун","Neptune")+" · "+edition
    number=next((i for i in [source.game+15,*range(15,100)] if not (store/f"{i}.svshero.json").exists()),None)
    draft=dict(format=1,build=BUILD,prototype=1,id=number,name=name,decorateModel=False,
               metal="C6D9FF",crystal="86EAF7",media={},rigs=[],
               description=tr("Нептун и Пурпурное Сердце","Neptune and Purple Heart")+" · "+edition+(" · NEXT Purple" if source.game==4 else ""))
    if 8 <= source.game <= 21 and source.game!=10:
        draft["name"]=tr("Нептун","Neptune")+" - "+edition
        draft["description"]=tr("Нептун и Пурпурное Сердце","Neptune and Purple Heart")+" - "+edition+(" - NEXT Purple" if source.game==21 else "")
    if source.game==10:
        draft["name"]=tr("Нептун","Neptune")+" - Ninja Wars"
        draft["description"]=tr("Тело Нептун из SvS. Пурпурное Сердце и портреты из Ninja Wars.",
                                "SvS base model. Purple Heart and portraits from Ninja Wars.")
    if source.game==7:
        # The battle font shows U+00B7 as a missing glyph.
        draft["name"]=tr("Нептун","Neptune")+" - "+edition
        draft["description"]=tr("Нептун - Riders VS Dogoos. Обычная форма. HDD из SvS.",
                                "Neptune - Riders VS Dogoos. Normal form. SvS HDD.")
    with tempfile.TemporaryDirectory(prefix="svs-rebirth-") as work:
        folder=Path(work)
        with game_assets(game) as assets:
            definition(assets,draft)
            person=request.get("person")
            if (request.get("options") or {}).get("progression"):
                import hero_progression
                draft["progression"]=hero_progression.build(source,assets,int(person or 1))
                draft["prototype"]=draft["progression"]["owner"]
            profile,portraits=prepare(source,assets,folder,person,request.get("options"),bin_dir,draft=draft)
            if person is not None:
                from donor_people import display
                label=display(profile["player"])
                draft["name"]=(label+" - "+edition)[:48]
                draft["description"]=draft["name"]+" · "+", ".join(profile["forms"])
                if "hdd" not in profile["forms"]:
                    draft["description"]+=tr(" · HDD от прототипа SvS"," · SvS prototype HDD")
                if "normal" not in profile["forms"]:
                    draft["description"]+=tr(" · Обычная форма от прототипа SvS"," · SvS prototype base")
                definition(assets,draft)
        existing={}
        for kind,form in profile["forms"].items():
            key=form["key"]
            receipt=cache/(key+".json")
            if receipt.is_file():
                info=json.loads(receipt.read_bytes())
                _,checked=load_rig(store,info["sha"])
                if checked["models"][0]["address"]!=f"assets/{key}.prefab":
                    raise ValueError("Re;Birth SHA-256")
                existing[kind]=checked
                (folder/(key+".form.json")).unlink()
        if len(existing)!=len(profile['forms']):
            from studio_bundle import build as compile_locally
            compile_locally(folder)
        verified={}
        reports=existing.copy()
        for k,v in profile["forms"].items():
            if k in existing:continue
            key=v["key"]
            stats=json.loads((folder/(key+".qa.json")).read_bytes())
            if stats["bindError"]>.001 or stats["joints"]!=len(v["rig"]["mapping"]) or stats["joints"]<52:
                raise ValueError(stats)
            path=folder/"Output"/(key+".bundle")
            _,description=inspect_bundle(path.read_bytes())
            if description["models"]!=[dict(address=f"assets/{key}.prefab",bones=stats["bones"],skins=1)]:
                raise ValueError(key)
            reports[k]=description
            verified[k]=path
            v.update(motion=stats)
        from import_checks import motion
        from donor_motion import validate
        for k,r in reports.items():
            clip=folder/(k+".svsanim")
            if clip.is_file():motion(r,r["models"][0]["address"],validate(clip.read_bytes())[0],k)
        for kind,form in profile["forms"].items():
            if kind in existing:
                report=existing[kind]
            else:
                report=import_bundle(store,dict(path=verified[kind]))
                atomic(cache/(form["key"]+".json"),serialize(dict(sha=report["sha"],motion=form["motion"])))
            draft[kind+"Rig"]=dict(sha=report["sha"],address=report["models"][0]["address"],scale=form.get("scale",1))
            if form.get("compiled"):
                import hero_moves
                hero_moves.attach(store,source,folder,kind,request["options"]["moves"][kind],form["compiled"],
                    draft[kind+"Rig"],report,profile["moveTable"])
            clip=folder/(kind+".svsanim")
            if clip.is_file():
                import donor_motion
                data=clip.read_bytes()
                sha=hashlib.sha256(data).hexdigest()
                dest=donor_motion.path(store,sha)
                from resource_pool import publish
                publish(dest,data)
                draft[kind+"Rig"]["motion"]=sha
            draft["rigs"].append(report)
        from battle_fx import attach
        attach(store,draft,source,request.get("options"))
        for kind in portraits:
            portrait=folder/(kind+".png")
            portraits[kind].thumbnail((512,512))
            portrait.write_bytes(png(portraits[kind]))
            draft["media"][kind]=add(store,dict(slot=kind,path=portrait))["sha"]
        source_info=dict(app=profile["app"],version=profile.get("version"),playerId=profile.get("playerId"),sources=profile["sources"],forms={
            slot:dict(key=f["key"],target=f["target"],itemId=f["itemId"],modelId=f["modelId"])
            for slot,f in profile["forms"].items()})
        if 11 <= source.game <= 21:
            for k,form in profile["forms"].items():
                source_info["forms"][k].update(entries=form["entries"],portrait=form["portrait"],
                                               scale=form["scale"],linkOffset=form["linkOffset"])
        if source.game==10:
            source_info.update(portraits=profile["portraits"],normalModel=profile["normalModel"])
        opts=request.get("options") or {}
        if opts.get("moves"):
            source_info["moves"]=opts["moves"]
        if opts.get("boneMap") is not None:
            source_info["forms"][opts["slot"]]["boneMap"]=opts["boneMap"]
        if opts.get("fitting"):
            from cross_fitting import recipe
            slot=opts["slot"]
            draft["fitting"]=source_info["fitting"]=recipe(dict(game=source.game,player=str(person),
                path=opts["targetPath"],slot=slot,sha=draft[slot+"Rig"]["sha"],items=opts["fitting"]),draft)
        receipt=cache/(hashlib.sha256(serialize(source_info)).hexdigest()+".source.json")
        if not receipt.exists():
            atomic(receipt,serialize(source_info))
        return draft


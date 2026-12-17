"""Content-addressed, self-contained Windows UnityFS character resources."""
from pathlib import Path
import hashlib
import re
from collections import Counter
from editor_text import tr


def digest(data):
    return hashlib.sha256(data).hexdigest()


def asset_path(store,key):
    if not isinstance(key,str) or not re.fullmatch("[a-f0-9]{64}",key):
        raise ValueError("SHA-256")
    return store/"Assets"/(key+".bundle")


def inspect_bundle(data):
    import model_preview
    import UnityPy
    if not data.startswith(b"UnityFS\0"):
        raise ValueError(tr("Ожидается AssetBundle UnityFS.","Expected UnityFS AssetBundle."))
    env=UnityPy.load(data)
    kinds=Counter(o.type.name for o in env.objects)
    if kinds["MonoBehaviour"] or kinds["MonoScript"] or kinds["AssetBundle"]!=1:
        raise ValueError(tr("Нужен один пакет без скриптов.","Supply a single script-free bundle."))
    class Library:
        def asset(self,path,kind):
            return {},env.container[path]
    library=Library()
    from import_checks import skin_info
    compatibility={}
    models=[]
    for address,ptr in sorted(env.container.items()):
        if not address.endswith(".prefab"):continue
        if not address.startswith("assets/") or ".." in address or "\\" in address:
            raise ValueError(address)
        if not str(ptr.assetsfile.unity_version).startswith("2021.2.") or int(ptr.assetsfile.target_platform)!=19:
            raise ValueError(tr("Нужна Unity 2021.2, Windows x64.","Build for Unity 2021.2, Windows x64."))
        pending=[model_preview.prefab_transform(library,address)]
        names=Counter()
        vertices=triangles=0
        seen=set()
        skins=0
        bones=set()
        while pending:
            node=pending.pop()
            obj=node.m_GameObject.read()
            if node.m_GameObject.path_id in seen:raise ValueError("Transform cycle")
            seen.add(node.m_GameObject.path_id)
            names[obj.m_Name]+=1
            for ref in obj.m_Component:
                if ref.component.type.name!="SkinnedMeshRenderer":continue
                skin=ref.component.read()
                mesh,n,t=skin_info(skin,address)
                vertices+=n
                triangles+=t
                if not skin.m_Bones or len(skin.m_Bones)!=len(mesh.m_BindPose):
                    raise ValueError(address+" · bind pose")
                for bone in skin.m_Bones:
                    if not bone.path_id or bone.file_id:raise ValueError(address+" · bone")
                    bones.add(bone.read().m_GameObject.path_id)
                skins+=1
            pending.extend(child.read() for child in node.m_Children)
        if skins and {"Character1_Hips","Character1_Head"}<=names.keys() and bones<=seen:
            joints=sorted(k for k,v in names.items() if k.startswith("Character1_") and v==1)
            compatibility[address]=dict(vertices=vertices,triangles=triangles,joints=joints)
            models.append(dict(address=address,bones=len(bones),skins=skins))
    if not models:
        raise ValueError(tr("Нет совместимого скелета Character1 с тазом и головой.","No compatible Character1 rig with hips and head."))
    return library,dict(sha=digest(data),models=models,compatibility=compatibility,textures=kinds["Texture2D"],materials=kinds["Material"],
                        clips=kinds["AnimationClip"],size=len(data))


def import_bundle(store,request):
    from editor import atomic
    source=Path(request["path"])
    if not source.is_file() or source.stat().st_size>256*1024**2:
        raise ValueError(tr("Укажите пакет до 256 МБ.","Choose a bundle up to 256 MB."))
    data=source.read_bytes()
    _,report=inspect_bundle(data)
    dest=asset_path(store,report["sha"])
    from resource_pool import publish
    return dict(report,added=publish(dest,data))


def load_rig(store,key):
    data=asset_path(store,key).read_bytes()
    if digest(data)!=key:raise ValueError("SHA-256 · "+key)
    return inspect_bundle(data)


def derived(store,ref):
    import hero_shape
    data=asset_path(store,ref["sha"]).read_bytes()
    if digest(data)!=ref["sha"]:raise ValueError("SHA-256")
    modified=hero_shape.bake(data,ref)
    return modified,inspect_bundle(modified)


def preview(store,request):
    from model_preview import assembled
    if request.get("timelineOnly"):
        import hero_timeline
        return hero_timeline.preview(store,request)
    if request.get("paletteOnly") or request.get("skeletonOnly") or request.get("brushOnly"):
        import hero_shape
        raw=asset_path(store,request["sha"]).read_bytes()
        if digest(raw)!=request["sha"]:raise ValueError("SHA-256")
        return hero_shape.bake(raw,request,request.get("paletteOnly"),"brush" if request.get("brushOnly") else bool(request.get("skeletonOnly")))
    if request.get("shape") or request.get("colors") or request.get("joints") or request.get("painted"):
        _,(library,report)=derived(store,request)
    else:library,report=load_rig(store,request["sha"])
    if request["address"] not in [r["address"] for r in report["models"]]:raise ValueError("Prefab")
    return assembled(library,request["address"],[])


def check_routes(routes,forms,reports):
    if routes is None:return
    labels={-1:"normalRig",0:"hddRig",1:"nextRig"}
    labels.update({i+2:"extraRig"+str(i) for i in range(8)})
    slots={i:k for i,k in labels.items() if k in forms}
    if (not isinstance(routes,list) or not 1<=len(routes)<=8 or
            len(routes)!=sum(i>=2 for i in slots)):
        raise ValueError(tr("Проверьте число дополнительных форм.","Check extra form count."))
    links={1:dict(source=0,back=0)}
    for i,r in enumerate(routes,2):
        if (not isinstance(r,dict) or set(r)!={"source","back"} or
                any(type(v)!=int or v not in slots for v in r.values())):
            raise ValueError(tr("Нет модели для перехода.","Missing transition model.")+f" · {i-1}")
        links[i]=r
    def root(i,edge):
        seen=set()
        while i>0:
            if i in seen:raise ValueError(tr("Цикл форм без выхода","Form cycle without exit")+f" · {edge} · {labels[i]}")
            seen.add(i)
            i=links[i][edge]
        return i
    used=set()
    for i,r in enumerate(routes,2):
        if root(i,"source")!=root(i,"back"):
            raise ValueError(tr("Возврат должен вести к исходному состоянию.","Return must reach the original state.")+f" · {i-1}")
        used.update((i,r["source"],r["back"],root(i,"source")))
    from rebirth_rig import MAP,OPTIONAL
    required={"Character1_"+MAP[k] for k in MAP if k not in OPTIONAL}
    for i in sorted(used):
        ref=forms[slots[i]]
        joints=reports[ref["sha"]]["compatibility"][ref["address"]]["joints"]
        missing=sorted(required-set(joints))
        if missing:
            raise ValueError(slots[i]+tr(" · несовместимый скелет · "," · incompatible skeleton · ")+", ".join(missing))


def validate_forms(store,draft):
    reports={}
    forms={}
    extras=draft.get("extraRigs")
    if extras is None:extras=[]
    if not isinstance(extras,list) or len(extras)>8 or any(not isinstance(ref,dict) for ref in extras):
        raise ValueError(tr("До 8 дополнительных форм.","Up to eight extra forms."))
    for slot,ref in [(k,draft.get(k)) for k in ("normalRig","hddRig","nextRig")]+[("extraRig"+str(i),r) for i,r in enumerate(extras)]:
        if ref is None:continue
        key=ref["sha"]
        if key not in reports:reports[key]=load_rig(store,key)[1]
        if ref.get("address") not in [m["address"] for m in reports[key]["models"]]:raise ValueError("Prefab")
        scale=ref.get("scale",1)
        if type(scale) not in (int,float) or not .1<=scale<=4:
            raise ValueError(tr("Масштаб от 10 до 400%.","Scale must be 10–400%."))
        forms[slot]=dict(sha=key,address=ref["address"],scale=float(scale))
        if ref.get("painted"):
            import hero_skeleton
            forms[slot]["painted"]=hero_skeleton.paint(ref["painted"])
        if ref.get("joints"):
            import hero_skeleton
            joints=hero_skeleton.validate(ref["joints"])
            if joints:forms[slot]["joints"]=joints
        if ref.get("colors") or ref.get("shape") or forms[slot].get("joints") or forms[slot].get("painted"):
            import hero_shape
            shape=hero_shape.validate(ref.get("shape"))
            colors=hero_shape.colors(ref.get("colors"))
            if shape:forms[slot]["shape"]=shape
            if colors:forms[slot]["colors"]=colors
            if colors or shape or forms[slot].get("joints") or forms[slot].get("painted"):derived(store,forms[slot])
        if ref.get("physics") is not None:
            physics=ref["physics"]
            if type(physics)!=dict or set(physics)-{"hair","cloth","trim"} or any(type(v)!=int or not 0<=v<=100 for v in physics.values()):
                raise ValueError("Physics 0–100")
            if any(physics.values()):forms[slot]["physics"]=physics
        if ref.get("motion"):
            import donor_motion
            from import_checks import motion
            names,q,dt=donor_motion.read(store,ref["motion"],details=True)
            motion(reports[key],ref["address"],names,slot)
            forms[slot]["motion"]=ref["motion"]
        if ref.get("timeline") is not None:
            import hero_timeline
            if "motion" not in forms[slot]:raise ValueError("Timeline")
            forms[slot]["timeline"]=hero_timeline.settings(names,len(q),dt,ref["timeline"])
        if ref.get("attack") is not None:
            if "motion" not in forms[slot]:raise ValueError("Battle motion")
            import battle_fx
            forms[slot]["attack"]=battle_fx.validate(store,ref["attack"])
    if extras and draft.get("formRoutes") is None and "hddRig" not in forms:
        raise ValueError(tr("Для дополнительных форм нужна HDD.","Extra forms require HDD."))
    if "nextRig" in forms and "hddRig" not in forms:
        raise ValueError(tr("Для NEXT нужна модель HDD.","NEXT requires an HDD model."))
    check_routes(draft.get("formRoutes"),forms,reports)
    return forms,reports


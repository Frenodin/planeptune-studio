"""Sample a local Humanoid clip against the installed SvS avatar, entirely offline."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from donor_motion import validate
from rebirth_rig import MAP
from stand import MANAGER,MOD,PORTABLE,TOOLS
import sys
sys.path.insert(0,str(TOOLS))
import UnityPy
import numpy as np


def clip_files(source,mesh,record=False):
    if source.game==18:
        yield source.open(mesh)
        return
    if source.game==19:
        k=mesh.split("__qual_")[0]+"_anim_base__qual_high_assets_all.bundle"
        if k not in source.files:return
        p=source.files[k]
        if p.stat().st_size>256*1024**2:raise ValueError("Clip bundle")
        if record:source.record(k)
        yield UnityPy.load(str(p))
        return
    prefix=mesh.split("/Prefab/")[0].split("/Model/Chara/")[-1]
    matches=[k for k in source.ids if "/HIGH/Model/Chara/"+prefix+"/Animation/" in k and
             k.lower().endswith(("_base.controller","_base.overridecontroller"))]
    for key in sorted(matches,reverse=True):
        if record:yield source.open(key)
        else:
            for index in source.links[source.ids[key]]:
                p=source.path(source.packs[index])
                if p.name.startswith("chara_") and "_deps" not in p.name:
                    yield UnityPy.load(str(p))


def clips(source,mesh,record=False):
    result={}
    for env in clip_files(source,mesh,record):
        for obj in env.objects:
            if obj.type.name!="AnimationClip":continue
            name=obj.peek_name()
            if name and len(name)<=160 and name[:5].isdigit():
                result.setdefault(name,obj)
    return result


def choices(source,rows):
    if source.game==18:
        source.preload([mesh for r in rows for mesh in r["forms"].values()])
    from battle_fx import catalog
    effects=sorted(catalog(source))
    for row in rows:
        if effects:row["effects"]=effects
        options={slot:sorted(clips(source,mesh)) for slot,mesh in row["forms"].items()}
        if any(options.values()):row["clips"]=options
    return rows


def bake(obj,animation):
    # Load only the SvS prototype in the player. Replace one clip in a temporary
    # local copy so no donor scripts, events or object references are evaluated.
    data=obj.read_typetree()
    data["m_Events"]=[]
    data["m_Name"]="Planeptune.Sample"
    if data["m_PPtrCurves"] or data["m_ClipBindingConstant"]["pptrCurveMapping"]:
        raise ValueError("Unsupported animation references")
    request=dict(animation,bakeClip=data["m_Name"],joints=["Character1_"+v for v in MAP.values()])
    original=request["controllerBundle"]
    env=UnityPy.load(original)
    controller=next(o.read_typetree() for o in env.objects if o.type.name=="AnimatorController")
    ids={p["m_PathID"] for p in controller["m_AnimationClips"] if not p["m_FileID"]}
    slot=next(o for o in env.objects if o.path_id in ids and o.type.name=="AnimationClip")
    slot.save_typetree(data)
    player=(MOD if PORTABLE else MANAGER/"gui/bin")/"AnimationPlayer/StudioAnimation.exe"
    with tempfile.TemporaryDirectory(prefix="studio-sample-") as work:
        root=Path(work)
        path=root/"avatar.bundle"
        path.write_bytes(env.file.save(packer="lz4"))
        request["bundles"]=[str(path) if k==original else k for k in request["bundles"]]
        for k in ("controllerBundle","prefabBundle"):
            if request[k]==original:request[k]=str(path)
        spec=root/"request.json"
        spec.write_text(json.dumps(request),"utf8")
        log=root/"sampler.log"
        result=subprocess.run([player,"-batchmode","-nographics","-logFile",log],cwd=player.parent,
            env=dict(os.environ,PLANEPTUNE_BAKE_REQUEST=str(spec)),timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
        output=root/"request.json.svsanim"
        if result.returncode or not output.is_file():
            errors=log.read_text("utf8",errors="replace") if log.is_file() else ""
            detail=[line for line in errors.splitlines() if "Exception" in line or "error" in line.lower()]
            raise ValueError("Animation player "+str(result.returncode)+" · "+" ".join(detail[-4:])[:500])
        clip=output.read_bytes()
    _,rotations,_=validate(clip)
    if np.max(1-abs((rotations*rotations[:1]).sum(2)))<.00001:raise ValueError("No motion")
    return clip


def build_motion(source,form,selection,animation):
    pool=clips(source,form["mesh"],True)
    if selection not in pool:raise ValueError("Unknown motion for character and form")
    return bake(pool[selection],animation)

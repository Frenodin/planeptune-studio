"""Temporary data-only avatar for the editor's existing offline Unity sampler."""
from copy import copy
from pathlib import Path
import tempfile

import numpy as np

from donor_gbin import require
from donor_unity_skin import sampled
from stand import DATA


def _template(game):
    import UnityPy
    root = Path(game).resolve(strict=True)
    file = (root/DATA/"StreamingAssets/aa/StandaloneWindows64/chara_c0100_assets_all.bundle").resolve(strict=True)
    require(file.is_relative_to(root) and 0<file.stat().st_size<=256<<20, "Studio avatar template")
    env = UnityPy.load(file.read_bytes())
    require(len(env.assets)==1 and not env.assets[0].externals, "Studio avatar template")
    return env


def _ptr(index):
    return {"m_FileID":0,"m_PathID":index}


def _xyz(x,y,z):
    return dict(x=float(x),y=float(y),z=float(z))


def _clip(obj):
    data = obj.read_typetree()
    require(not data["m_PPtrCurves"] and not data["m_ClipBindingConstant"]["pptrCurveMapping"],
            "Animation object references")
    data["m_Events"] = []
    data["m_Name"] = "Studio.Sample"
    for binding in data["m_ClipBindingConstant"]["genericBindings"]:
        binding["script"] = _ptr(0)
    return data


def build(armature,obj,game):
    """Emit only transforms, the source Avatar, one inert clip and the template controller."""
    env = _template(game)
    assets = env.assets[0]
    kinds = ("GameObject","Transform","Animator","Avatar","AnimatorController","AnimationClip","AssetBundle")
    templates = {kind:next(o for o in assets.objects.values() if o.type.name==kind) for kind in kinds}
    require(armature.avatar is not None and armature.avatar.type.name=="Avatar"
            and 0<len(armature.names)<=2048, "Humanoid avatar")
    animator = templates["Animator"].read_typetree()
    controller = templates["AnimatorController"].read_typetree()
    container = templates["AssetBundle"].read_typetree()
    require(not controller["m_StateMachineBehaviours"], "Controller scripts")
    env.file.files = {assets.name:assets}
    assets.objects = {}

    def emit(kind,index,row):
        original = templates[kind]
        item = copy(original)
        item.path_id = index
        require(index not in assets.objects, "Temporary avatar ID")
        item.save_typetree(row)
        assets.objects[index] = item

    # No foreign GameObject, script or renderer is instantiated. Every node
    # is rebuilt solely from the validated TRS tree and source name.
    children = [[] for _ in armature.names]
    for i,parent in enumerate(armature.parents):
        require((parent==-1 if i==0 else 0<=parent<i), "Avatar parents")
        if parent>=0:
            children[parent].append(_ptr(1001+i*2))
    for i,(name,values) in enumerate(zip(armature.names,armature.local)):
        index = 1000+i*2
        parent = armature.parents[i]
        components = [{"component":_ptr(index+1)}]
        if i==0:
            components.append({"component":_ptr(2)})
        emit("GameObject",index,dict(m_Component=components,m_Layer=0,m_Name=name,m_Tag=0,m_IsActive=True))
        x,y,z,qx,qy,qz,qw,sx,sy,sz = values
        emit("Transform",index+1,dict(m_GameObject=_ptr(index),m_LocalPosition=_xyz(-x,y,z),
             m_LocalRotation=dict(_xyz(qx,-qy,-qz),w=float(qw)),m_LocalScale=_xyz(sx,sy,sz),
             m_Children=children[i],m_Father=_ptr(1001+parent*2 if i else 0)))
    emit("Animator",2,dict(animator,m_GameObject=_ptr(1000),m_Controller=_ptr(0),m_Avatar=_ptr(3),
                           m_Enabled=True,m_ApplyRootMotion=False))
    emit("Avatar",3,armature.avatar.read_typetree())
    controller.update(m_AnimationClips=[_ptr(5)],m_Name="Studio.SampleController")
    emit("AnimatorController",4,controller)
    emit("AnimationClip",5,_clip(obj))
    preload = [_ptr(i) for i in sorted(assets.objects)]
    refs = [(name,dict(preloadIndex=0,preloadSize=len(preload),asset=_ptr(index)))
            for name,index in (("assets/studio.prefab",1000),("assets/studio.controller",4))]
    emit("AssetBundle",1,dict(container,m_Name="studio.bundle",m_AssetBundleName="studio.bundle",
                              m_Container=refs,m_PreloadTable=preload,m_Dependencies=[]))
    return env.file.save(packer="lz4")


def bake(armature,obj,game):
    """Read back the editor's rigClip protocol. Paths and frame count are checked before use."""
    from blender_rig import native
    with tempfile.TemporaryDirectory(prefix="studio-animation-") as work:
        folder = Path(work)
        path = folder/"studio.bundle"
        path.write_bytes(build(armature,obj,game))
        source = dict(prefabBundle=str(path),controllerBundle=str(path),bundles=[str(path)],
                      prefab="assets/studio.prefab",controller="assets/studio.controller",meshes=[],mounts=[])
        names,parents,poses,step,_ = native(source,"Studio.Sample",folder)
    if names and names[0]==armature.names[0]+"(Clone)":
        names[0] = armature.names[0]
    require(names==armature.names and parents==armature.parents and np.isfinite(poses).all(),
            "Sampler skeleton order")
    require(np.allclose(poses[0],armature.local,atol=.0001), "Sampler rest pose")
    return sampled(armature,poses[1:],step,"Humanoid")

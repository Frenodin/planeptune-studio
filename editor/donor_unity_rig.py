"""Sample a Unity clip on the selected source mesh's own transform hierarchy."""
import base64
import json
from pathlib import Path
import sys

import numpy as np

from donor_gbin import require
from donor_unity_motion import describe_object
from donor_unity_motion_names import _id
from donor_unity_preview import _bindings, _select
from donor_unity_skin import hierarchy, sampled
from editor_text import tr


def _euler(angles):
    """Unity rotates around Z, followed by X and then Y. Return the reflected XYZW."""
    half = np.radians(angles)*.5
    x,y,z = np.sin(half).T
    a,b,c = np.cos(half).T
    return np.column_stack((x*b*c+a*y*z,x*b*z-a*y*c,x*y*c-a*b*z,a*b*c+x*y*z))


def _human(bindings):
    # Generic clips can store the same root translation and rotation as a
    # Humanoid clip. Only the following goal / muscle channels require an Avatar.
    return any(b.typeID==95 and b.customType==8 and b.attribute>=14 for b in bindings)


def _root_channels(channels):
    root = {t["attribute"]:t for t in channels if t.get("typeID")==95 and t.get("customType")==8}
    for axis,indices in ((1,range(7,10)),(6,range(10,14))):
        if all(i in root for i in indices):
            values = np.column_stack([np.frombuffer(base64.b64decode(root[i]["values"],validate=True),"<f4")
                                      for i in indices])
            yield axis,values


def _quaternion(values):
    lengths = np.linalg.norm(values,axis=1,keepdims=True)
    require((lengths>1.e-6).all(), "Unity quaternion")
    return values/lengths*[1,-1,-1,1]


def generic(armature,data):
    paths = {}
    for i,path in enumerate(armature.paths):
        paths.setdefault(_id(path),[]).append(i)
    frames = data["frames"]
    require(frames*len(armature.names)<=2500000, "Unity pose count")
    result = np.broadcast_to(armature.local,(frames,*armature.local.shape)).astype("<f4")
    euler = {}
    used = set()
    for channel in data["channels"]:
        axis = channel["axis"]
        if axis not in (1,2,3,4,5,6):
            continue
        key = channel.get("pathID",_id(channel["name"] if channel["name"]!="Root" else ""))
        ids = paths.get(key,())
        if len(ids)!=1:
            continue
        bone = ids[0]
        require((bone,axis) not in used, "Duplicate Unity transform curve")
        used.add((bone,axis))
        values = np.frombuffer(base64.b64decode(channel["values"],validate=True),"<f4").reshape(frames,-1)
        if axis==1:
            result[:,bone,:3] = values*[-1,1,1]
        elif axis==5:
            result[:,bone,7:] = values
        elif axis==6:
            result[:,bone,3:7] = _quaternion(values)
        else:
            euler.setdefault(bone,np.zeros((frames,3)))[:,axis-2] = values[:,0]
    for bone,values in euler.items():
        require((bone,6) not in used, "Duplicate Unity rotation")
        result[:,bone,3:7] = _euler(values)
    for axis,values in _root_channels(data["channels"]):
        if (0,axis) in used or axis==6 and 0 in euler:
            continue
        require(len(values)==frames, "Unity root curve")
        if axis==1:
            result[:,0,:3] = values*[-1,1,1]
        else:
            result[:,0,3:7] = _quaternion(values)
        if np.ptp(values,axis=0).max()>1.e-7:
            used.add((0,axis))
    require(used,tr("В клипе нет дорожек для костей этой модели.","No matching bone tracks for this model."))
    return sampled(armature,result,data["step"],"Generic")


def describe(source,mesh_archive,mesh_name,mesh_index,anim_archive,anim_name,anim_index,game):
    require(source.game in (6,7,18,19), "Unity animation source")
    if not mesh_name.startswith("unity/") or mesh_name.startswith(f"unity/{mesh_index}/prefab/"):
        from donor_unity_prefab import armature as prefab_armature
        armature = prefab_armature(source,mesh_archive,mesh_name,mesh_index)
    else:
        catalog,mesh = _select(source,mesh_archive,mesh_name,mesh_index)
        require(mesh.type.name=="Mesh", "Unity rig selection")
        _bindings(catalog,mesh)
        armature = hierarchy(catalog,mesh,mesh.read())
    require(armature is not None,tr("У этой модели нет связанного скелета.","No linked skeleton on this mesh."))
    other,anim = _select(source,anim_archive,anim_name,anim_index)
    require(anim.type.name=="AnimationClip" and 0<anim.byte_size<=96<<20, "Unity animation selection")
    clip = anim.read()
    bindings = clip.m_ClipBindingConstant.genericBindings if clip.m_ClipBindingConstant else []
    if _human(bindings):
        from donor_unity_sample import bake
        require(armature.avatar is not None and armature.avatar.read().m_Avatar.m_HumanSkeletonIndexArray,
                tr("У модели нет аватара Humanoid.","This model lacks a Humanoid avatar."))
        return bake(armature,anim,game)
    return generic(armature,describe_object(other,anim))


if __name__=="__main__":
    from rebirth_build import open_donor
    root,cli,game,ma,mn,mi,aa,an,ai,svs = sys.argv[1:]
    src = open_donor(dict(game=int(game),folder=root),Path(cli).parent)
    payload = describe(src,ma,mn,int(mi),aa,an,int(ai),svs)
    print(json.dumps(payload,allow_nan=False,ensure_ascii=False,separators=(",",":")))

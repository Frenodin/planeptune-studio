"""Preview a local model and motion pair. Only indexed resources can enter the sampler."""
from pathlib import Path
import base64

import numpy as np

from donor_gbin import require
from donor_ue_pose import Player, _array
from editor_text import tr
from import_motion import packed
from pssg_motion import rotation

_UNITY = (6,7,18,19)
_LIMIT = 3600*129


def _entry(raw):
    require(isinstance(raw,dict) and set(raw)=={"archive","name","index"},"Source selection")
    arc,key,i = raw["archive"],raw["name"],raw["index"]
    for field in arc,key:
        require(isinstance(field,str) and 0<len(field)<=4096 and
                not set(field.replace("\\","/").split("/")) & {"",".",".."} and
                ":" not in field and all(ord(c)>=32 for c in field),"Indexed resource path")
    require(type(i) is int and 0<=i<=0x7fffffff,"Resource ID")
    return arc,key,i


def _interval(frames,bones,selected):
    require(type(frames) is int and 0<frames<=1000000 and 1<=bones<=1024,"Motion limits")
    require(type(selected) is int and 0<=selected<1000000,"Source frame")
    span = min(3600,_LIMIT//max(2,bones))
    first = min(selected,frames-1)//span*span
    # Keep a scrubbable final interval even for one last remaining key.
    if frames>1 and first==frames-1:
        first-=1
    return first,min(frames,first+span)


class _Palette:
    """Different mesh bind poses on the same transform must remain distinct."""
    def __init__(self):
        self.by_bind = {}
        self.ids = []
        self.bind = []

    def add(self,node,bind):
        key = (node,bind.tobytes())
        if key not in self.by_bind:
            require(len(self.ids)<1024,"Motion palette")
            self.by_bind[key] = len(self.ids)
            self.ids.append(node)
            self.bind.append(bind)
        return self.by_bind[key]

    def remap(self,rig,n,count):
        if not rig:
            # Already in world coordinates, e.g. the frame of a sliding door.
            joints = np.zeros((n,4),int)
            joints[:,0] = self.add(-1,np.eye(4))
            weights = np.zeros((n,4))
            weights[:,0] = 1.
            return joints,weights
        require(rig["influences"]==4,"Unity influences")
        indices = _array(rig["joints"],4,"<u2")
        weights = (_array(rig["weightsFloat"],4) if "weightsFloat" in rig else
                   _array(rig["weights"],4,"u1").astype(float)/255.)
        bind = _array(rig["inverseBinds"],16).reshape(-1,4,4)
        require(len(bind)==count and len(indices)==len(weights)==n and indices.max()<count
                and (weights>=0).all() and np.allclose(weights.sum(axis=1),1.,atol=.0002),
                "Unity skin data")
        local = np.zeros(count,int)
        for node in np.unique(indices[weights>0]):
            local[node] = self.add(int(node),bind[node])
        return local[indices],weights


def _combined(meshes,palette):
    template = next((m["sourceRig"] for m in meshes if m.get("sourceRig")),None)
    require(template,tr("В модели нет скелета. Выберите персонажа или объект с костями.",
                        "No skeleton. Pick a character or another skinned model."))
    count = len(template["parents"])
    require(0<count<=8192,"Unity hierarchy")
    points,normals,uv,parts,joints,weights = [],[],[],[],[],[]
    offset = 0
    for entry in meshes:
        rig = entry.get("sourceRig")
        if rig:
            require(all(rig[key]==template[key] for key in ("paths","parents","positions","rotations","scales")),
                    "Mismatched Unity hierarchies")
        p = _array(entry["positions"],3)
        n = len(p)
        require(n+offset<=250000,"Motion mesh size")
        points.append(p)
        normals.append(_array(entry["normals"],3))
        uv.append(_array(entry["uv"],2))
        require(len(normals[-1])==len(uv[-1])==n,"Mesh attributes")
        indices,bias = palette.remap(rig,n,count)
        joints.append(indices)
        weights.append(bias)
        for part in entry["parts"]:
            tri = _array(part["indices"],3,"<i4")
            require(tri.min()>=0 and tri.max()<n,"Mesh triangles")
            merged = base64.b64encode((tri+offset).astype("<i4").tobytes()).decode("ascii")
            parts.append(dict(part,indices=merged))
        offset+=n
    mesh = dict(positions=packed(np.concatenate(points)),normals=packed(np.concatenate(normals)),
                uv=packed(np.concatenate(uv)),parts=parts)
    return mesh,template,np.concatenate(joints),np.concatenate(weights)


def _unity_matrices(rig,clip,palette,first,stop):
    parents = rig["parents"]
    n = len(parents)
    changes = clip["changed"]
    require(n==clip["boneCount"] and len(changes)==len(set(changes)) and
            all(type(j) is int and 0<=j<n for j in changes),"Unity pose mapping")
    require(all(type(j) is int and (-1<=j<i) for i,j in enumerate(parents)),"Unity hierarchy order")
    rest,channels = [],[]
    for key,width in (("positions",3),("rotations",4),("scales",3)):
        rest.append(_array(rig[key],width))
        require(len(rest[-1])==n,"Unity bind nodes")
        if changes:
            channels.append(_array(clip[key],width).reshape(clip["frames"],len(changes),width))
    # Evaluate only the ancestors used by this renderer, including unweighted
    # intermediary nodes. Keep memory bounded for large humanoid prefabs.
    used = set()
    for i in palette.ids:
        while i!=-1 and i not in used:
            used.add(i)
            i = parents[i]
    nodes = sorted(used)
    position = {node:i for i,node in enumerate(nodes)}
    at = [position[j] for j in changes if j in used]
    src = [k for k,j in enumerate(changes) if j in used]
    levels = {}
    depths = {}
    for node in nodes:
        parent = parents[node]
        depth = depths[node] = depths.get(parent,-1)+1
        if parent!=-1:
            levels.setdefault(depth,[]).append((position[node],position[parent]))
    pairs = [np.asarray(levels[key]).T for key in sorted(levels)]
    indices = [position.get(j,len(nodes)) for j in palette.ids]
    bind = np.asarray(palette.bind)
    out = np.empty((stop-first,len(indices),3,4),"<f4")
    batch = min(96,64000//(len(nodes)+1))
    for lo in range(first,stop,batch):
        hi = min(lo+batch,stop)
        frames = hi-lo
        local = []
        for k,r in enumerate(rest):
            arr = np.broadcast_to(r[nodes],(frames,len(nodes),r.shape[1])).astype(float)
            if at:
                arr[:,at] = channels[k][lo:hi,src]
            local.append(arr)
        xyz,q,scale = local
        matrices = np.broadcast_to(np.eye(4),(frames,len(nodes)+1,4,4)).copy()
        matrices[:,:-1,:3,:3] = rotation(q.reshape(-1,4)).reshape(frames,len(nodes),3,3)*scale[:,:,None,:]
        matrices[:,:-1,:3,3] = xyz
        for child,parent in pairs:
            matrices[:,child] = matrices[:,parent] @ matrices[:,child]
        out[lo-first:hi-first] = (matrices[:,indices] @ bind)[:,:,:3]
    return out


def _apply(mesh,skin,joints,weights):
    p,n = _array(mesh["positions"],3),_array(mesh["normals"],3)
    current = np.zeros((len(p),3))
    lighting = np.zeros((len(p),3))
    basis = np.linalg.pinv(skin[:,:,:3].astype(float)).transpose(0,2,1)
    for k in range(joints.shape[1]):
        active = weights[:,k]>0
        j = joints[active,k]
        w = weights[active,k,None]
        current[active] += w*(np.einsum("ijk,ik->ij",skin[j,:,:3],p[active])+skin[j,:,3])
        lighting[active] += w*np.einsum("ijk,ik->ij",basis[j],n[active])
    require(np.isfinite(current).all() and np.isfinite(lighting).all(),"Sampled mesh")
    lighting/=np.maximum(np.linalg.norm(lighting,axis=1,keepdims=True),1.e-12)
    mesh["positions"] = packed(current)
    mesh["normals"] = packed(lighting)
    return float(current[:,1].min())


def animate(scene,clip,label,selected):
    """Combine the source submeshes for the single-stream WPF skin player."""
    meshes = scene["meshes"]
    frames,step = clip["frames"],float(clip["step"])
    require(np.isfinite(step) and step>0,"Motion frame interval")
    if clip.get("coordinates")=="UE4":
        require(len(meshes)==1 and "sourceRig" in meshes[0] and
                meshes[0]["sourceRig"].get("skeleton")==clip["skeleton"],
                tr("Клип и модель должны использовать один скелет 4GO.",
                   "The clip and model must share the same 4GO skeleton."))
        mesh = meshes[0]
        actor = Player(mesh,clip)
        mesh.pop("sourceRig")
        first,stop = _interval(frames,len(actor.parents),selected)
        skin = np.asarray([actor.transforms(i)[:,:3] for i in range(first,stop)],dtype="<f4")
        joints,weights = actor.joints,actor.weights
    else:
        palette = _Palette()
        mesh,rig,joints,weights = _combined(meshes,palette)
        first,stop = _interval(frames,len(palette.ids),selected)
        skin = _unity_matrices(rig,clip,palette,first,stop)
    require(np.isfinite(skin).all(),"Non-finite motion matrices")
    if skin.shape[1]==1:
        skin = np.repeat(skin,2,axis=1)
    original = mesh["positions"]
    floor = _apply(mesh,skin[0],joints,weights)
    scene["meshes"] = [mesh]
    if frames>1:
        require(.008<=step<=1,tr("Частота клипа вне диапазона проигрывателя.",
                                 "Clip rate is outside the player's range."))
        motion = dict(frames=len(skin),step=step,bones=skin.shape[1],influences=joints.shape[1],
                      points=original,joints=packed(joints),weights=packed(weights),matrices=packed(skin))
        if first or stop!=frames:
            label+=f" · {first+1}–{stop} / {frames}"
        scene["animation"] = dict(controller=label,floorY=floor,imported=motion)
    return scene


def preview(root,cli,request):
    from rebirth_build import open_donor
    require(isinstance(request,dict),"Motion request")
    game = request["game"]
    require(type(game) is int and game in (*_UNITY,13),"Motion source")
    mesh,motion = _entry(request["mesh"]),_entry(request["motion"])
    member = request.get("member")
    require(member is None or isinstance(member,str) and len(member)<2048,"Motion member")
    source = open_donor(dict(game=game,folder=root),Path(cli).parent)
    if game==13:
        from donor_ue_motion import describe
        from donor_ue_preview import embedded_model
        clip = describe(source,*motion,member)
        scene = embedded_model(source,*mesh,include_rig=True)
    else:
        from donor_unity_rig import describe
        if mesh[1].startswith("unity/"):
            from donor_unity_preview import embedded_model
        else:
            from donor_unity_prefab import model as embedded_model
        scene = embedded_model(source,*mesh,include_rig=True)
        require(any(m.get("sourceRig") for m in scene["meshes"]),
                tr("В модели нет скелета. Выберите персонажа или объект с костями.",
                   "No skeleton. Pick a character or another skinned model."))
        clip = describe(source,*mesh,*motion,request.get("svs"))
    title = member or motion[1].rsplit("/",1)[-1]
    return animate(scene,clip,title,request.get("frame",0))

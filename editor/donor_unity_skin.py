"""Unity skinned mesh hierarchy and exact inverse binds in the editor's coordinate system."""
import base64
from dataclasses import dataclass

import numpy as np

from donor_gbin import require
from donor_unity_motion_names import _id
from donor_unity_preview import _tag


def _binary(array,kind="<f4"):
    return base64.b64encode(np.asarray(array,dtype=kind).tobytes()).decode("ascii")


def _vec(value):
    return value.x,value.y,value.z


def _weights(reader,mapping,count):
    joints = np.asarray(reader.m_BoneIndices)
    require(joints.ndim==2 and joints.shape[0]==count and 1<=joints.shape[1]<=4, "Unity bone indices")
    if reader.m_BoneWeights is None:
        require(joints.shape[1]==1, "Unity bone weights")
        weights = np.ones_like(joints,dtype=float)
    else:
        weights = np.asarray(reader.m_BoneWeights,dtype=float)
    require(weights.shape==joints.shape and np.isfinite(weights).all() and weights.min()>=0,
            "Unity bone influences")
    total = weights.sum(axis=1,keepdims=True)
    require((total>0).all() and np.allclose(total,1,atol=.005), "Unity influence sum")
    joints = np.where(weights>0,joints,0)
    require(joints.min()>=0 and joints.max()<len(mapping), "Unity joint index")
    pad = ((0,0),(0,4-joints.shape[1]))
    ids = np.pad(np.asarray(mapping,dtype="<u2")[joints.astype(int)],pad)
    weights = np.pad(weights/total,pad)
    # Largest remainders preserve the total of 255 for the common viewport.
    scaled = weights*255
    quantized = np.floor(scaled).astype(int)
    order = np.argsort(quantized-scaled,axis=1,kind="stable")
    missing = 255-quantized.sum(axis=1)
    for i in range(4):
        rows = np.flatnonzero(missing>i)
        quantized[rows,order[rows,i]] += 1
    require((quantized.sum(axis=1)==255).all(), "Unity weight normalization")
    return ids,quantized,weights


def _identity(obj):
    return obj.assets_file.name,obj.path_id


@dataclass
class Armature:
    names: list
    paths: list
    parents: list
    local: np.ndarray
    mapping: list
    avatar: object
    root: object

    def matrices(self):
        from donor_ue_pose import _matrices
        return _matrices(self.parents,self.local[:,:3],self.local[:,3:7],self.local[:,7:])

    def bind(self,mesh):
        inverse = np.linalg.pinv(self.matrices())
        poses = np.asarray([[[getattr(bind,f"e{r}{c}") for c in range(4)] for r in range(4)]
                            for bind in mesh.m_BindPose],dtype=float)
        require(poses.shape==(len(self.mapping),4,4) and np.isfinite(poses).all()
                and np.allclose(poses[:,3],[0,0,0,1]), "Unity inverse bind")
        # A renderer's bind poses are in mesh space, not necessarily the
        # inverse of its prefab transforms. Keep every authored bone matrix.
        mirror = np.diag([-1.,1.,1.,1.])
        inverse[self.mapping] = mirror @ poses @ mirror
        return inverse

    def payload(self,mesh,reader):
        joints,weights,precise = _weights(reader,self.mapping,len(reader.m_Vertices))
        ident = self.avatar.peek_name() if self.avatar is not None else self.names[0]
        return dict(names=self.names,paths=self.paths,parents=self.parents,skeleton="Unity/"+ident,
                    influences=4,joints=_binary(joints,"<u2"),weights=_binary(weights,"u1"),
                    weightsFloat=_binary(precise),positions=_binary(self.local[:,:3]),
                    rotations=_binary(self.local[:,3:7]),scales=_binary(self.local[:,7:]),
                    inverseBinds=_binary(self.bind(mesh)))


def _root(catalog,bone):
    current = bone
    visited = set()
    while current is not None:
        key = _identity(current)
        require(key not in visited and len(visited)<256, "Unity bone parent cycle")
        visited.add(key)
        node = current.read()
        owner = catalog.resolve(current,node.m_GameObject)
        require(owner is not None, "Unity joint owner")
        for pair in owner.read().m_Component:
            component = catalog.resolve(owner,pair.component)
            if component is not None and component.type.name=="Animator":
                avatar = catalog.resolve(component,component.read().m_Avatar)
                return current,avatar
        if not node.m_Father.path_id:
            return current,None
        current = catalog.resolve(current,node.m_Father)
    raise ValueError("Missing Unity skeleton root")


def _local(position,rotation,scale):
    x,y,z = _vec(position)
    q = rotation
    # Reflection X. Quaternions are axial vectors, so their Y and Z flip.
    return -x,y,z,q.x,-q.y,-q.z,q.w,*_vec(scale)


def _rest(pose):
    rest = np.asarray(pose,dtype=float)
    require(np.isfinite(rest).all() and np.allclose(np.linalg.norm(rest[:,3:7],axis=1),1,atol=.005),
            "Unity bone pose")
    return rest


def _avatar_tree(root_name,root,avatar,hashes):
    """Optimized GameObjects retain the original hierarchy and pose in the Avatar."""
    data = avatar.read()
    skel = data.m_Avatar.m_AvatarSkeleton.data
    pose = data.m_Avatar.m_DefaultPose.data.m_X
    ids = skel.m_ID
    require(0<len(ids)==len(skel.m_Node)==len(pose)<=65535 and ids[0]==0, "Unity avatar hierarchy")
    by_id = dict(data.m_TOS)
    nodes = {key:i for i,key in enumerate(ids)}
    require(len(nodes)==len(ids) and all(key in nodes for key in hashes), "Unity avatar bone IDs")
    paths,names,parents,local = [],[],[],[]
    for i,(ident,node,transform) in enumerate(zip(ids,skel.m_Node,pose)):
        parent = node.m_ParentId
        require((0<=parent<i if i else parent==-1), "Unity avatar parent")
        path = by_id.get(ident,"")
        prefix,_,name = path.rpartition("/")
        require(_id(path)==ident and (not i or (name and paths[parent]==prefix)), "Unity avatar path")
        paths.append(path)
        names.append(name if i else root_name)
        parents.append(parent)
        local.append(_local(transform.t,transform.q,transform.s))
    transform = root.read()
    local[0] = _local(transform.m_LocalPosition,transform.m_LocalRotation,transform.m_LocalScale)
    return Armature(names,paths,parents,_rest(local),[nodes[key] for key in hashes],avatar,root)


def _optimized(catalog,renderer,skin,mesh):
    if not mesh.m_BoneNameHashes:
        return None
    require(len(mesh.m_BoneNameHashes)==len(mesh.m_BindPose), "Unity bone name hashes")
    owner = catalog.resolve(renderer,skin.m_GameObject)
    require(owner is not None, "Unity renderer owner")
    for pair in owner.read().m_Component:
        transform = catalog.resolve(owner,pair.component)
        if transform is None or transform.type.name!="Transform":
            continue
        root,avatar = _root(catalog,transform)
        if avatar is None:
            return None
        obj = catalog.resolve(root,root.read().m_GameObject)
        require(obj is not None, "Unity avatar owner")
        return _avatar_tree(obj.peek_name(),root,avatar,mesh.m_BoneNameHashes)
    return None


def hierarchy(catalog,obj,mesh):
    """Match the renderer by (CAB, PathID), then walk its complete transform tree."""
    if not mesh.m_BindPose:
        return None
    renderer = catalog.skins.get(_identity(obj))
    if renderer is None:
        return None
    skin = renderer.read()
    refs = [_tag(renderer,p) for p in skin.m_Bones]
    if not refs:
        return _optimized(catalog,renderer,skin,mesh)
    if not all(refs):
        return None
    require(len(refs)==len(mesh.m_BindPose), "Unity skin bone count")
    first = catalog.resolve(renderer,skin.m_Bones[0])
    require(first is not None, "Unity first bone")
    root,avatar = _root(catalog,first)
    names,parents,paths,pose,lookup = [],[],[],[],{}
    def walk(item,parent,depth):
        key = _identity(item)
        require(key not in lookup and depth<256 and len(lookup)<65535, "Unity bone hierarchy")
        tr = item.read()
        owner = catalog.resolve(item,tr.m_GameObject)
        require(owner is not None, "Unity bone owner")
        name = owner.peek_name()
        require(isinstance(name,str) and len(name)<=1024, "Unity bone name")
        path = ((paths[parent]+"/" if paths[parent] else "")+name) if parent>=0 else ""
        index = len(names)
        lookup[key] = index
        names.append(name)
        parents.append(parent)
        paths.append(path)
        pose.append(_local(tr.m_LocalPosition,tr.m_LocalRotation,tr.m_LocalScale))
        for child in tr.m_Children:
            target = catalog.resolve(item,child)
            require(target is not None and target.type.name in ("Transform","RectTransform"), "Unity child bone")
            walk(target,index,depth+1)
    walk(root,-1,0)
    require(all(key in lookup for key in refs), "Unity skin hierarchy")
    mapping = [lookup[key] for key in refs]
    return Armature(names,paths,parents,_rest(pose),mapping,avatar,root)


def sampled(armature,poses,dt,method):
    """Time-major local TRS, preserving the original zero-based node order."""
    require(poses.ndim==3 and poses.shape[1:]==armature.local.shape and len(poses)>0 and np.isfinite(poses).all()
            and dt>0, "Unity pose samples")
    moving = np.zeros(len(armature.names),bool)
    for start in range(0,len(poses),64):
        moving |= np.max(np.abs(poses[start:start+64]-armature.local),axis=(0,2))>1.e-7
    changed = np.flatnonzero(moving)
    values = poses[:,changed,:]
    return dict(frames=len(poses),step=dt,seconds=(len(poses)-1)*dt,boneCount=len(armature.names),
                changed=changed.tolist(),positions=_binary(values[:,:,:3]),rotations=_binary(values[:,:,3:7]),
                scales=_binary(values[:,:,7:]),method=method)

"""Reference CPU skinning for an existing 4GO model/clip preview pair."""
import base64

import numpy as np

from donor_gbin import require
from pssg_motion import rotation


def _array(text,columns,kind="<f4"):
    data = base64.b64decode(text,validate=True)
    require(len(data) and len(data)%(columns*np.dtype(kind).itemsize)==0, "Rig array")
    array = np.frombuffer(data,dtype=kind).reshape(-1,columns)
    require(np.isfinite(array).all(), "Rig values")
    return array


def _matrices(parents,positions,rotations,scales):
    result = np.zeros((len(parents),4,4),dtype=float)
    result[:,:3,:3] = rotation(rotations)*scales[:,None,:]
    result[:,:3,3] = positions
    result[:,3,3] = 1
    for i,parent in enumerate(parents):
        require((parent==-1 if i==0 else 0<=parent<i), "Rig parent")
        if parent>=0:
            result[i] = result[parent] @ result[i]
    return result


class Player:
    """Parse base64 once and evaluate arbitrary integer frames on the same skeleton."""
    def __init__(self,mesh,clip):
        rig = mesh["sourceRig"]
        require(rig["skeleton"] and rig["skeleton"]==clip["skeleton"]
                and clip["coordinates"]=="UE4", "Motion skeleton mismatch")
        index = {name:i for i,name in enumerate(rig["names"])}
        self.parents = rig["parents"]
        self.rest = [_array(rig[key],width).astype(float)
                     for key,width in (("positions",3),("rotations",4),("scales",3))]
        require(0<len(index)==len(rig["names"])==len(self.parents)
                and all(len(a)==len(index) for a in self.rest), "Rig bone count")
        ref = _matrices(self.parents,*self.rest)
        require((abs(np.linalg.det(ref[:,:3,:3]))>1.e-14).all(), "Rig bind pose")
        self.bind = np.linalg.inv(ref)
        self.vertices = _array(mesh["positions"],3)
        self.normals = _array(mesh["normals"],3)
        k = rig["influences"]
        require(k in (4,8), "Skin influences")
        self.joints = _array(rig["joints"],k,"<u2")
        weights = _array(rig["weights"],k,"u1")
        require(len(self.vertices)==len(self.normals)==len(self.joints)==len(weights)
                and self.joints.max()<len(index) and (weights.sum(1)==255).all(), "Skin weights")
        self.weights = weights.astype(float)/255
        self.frames = clip["frames"]
        self.tracks = {}
        for row in clip["channels"]:
            key = row["name"]
            axis = row["axis"]
            if axis==12 or key not in index:
                continue
            key = (index[key],axis)
            require(axis in (1,5,6) and key not in self.tracks, "Skin channel")
            value = _array(row["values"],4 if axis==6 else 3)
            require(len(value)==self.frames, "Skin key frames")
            self.tracks[key] = value
        require(self.tracks, "No matching motion tracks")

    def transforms(self,frame):
        require(type(frame) is int and 0<=frame<self.frames, "Motion frame")
        pos,rot,scale = [v.copy() for v in self.rest]
        for (bone,axis),values in self.tracks.items():
            v = values[frame]
            if axis==1:
                pos[bone] = v[[0,2,1]]*.01
            elif axis==5:
                scale[bone] = v[[0,2,1]]
            else:
                rot[bone] = v[[0,2,1,3]]*[-1,-1,-1,1]
        return _matrices(self.parents,pos,rot,scale) @ self.bind

    def sample(self,frame):
        transforms = self.transforms(frame)
        normals = np.linalg.pinv(transforms[:,:3,:3]).transpose(0,2,1)
        out = np.zeros_like(self.vertices,dtype=float)
        directions = np.zeros_like(out)
        for indices,weight in zip(self.joints.T,self.weights.T):
            active = weight>0
            ids = indices[active]
            if not len(ids):
                continue
            local = transforms[ids,:3]
            v = np.einsum("ijk,ik->ij",local[:,:,:3],self.vertices[active])+local[:,:,3]
            n = np.einsum("ijk,ik->ij",normals[ids],self.normals[active])
            out[active] += v*weight[active,None]
            directions[active] += n*weight[active,None]
        directions /= np.maximum(np.linalg.norm(directions,axis=1,keepdims=True),1.e-12)
        require(np.isfinite(out).all() and np.isfinite(directions).all(), "Skinned geometry")
        return out.astype("<f4"),directions.astype("<f4")


def sample_pose(mesh,clip,frame):
    """Return V×3 vertices and normals in WPF space for one zero-based frame."""
    return Player(mesh,clip).sample(frame)

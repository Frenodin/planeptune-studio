"""4GO cooked skeletal transforms and named scalar curves, in source coordinates."""
import base64
from dataclasses import dataclass
from struct import pack

import numpy as np

from donor_gbin import require
from donor_ue_core import ANIMATIONS, native, path_for, read_package, reference, select
from donor_ue_data import Properties
from donor_ue_mesh import Reader, reference_pose


def _floats(a):
    return base64.b64encode(np.asarray(a,dtype="<f4").tobytes()).decode("ascii")


@dataclass
class Skeleton:
    path: str
    names: tuple
    parents: tuple
    pose: np.ndarray
    offset: int

    def rest(self, bone, axis):
        return self.pose[bone,{1:slice(4,7),5:slice(7,10),6:slice(0,4)}[axis]]


@dataclass
class Channel:
    track: int
    name: str
    axis: int
    offset: int
    keys: np.ndarray
    values: np.ndarray
    rich: object = None

    def payload(self):
        require(np.isfinite(self.values).all() and np.isfinite(self.keys).all(), "Motion values")
        result = dict(track=self.track,name=self.name,axis=self.axis,offset=self.offset,
                      components=self.values.shape[1],variation=float(np.ptp(self.values,axis=0).max()),
                      values=_floats(self.values),keys=_floats(self.keys),keyStride=self.keys.shape[1])
        if self.rich is not None:
            result.update(richKeys=_floats(self.rich),richStride=9)
        return result


@dataclass
class Clip:
    name: str
    skeleton: Skeleton
    seconds: float
    frames: int
    channels: list
    stepped: bool = False

    @property
    def step(self):
        return self.seconds/(self.frames-1) if self.frames>1 else 1/30

    def describe(self,members,member):
        require(self.channels and all(len(c.values)==self.frames for c in self.channels), "Motion channels")
        require(sum(c.values.size+c.keys.size for c in self.channels)<=15000000, "Motion chart size")
        return dict(members=members,member=member,skeleton=self.skeleton.path,coordinates="UE4",
                    tracks=len({c.track for c in self.channels}),step=self.step,
                    seconds=self.seconds,frames=self.frames,channels=[c.payload() for c in self.channels])


def _skeleton(source,path,value,pkg=None):
    if not hasattr(source,"_ue_skeletons"):
        source._ue_skeletons = {}
    if path in source._ue_skeletons:
        return source._ue_skeletons[path]
    if pkg is None:
        pkg = read_package(source,path)
    objects = [o for o in pkg.exports if o.kind=="Skeleton"]
    require(len(objects)==1, "Skeleton export")
    obj = objects[0]
    props,start = native(pkg,obj)
    reader = Reader(pkg,start,obj.offset+obj.size)
    names,parents,pose = reference_pose(reader)
    require(len(props.get("BoneTree",{}).get("BoneNode",()))==len(names), "Skeleton bone count")
    result = Skeleton(value,names,parents,pose,start+8+12*len(names))
    source._ue_skeletons[path] = result
    return result


def _linked_skeleton(source,props):
    value = props.get("Skeleton","")
    path = reference(source,value)
    require(path, "Motion skeleton reference")
    return _skeleton(source,path,value)


def _blend(a,b,t,axis):
    if axis==6:
        b = np.where((a*b).sum(1,keepdims=True)<0,-b,b)
    result = a+(b-a)*t[:,None]
    if axis==6:
        result /= np.linalg.norm(result,axis=1,keepdims=True)
    return result


def interpolate(keys,times,axis,stepped=False):
    """Sample float tracks. Quaternions follow the shortest normalized arc."""
    if len(keys)==1:
        return np.broadcast_to(keys[0,1:],(len(times),keys.shape[1]-1))
    pos = np.clip(times,keys[0,0],keys[-1,0])
    left = np.searchsorted(keys[:,0],pos,side="right")-1
    if stepped:
        return keys[left,1:]
    right = np.minimum(left+1,len(keys)-1)
    span = keys[right,0]-keys[left,0]
    t = (pos-keys[left,0])/np.where(span>0,span,1)
    return _blend(keys[left,1:],keys[right,1:],t,axis)


def rich_values(keys,times):
    """FRichCurve keys store interpolation and arrive/leave tangents in seconds."""
    require(keys.ndim==2 and keys.shape[1]==9 and 0<len(keys) and np.isfinite(keys).all()
            and np.isin(keys[:,0],[0,1,2]).all() and (keys[:,2]==0).all()
            and (np.diff(keys[:,3])>=0).all(), "Scalar curve keys")
    at = np.clip(times,keys[0,3],keys[-1,3])
    left = np.searchsorted(keys[:,3],at,side="right")-1
    a = keys[left]
    b = keys[np.minimum(left+1,len(keys)-1)]
    dt = b[:,3]-a[:,3]
    t = (at-a[:,3])/np.where(dt>0,dt,1)
    cubic = ((2*t-3)*t*t+1)*a[:,4]+((t-2)*t+1)*t*dt*a[:,7]
    cubic += (3-2*t)*t*t*b[:,4]+(t-1)*t*t*dt*b[:,5]
    linear = a[:,4]+(b[:,4]-a[:,4])*t
    return np.where(a[:,0]==2,cubic,np.where(a[:,0]==1,a[:,4],linear))[:,None]


def curves(pkg,raw,start,end,track,times):
    for i,desc in enumerate(raw.get("FloatCurves",{}).get("FloatCurve",())):
        name = desc["Name"]["SmartName"]
        curve = desc["FloatCurve"]["RichCurve"]
        keys = curve["Keys"]["RichCurveKey"]
        require(name and keys and curve["PreInfinityExtrap"]==curve["PostInfinityExtrap"]=="RCCE_Constant",
                "Scalar curve")
        offset = pkg.raw.find(pack("<3B6f",*keys[0]),start,end)
        start = offset+27*len(keys)
        require(offset>=0 and start<=end, "Scalar curve offset")
        rich = np.asarray(keys,dtype=float)
        yield Channel(track+i,name,12,offset,rich[:,3:5],rich_values(rich,times),rich)


def _storage(reader,frames,ids):
    reader.take(16)
    header = reader.read("10B")
    require(header[:6]==(1,0,1,0,0,0) and header[6] in (0,1) and header[7:]==(0,1,0), "Motion format")
    n = len(ids)
    count = reader.count(4*n)
    require(count==4*n, "Motion track offsets")
    offsets = reader.array("<i4",count).reshape(n,4)
    scales = reader.count(2*n)
    if scales:
        require(scales==2*n, "Scale offsets")
        offsets = np.column_stack((offsets,reader.array("<i4",scales).reshape(n,2)))
    require(reader.read("II")== (2,n) and list(reader.array("<i4",n))==ids, "Motion bone IDs")
    curve_start = reader.base+reader.pos
    desc,end = Properties(reader.pkg).parse(curve_start,reader.base+len(reader.raw))
    require(tuple(desc)==("FloatCurves",), "Motion curves")
    reader.take(end-curve_start)
    size = reader.count(64 << 20,1)
    at = reader.take(size)
    require(reader.read("I")== (0,) and reader.pos==len(reader.raw), "Motion data extent")
    data = reader.raw[at:at+size]
    counts = offsets[:,1::2]
    require((counts>0).all() and (counts<=frames).all(), "Motion key count")
    if not header[6]:
        require(np.isin(counts,[1,frames]).all(), "Uniform key count")
    return offsets,data,reader.base+at,bool(header[6]),desc,curve_start,end


def _tracks(skeleton,ids,times,stepped,offsets,data,base,variable):
    at = 0
    frames = len(times)
    for bone,track in zip(ids,offsets):
        for axis,(start,n) in zip((1,6,5),track.reshape(-1,2)):
            start,n = int(start),int(n)
            require(start==at and at+12*n<=len(data), "Motion key span")
            xyz = np.frombuffer(data,"<f4",count=3*n,offset=at).reshape(n,3)
            at += 12*n
            if variable and n>1:
                width = 1 if frames<=255 else 2
                require(at+n*width <= len(data), "Motion key times")
                indices = np.frombuffer(data,"<u"+str(width),count=n,offset=at).astype(int)
                require(indices[0]==0 and indices[-1]==frames-1 and (np.diff(indices)>0).all(), "Motion key order")
                at = (at+n*width+3)&~3
                t = times[indices]
            else:
                t = times[:n]
            require(np.isfinite(xyz).all(), "Motion key values")
            if axis==6:
                length = (xyz*xyz).sum(1)
                require((length<=1.001).all(), "Float96 quaternion")
                xyz = np.column_stack((xyz,np.sqrt(np.maximum(0,1-length))))
            keys = np.column_stack((t,xyz))
            values = xyz if n==frames else interpolate(keys,times,axis,stepped)
            yield Channel(bone,skeleton.names[bone],axis,base+start,keys,values)
    require(at==len(data), "Motion storage coverage")


def sequence(source,pkg,obj):
    props,p = native(pkg,obj)
    skeleton = _linked_skeleton(source,props)
    frames,seconds = props["NumFrames"],props["SequenceLength"]
    ids = [row["BoneTreeIndex"] for row in props["TrackToSkeletonMapTable"]["TrackToSkeletonMap"]]
    require(1<len(ids)<=len(skeleton.names) and len(ids)==len(set(ids))
            and min(ids)>=0 and max(ids)<len(skeleton.names), "Motion tracks")
    require(2<=frames<=12000 and 0<seconds<=180 and len(ids)*frames<=1000000, "Motion timing")
    times = np.linspace(0,seconds,frames,dtype=float)
    reader = Reader(pkg,p,obj.offset+obj.size)
    offsets,data,base,variable,desc,start,end = _storage(reader,frames,ids)
    stepped = props.get("Interpolation")=="EAnimInterpolationType::Step"
    channels = list(_tracks(skeleton,ids,times,stepped,offsets,data,base,variable))
    channels.extend(curves(pkg,desc,start,end,len(skeleton.names),times))
    return Clip(obj.name,skeleton,seconds,frames,channels,stepped)


def _reference(source,pkg,obj,index):
    path = path_for(source,index)
    value = "/Engine/"+path[15:-7] if path.startswith("Engine/Content/") else "/Game/"+path[:-7]
    skeleton = _skeleton(source,path,value+"."+obj.name,pkg)
    channels = []
    for bone,name in enumerate(skeleton.names):
        for axis,delta in ((1,16),(6,0),(5,28)):
            values = skeleton.rest(bone,axis)[None]
            channels.append(Channel(bone,name,axis,skeleton.offset+bone*40+delta,
                                    np.column_stack(([0.],values)),values))
    return Clip(obj.name,skeleton,0,1,channels)


def describe(source,archive,name,index,member=None):
    pkg,obj,_ = select(source,archive,name,index,ANIMATIONS)
    if obj.kind=="AnimMontage":
        from donor_ue_timeline import montage
        return montage(source,pkg,obj,member)
    require(member in (None,obj.name), "Motion member")
    clip = sequence(source,pkg,obj) if obj.kind=="AnimSequence" else _reference(source,pkg,obj,index)
    result = clip.describe([obj.name],obj.name)
    result["reference"] = obj.kind=="Skeleton"
    return result

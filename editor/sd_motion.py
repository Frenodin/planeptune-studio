"""NodeAnm tracks embedded next to the Hyperdevotion model."""
import io
import re
import struct
import numpy as np
from rebirth_motion import region
from donor_motion import sample_tracks,validate
from noire import directory,check


def entries(source,mesh):
    if re.search(r"/c0(?:29|30)a\.pck$",mesh):return
    raw=source.read(mesh)
    for i,name,offset,size,compressed in directory(io.BytesIO(raw),len(raw)):
        if not compressed and re.fullmatch(r"\d+\.anm",name):
            data=region(raw,offset,size)
            if data[:8]==b"AnmName " and data[44:52]==b"NodeAnm ":
                yield name[:-4],data


def read(data,view):
    def u(pos,count):
        return struct.unpack("<%dI"%count,region(data,pos,4*count))
    size,_,nodes,arrays=u(52,4)
    check(1<=nodes<=192 and 1<=arrays<=4096 and 44+size<=len(data),"NodeAnm bounds")
    ids=u(68,nodes)
    base=68+4*nodes
    table=base+368*nodes
    offsets=[56+i for i in u(table,arrays)]+[44+size]
    check(offsets[0]>=table+arrays*4 and len(set(ids))==nodes and max(ids)<len(view["bones"]),"NodeAnm nodes")
    data_arrays=[]
    for p,end in zip(offsets,offsets[1:]):
        count,=u(p,1)
        check(1<=count<=65536 and p+12+4*count==end,"NodeAnm data")
        values=np.frombuffer(data,"<f4",count=count,offset=p+12)
        check(np.isfinite(values).all(),"NodeAnm values")
        data_arrays.append(values)
    names={"root":"root","Spine":"spine_02","Neck":"head"}
    for side in ("R_","L_"):
        for label in ("shoulder_sub","arm","elbow","hand","leg_01","leg_02","foot"):
            names[side+label]=side+{"shoulder_sub":"shoulder","foot":"foot_01"}.get(label,label)
    bones=[names.get(name,"SD_"+name) for name in view["bones"]]
    parents=[view["parents"][i] for i in range(len(bones))]
    mesh=dict(bones=bones,parents=parents,rest=np.repeat(np.eye(4)[None],len(bones),axis=0))
    tracks={}
    duration=0
    for i,node in enumerate(ids):
        if view["bones"][node] not in names:continue
        row=u(base+368*i,92)
        axes={}
        for axis,start in enumerate((29,36,43)):
            if not row[0]&(16<<axis):continue
            ti,vi=row[start+3:start+5]
            check(max(ti,vi)<arrays,"NodeAnm references")
            t,v=data_arrays[ti],data_arrays[vi]
            check(len(t)==len(v) and t[0]>=0 and (np.diff(t)>0).all() and t[-1]<=60,"NodeAnm timing")
            axes[axis]=(t,v)
            duration=max(duration,float(t[-1]))
        tracks[bones[node]]=axes
    check(0<duration<=60,"NodeAnm duration")
    frames=np.arange(round(duration*30)+1)/30
    channels={}
    for name in set(names.values()):
        axes=tracks.get(name,{})
        channels[name]={i+2:(np.interp(frames,*axes[i]) if i in axes else np.zeros(len(frames)))[:,None]
                        for i in range(3)}
    return mesh,1/30,frames,channels


def build_motion(source,form,view,target,selection):
    for key,data in entries(source,form["mesh"]):
        if key==selection:
            mesh,*tracks=read(data,view)
            clip=sample_tracks(mesh,target,*tracks)
            validate(clip)
            return clip
    raise ValueError("NodeAnm selection")

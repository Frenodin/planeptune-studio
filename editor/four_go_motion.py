"""Cooked 4GO AnimSequence, constant key spacing, Float96NoW."""
import struct
import re
import numpy as np
from four_go import check,ii,Package
from four_go_mesh import decode,ALIASES
from pssg_motion import rotation
from donor_motion import sample_tracks,validate


def sequence(b,skeleton):
    a=Package(b)
    check("AnimSequence" in a.names and "/Game/"+skeleton[:-7] in a.names,"animation skeleton")
    p=a.start
    tags={}
    while a.name(ii(b,p))!="None":
        key=a.name(ii(b,p))
        kind=a.name(ii(b,p+8))
        size=ii(b,p+16)
        p+=25+{"ArrayProperty":8,"BoolProperty":1,"StructProperty":24}.get(kind,0)
        check(size>=0 and p+size<=len(b),"property")
        tags[key]=p
        p+=size
    check({"NumFrames","SequenceLength","Skeleton"}<=tags.keys(),"sequence")
    count=ii(b,tags["NumFrames"])
    length=struct.unpack_from("<f",b,tags["SequenceLength"])[0]
    check(2<=count<=3600 and .008<=length/(count-1)<=1 and length<=60,"timing")
    p+=8
    check(b[p+26:p+30]==b"\0\0\1\0","compression")
    n=ii(b,p+30)//4
    check(16<=n<=256 and 4*n==ii(b,p+30),"track count")
    offsets=np.frombuffer(b,dtype="<i4",count=4*n,offset=p+34).reshape(-1,4)
    p+=34+16*n
    check(ii(b,p) in (0,2*n),"scale keys")
    p+=4+4*ii(b,p)
    check(ii(b,p)==2 and ii(b,p+4)==n,"track table")
    ids=np.frombuffer(b,dtype="<i4",offset=p+8,count=n)
    check(min(ids)>=0 and len(set(ids))==n,"bone IDs")
    p+=8+4*n
    check(a.name(ii(b,p))=="FloatCurves","curve array")
    p+=33+ii(b,p+16)
    check(a.name(ii(b,p))=="None" and ii(b,p+8)==len(b)-p-20,"compressed bytes")
    data=memoryview(b)[p+12:-8]
    for col in (0,2):
        pos,keys=offsets[:,col:col+2].astype(np.int64).T
        check((pos>=0).all() and np.isin(keys,[1,count]).all() and
              (pos+12*keys<=len(data)).all(),"track bounds")
    return length/(count-1),count,ids,offsets,data


def entries(source,mesh):
    k=mesh.split("/")[1]
    prefix=f"motion/pl_{k[0]}/pl_{k}/pl_{k}_"
    for path in sorted(source.rows,key=lambda p:not p.endswith("_ntrl00.uasset")):
        if path.startswith(prefix) and re.fullmatch(r"[a-zA-Z0-9_]*\d\.uasset",path[len(prefix):]):
            try:
                seq=sequence(source.read(path),mesh[:-7]+"_Skeleton.uasset")
            except (ValueError,struct.error):
                continue
            yield path[len(prefix):-7],seq


def build_motion(source,form,view,target,selection):
    mesh=form["mesh"]
    for key,(dt,count,ids,offsets,data) in entries(source,mesh):
        if selection!=key:continue
        sk,bones,parents,pose,*_=decode(source.read(mesh))
        check(sk==mesh[:-7]+"_Skeleton.uasset" and max(ids)<len(bones),"reference pose")
        swap=np.eye(3)[[0,2,1]]
        rest=swap@rotation(pose[:,:4])@swap.T
        for i,p in enumerate(parents):
            if p>=0:rest[i]=rest[p]@rest[i]
        names=[ALIASES.get(b,"ue_"+b) for b in bones]
        channels={}
        for i,(_,_,offset,n) in zip(ids,offsets):
            xyz=np.frombuffer(data,dtype="<f4",count=3*int(n),offset=int(offset)).reshape(n,3).astype(float)
            w=np.sqrt(np.maximum(0,1-(xyz*xyz).sum(1)))
            channels[names[i]]={"matrix":swap@rotation(np.c_[xyz,w])@swap.T}
        result=sample_tracks(dict(bones=names,parents=parents,rest=rest),target,dt,range(count),channels)
        validate(result)
        return result
    raise ValueError("4GO motion selection")

"""Virtual Stars MPK. Two extra roots precede the MDL hierarchy."""
import struct
import numpy as np
from virtual_stars import check
from virtual_stars_mesh import alias
from pssg_motion import rotation
from donor_motion import sample_tracks,validate
from rebirth_rig import MAP


def archive(source,mesh):
    code=int(mesh.split("/")[2][1:])
    a={910:7,920:9}.get(code,54)
    source.register(a)
    i=next((k for (idx,k),v in source.labels.items() if idx==a and v==mesh),None)
    if i is None:return
    rows=source.table(a)[1]
    j=next((k for k in range(i+1,len(rows)) if rows[k][2]=="mpk"),None)
    if j is None:return
    source.labels[a,j]=f"MPK/{a}/{j}"
    raw=source.read(a,i,"mdl")
    t,p,n=struct.unpack_from("<3I",raw)
    check(16<=n<=512 and 52+t+p+64*n<=len(raw),"MDL hierarchy")
    data=source.read(a,j,"mpk")
    count,h,end=struct.unpack_from("<III",data)
    if not (2<=count<=2048 and h==8+4*count and h+28*n<=end<len(data)
            and struct.unpack_from("<H",data,h+1)[0]==n+1):return
    rest=np.frombuffer(data,"<f4",count=n*7,offset=end-n*28).reshape(n,7).astype(float)
    ref=np.frombuffer(raw,"<f4",count=n*16,offset=52+t+p).reshape(n,16)
    if not np.allclose(rest[:,:3],ref[:,8:11],atol=.00001):return
    offsets=struct.unpack_from(f"<{count+1}I",data,4)
    check(offsets[-1]==len(data),"MPK length")
    for number,(p,q) in enumerate(zip(offsets[1:],offsets[2:]),1):
        check(end<=p<q<=len(data) and q>=p+8,"MPK clip")
        frames,total=struct.unpack_from("<II",data,p)
        if 2<=frames<=1800 and total==frames*(n+2)*10:
            yield f"{number:03}",(memoryview(data)[p+8:q],frames,rest)


def entries(source,mesh):
    yield from archive(source,mesh)


def angles(raw,count,n):
    # Three coordinates, azimuth/elevation/turn, unused W and scale.
    result=np.empty((n,count,3))
    p=0
    for i in range(-2,n):
        for j in range(10):
            check(p+4<=len(raw),"MPK channel")
            size=struct.unpack_from("<I",raw,p)[0]
            p+=4
            if j==6:
                check(size==0,"MPK rotation mode")
                continue
            check(size in (2,count+1) and p+size*4<=len(raw),"MPK keys")
            frames,fmt=struct.unpack_from("<HH",raw,p)
            check(frames==count and fmt==(4 if size==2 else 8),"MPK encoding")
            if i>=0 and 3<=j<6:
                result[i,:,j-3]=np.frombuffer(raw,"<f4",count=size-1,offset=p+4)
            p+=4*size
    check(p==len(raw) and np.isfinite(result).all(),"MPK length")
    return result


def spherical(keys):
    x,y,a=keys.T*np.pi
    r=np.cos(y)*np.sin(a)
    return rotation(np.stack([np.cos(x)*r,np.sin(y)*np.sin(a),np.sin(x)*r,np.cos(a)],axis=1))


def build_motion(source,form,view,target,selection):
    for key,(raw,count,rest) in entries(source,form["mesh"]):
        if key!=selection:continue
        bones=view["bones"]
        check(len(rest)==len(bones),"MPK rig")
        keys=angles(raw,count,len(bones))
        names=[f"vs_{i}" for i in range(len(bones))]
        for name in MAP:
            candidates=[i for i,b in enumerate(bones) if alias(b)==name]
            if candidates:
                i=min(candidates,key=lambda i:("rot_" in bones[i] or "trans_" in bones[i],i))
                names[i]=name
        rig=dict(bones=names,parents=view["parents"],rest=rotation(rest[:,3:]))
        channels={name:{"matrix":spherical(row)} for name,row in zip(names,keys)}
        result=sample_tracks(rig,target,1/30,range(count),channels)
        validate(result)
        return result
    raise ValueError("MPK motion selection")

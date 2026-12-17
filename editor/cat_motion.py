"""TMO0 skeletal rotations from Action U / MegaTagmension motion CAT files."""
import io
import re
from struct import unpack_from
import numpy as np
from action_u import directory,require
from action_u_mesh import joint_labels
from donor_motion import sample_tracks,validate
from rebirth_motion import region


def header(data):
    h=unpack_from("<16I",region(data,0,64))
    if data[:4]==b"tmo1":
        require(h[1:3]==(16,1) and h[4]==1,"TMO1")
        h=(*h[:2],1,1,h[5],*h[6:10],*h[10:15])
    else:require(data[:4]==b"tmo0" and h[1]==12 and h[2] in (0,1) and h[3]==1,"TMO0 type")
    last,count=unpack_from("<HH",region(data,h[4],4))
    ids,curves,table,n,start=h[9:14]
    require(0<last<3600 and 1<=count<=256 and curves==count*9 and
            64<=ids and ids+4*count<=h[4]<table and table+12*curves<=start and
            start+n*(8 if h[2] else 4)<=len(data),"TMO0 bounds")
    hashes=unpack_from("<%dI"%count,region(data,ids,4*count))
    require(len(set(hashes))==count and joint_labels().keys()<=set(hashes),"TMO0 skeleton")
    return last,hashes,table,n,start,h[2]


def entries(source,mesh):
    ninja=re.fullmatch(r"mdl/tmd/pl(\d{3})_[^/]+\.tmd2",mesh)
    if ninja:
        path=f"mot/act{ninja[1]}.tactpkg"
        raw=source.read(path)
        require(raw.startswith(b"actmng_pkg"),path)
        positions=[m.start() for m in re.finditer(b"tmo1"+bytes((16,0,0,0,1,0,0,0)),raw)]
        for i,(p,end) in enumerate(zip(positions,positions[1:]+[len(raw)])):
            part=memoryview(raw)[p:end]
            try:header(part)
            except ValueError:continue
            yield f"{i:03}",part
        return
    match=re.fullmatch(r"(?:cos/|chara/\d+/)([ng]\d\d)[^/]*\.cat",mesh)
    if not match:return
    path=f"motion/{match[1]}_mot.cat"
    if not (source.root/path).is_file():return
    raw=source.read(path)
    for kind,i,p,length in directory(io.BytesIO(raw),len(raw)):
        if kind!=2:continue
        part=region(raw,p,length)
        try:header(part)
        except ValueError:continue
        yield f"{i:03}",part


def tracks(data):
    last,ids,table,n,start,wide=header(data)
    dt=1/60
    frames=np.arange(last+1)
    dtype=np.dtype([("time","<u2"),("pad","<u2"),("value","<f4")]) if wide else np.dtype([("time","<u2"),("value","<i2")])
    keys=np.frombuffer(data,dtype=dtype,offset=start,count=n)
    channels={}
    labels=joint_labels()
    if data[:4]==b"tmo1":
        from ninja_mesh import labels as ninja_labels
        from rebirth_rig import MAP
        labels={key:name for key,name in zip(ids,ninja_labels(ids)) if name in MAP}
    for code,name in labels.items():
        j=ids.index(code)
        curves={}
        for i in range(3):
            off,size=unpack_from("<II",data,table+(j*9+3+i)*12)
            require(off+size<=n,"TMO0 curve")
            if size:
                part=keys[off:off+size]
                times=part["time"].astype(int)
                values=part["value"].astype(float)
                require(times[-1]<=last and (np.diff(times)>0).all() and np.isfinite(values).all(),"TMO0 times")
                angles=values if wide else values*(np.pi/32767)
                deg=np.degrees(np.interp(frames,times,np.unwrap(angles)))
            else:deg=np.zeros(len(frames))
            curves[2+i]=deg[:,None]
        channels[name]=curves
    return dt,frames*dt,channels


def build_motion(source,form,view,target,selection):
    for key,part in entries(source,form["mesh"]):
        if key==selection:
            result=sample_tracks(view,target,*tracks(part))
            validate(result)
            return result
    raise ValueError("TMO0 selection")

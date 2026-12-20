"""VIIR Gx motion archives linked by the CSH base pose and MDLX hierarchy."""
import re
import struct
import numpy as np
from viir import check,payload
from viir_names import key
from pssg_motion import rotation


def spherical(keys):
    # Azimuth is in XY. Elevation is measured towards Z. The standalone
    # facial clips keep all mapped body joints in the authored bind pose.
    x,y,a = keys.T*np.pi
    r = np.cos(y)*np.sin(a)
    return rotation(np.stack([np.cos(x)*r,np.sin(x)*r,np.sin(y)*np.sin(a),np.cos(a)],axis=1))


def directory(data):
    """The first offset is the bind pose. Subsequent offsets index the clips."""
    check(len(data)>=12,"MPK header")
    count,h,end = struct.unpack_from("<3I",data)
    check(1<=count<=2048 and h==8+4*count and h+4<=end<=len(data),"MPK counts")
    version,bones = struct.unpack_from("<BH",data,h)
    n = bones-1
    check(version==1 and 1<=n<=512 and 34<=end-h-33*n<=37,"MPK skeleton")
    offsets = struct.unpack_from(f"<{count+1}I",data,4)
    check(offsets[-1]==len(data),"MPK length")
    clips = []
    for p,q in zip(offsets[1:],offsets[2:]):
        check(end<=p and p+8<=q<=len(data),"MPK clip range")
        frames,total = struct.unpack_from("<II",data,p)
        check(1<=frames<=65535 and total==frames*(n+2)*10,"MPK frames")
        clips.append((p+8,q,frames))
    return n,h,end,clips


def sections(count):
    # SVM is limited to 60 s at 30 Hz. Keep each consecutive frame once,
    # including a last frame that would otherwise form a one-frame segment.
    start = 0
    while start < count:
        end = min(start+1800,count)
        if end+1==count:
            end -= 1
        yield start,end
        start = end


def reference(source,mesh):
    from viir_mesh import hierarchy
    stem,ext = mesh.rsplit(".",1)
    j = source.find(55,ext,key(stem))
    check(j is not None and source.label(55,j)==mesh,"MPK actor")
    raw = source.peek(55,j,262144)
    t,p,n = struct.unpack_from("<III",raw)
    rig = hierarchy(raw,t,p,n)
    ref = np.frombuffer(raw,"<f4",count=n*16,offset=44+t+p).reshape(n,16)
    return rig,ref[:,4:7]


def compatible(data,n,h,end,rig,ref):
    if len(rig["bones"])!=n:
        return False
    parents = [struct.unpack_from("<H",data,h+4+3*k)[0]-1 for k in range(n)]
    if parents!=rig["parents"]:
        return False
    rest = np.frombuffer(data,"<f4",count=n*7,offset=end-n*28).reshape(n,7)
    if not np.isfinite(rest).all():
        return False
    # Some outfits move only a locator for an accessory or the cursor.
    different = np.flatnonzero(np.max(np.abs(rest[:,:3]-ref),axis=1)>1.e-5)
    return all(re.fullmatch(r"LOC_(?:CUR|A0[1-4])",rig["bones"][i]) for i in different)


def selections(j,names,clips):
    check(len(names)==len(clips)+1,"MPK names")
    for number,(p,q,count) in enumerate(clips,1):
        if count<2:
            continue
        label = re.sub(r"[^a-zA-Z0-9_-]","_",names[number])
        base = f"{j:05}-{number:03}-{label}"
        for part,(start,end) in enumerate(sections(count),1):
            name = base if count<=1800 else f"{base}-part{part:02}"
            yield name,(p,q,count,start,end)


def entries(source,mesh):
    source.register(55)
    rig,ref = reference(source,mesh)
    actor = mesh.split("/")[2]
    archive,rows = source.table(55)
    # Listing is independent from the files recorded in an import receipt.
    with source.path(archive).open("rb") as f:
        for (i,j),(_,code,names) in source.groups.items():
            if i!=55 or code!=actor:
                continue
            data = payload(f,rows[j])
            n,h,end,clips = directory(data)
            if compatible(data,n,h,end,rig,ref):
                yield from selections(j,names,clips)


def tracks(data,bones,clip):
    p,q,count,start,end = clip
    check(0<=start and 2<=end-start<=1800 and end<=count and q<=len(data),"MPK section")
    channels = {}
    for i in range(-2,len(bones)):
        name = bones[i] if i>=0 else None
        values = np.empty((end-start,6))
        for axis in range(10):
            check(p+4<=q,"MPK channel")
            size, = struct.unpack_from("<I",data,p)
            p += 4
            if axis==6:
                check(not size,"MPK rotation mode")
                continue
            check(size in (2,count+1) and p+size*4<=q,"MPK keys")
            length,fmt = struct.unpack_from("<HH",data,p)
            check(length==count and fmt==(4 if size==2 else 8),"MPK encoding")
            if axis<6:
                values[:,axis] = np.frombuffer(data,"<f4",1 if size==2 else end-start,
                                               p+4+(0 if size==2 else start*4))
            p += 4*size
        check(np.isfinite(values).all(),"MPK values")
        if name is not None:
            channels[name] = {"matrix":spherical(values[:,3:])}
            if name in ("point","root"):
                channels[name][1] = values[:,:3]
    check(p==q,"MPK track length")
    return channels


def build_motion(source,form,view,target,selection):
    from donor_motion import sample_tracks,validate
    source.register(55)
    check(isinstance(selection,str) and re.match(r"^\d{5}-",selection),"MPK selection")
    j = int(selection[:5])
    check((55,j) in source.groups,"MPK group")
    csh,code,names = source.groups[55,j]
    actor = form.get("motionMesh",form["mesh"])
    check(code==actor.split("/")[2],"MPK character")
    from viir_names import clips as labels
    check(labels(source.read(55,csh,"csh"))==names,"MPK labels")
    data = source.read(55,j,"mpk")
    n,h,end,clips = directory(data)
    rig,ref = reference(source,actor)
    if actor!=form["mesh"]:
        # An alternative body can have a different skirt or hair hierarchy.
        # Translate the original clip through that actor's authored rig.
        from viir_mesh import hierarchy,canonical
        stem,ext = actor.rsplit(".",1)
        raw = source.read(55,source.find(55,ext,key(stem)),ext)
        view = hierarchy(raw,*struct.unpack_from("<3I",raw),bind=True)
        view["bones"] = canonical(view["bones"],view["parents"])
    check(compatible(data,n,h,end,rig,ref) and n==len(view["bones"])
          and rig["parents"]==view["parents"],"MPK bind pose")
    selected = dict(selections(j,names,clips)).get(selection)
    check(selected is not None,"MPK clip")
    channels = tracks(data,view["bones"],selected)
    result = sample_tracks(view,target,1/30,range(selected[-1]-selected[-2]),channels)
    validate(result)
    return result

"""Virtual Stars MPK. Two extra roots precede the MDL hierarchy."""
import re
import struct
import numpy as np
from virtual_stars import check
from virtual_stars_mesh import alias
from pssg_motion import rotation
from donor_motion import sample_tracks,validate
from rebirth_rig import MAP


def names_for(bones):
    """Give each SvS joint one source track, preferring the principal joint over twists."""
    result = [f"vs_{k}" for k in range(len(bones))]
    for target in MAP:
        candidates = [k for k,name in enumerate(bones) if alias(name)==target]
        if candidates:
            def priority(k):
                name = bones[k]
                return any(t in name for t in ("rot_","trans_","_sub_","_Wing","_hip_")),k
            result[min(candidates,key=priority)] = target
    point = next((k for k,n in enumerate(bones) if n.startswith(("ID_BDBone_point_","BDB_CE_rootbone_"))),0)
    if result[point].startswith("vs_"):
        result[point] = "point"
    return result


def rig(source,mesh):
    from virtual_stars_index import namespace,key
    from virtual_stars_mesh import skeleton
    code = int(mesh.split("/")[2][1:])
    i = {910:7,920:9}.get(code,54)
    source.register(i)
    j = source.find(i,"mdl",key(namespace(i)+mesh.removesuffix(".mdl")))
    check(j is not None and source.label(i,j)==mesh,"MPK actor")
    raw = source.read(i,j,"mdl")
    t,p,n = struct.unpack_from("<3I",raw)
    off = 52+t+p
    check(16<=n<=512 and off+192*n<=len(raw),"MPK hierarchy")
    bones = raw[52:52+t].rstrip(b"\0").decode("ascii").split("\0")
    parents,_ = skeleton(raw,off,n,bones)
    local = np.frombuffer(raw,"<f4",count=n*16,offset=off).reshape(n,16)
    attrs = np.frombuffer(raw,"<f4",count=n*16,offset=off+64*n).reshape(n,4,4)
    rest = np.repeat(np.eye(4)[None],n,axis=0)
    rest[:,:3,:3] = (attrs[:,:3,:3].transpose(0,2,1)@rotation(local[:,4:8].astype(float)))*local[:,None,11:14]
    rest[:,:3,3] = local[:,8:11]
    for k,parent in enumerate(parents):
        if parent>=0:
            rest[k] = rest[parent]@rest[k]
    check(np.isfinite(rest).all() and np.allclose(np.linalg.det(rest),1,atol=.002),"motion rest")
    return dict(bones=names_for(bones),original=bones,parents=parents,rest=rest,positions=local[:,8:11],actor=code,
                archive=i,member=j)


def compatible(raw,n,h,end,model):
    if n!=len(model["bones"]):
        return False
    positions = np.frombuffer(raw,"<f4",count=n*7,offset=end-n*28).reshape(n,7)[:,:3]
    if not np.isfinite(positions).all():
        return False
    differences = np.max(abs(positions-model["positions"]),axis=1)
    for k,bone in enumerate(model["original"]):
        parent = struct.unpack_from("<H",raw,h+4+3*k)[0]-1
        if not (-1<=parent<k):
            return False
        # The patch rig can relocate its unweighted accessory anchors.
        if bone.startswith("LOC_"):
            continue
        if parent!=model["parents"][k]:
            return False
        # Neptune's event skeleton has a slightly different centre and twists.
        tol = .033 if model["actor"]==510 and ("elbowtrans_" in bone or "_CE_center_" in bone) else .0001
        if differences[k]>tol:
            return False
    return True


def selections(i,j,labels,spans,n):
    from viir_motion import sections
    check(len(labels)==len(spans)+1,"MPK clip names")
    for number,(p,q,count,actual) in enumerate(spans,1):
        if actual!=n or count<2:
            continue
        title = re.sub(r"[^a-zA-Z0-9_-]","_",labels[number])
        key = f"{i:03}-{j:05}-{number:03}-{title}"
        for part,(start,end) in enumerate(sections(count),1):
            name = key if count<=1800 else f"{key}-part{part:02}"
            yield name,(p,q,count,start,end)


def groups(source,model,only=None):
    order = [model["archive"],1,2,6,7,8,9,10,54]
    code = f'C{model["actor"]:03}'
    for i in dict.fromkeys(order):
        if i not in source.archives or only is not None and only!=i:
            continue
        source.register(i)
        rows = source.table(i)[1]
        for (arc,j),(csh,actor,labels) in source.groups.items():
            # Towa's alternate outfits include their own Gx banks. The clips
            # still identify C910 and pass the same parent and bind checks.
            outfit = (code=="C910" and i==8 and actor in ("C915","C916")
                      and len(labels)>1 and labels[1].endswith("_C910"))
            if arc!=i or not (actor==code or outfit):
                continue
            yield i,j,csh,labels
            # A few authored variations have a shared or absent second list.
            if j+1<len(rows) and rows[j+1][2]=="mpk" and (i,j+1) not in source.groups:
                yield i,j+1,csh,labels


def choices(source,model,only=None):
    from virtual_stars_data import directory
    from viir_names import clips
    from virtual_stars import inflate
    for i,j,csh,labels in groups(source,model,only and only[0]):
        if only and only!=(i,j):
            continue
        archive,rows = source.table(i)
        if only:
            check(clips(source.read(i,csh,"csh"))==labels,"MPK list changed")
            data = source.read(i,j,"mpk")
        else:
            # Browsing the list must not add every compressed clip to an import receipt.
            off,length,_,size,*_ = rows[j]
            check(144<length<=32<<20 and size<=32<<20,"MPK size")
            with source.path(archive).open("rb") as stream:
                stream.seek(off)
                data = inflate(stream.read(length),b"mpk",size)
        n,h,end,spans = directory(data)
        if not compatible(data,n,h,end,model):
            continue
        if len(labels)!=len(spans)+1:
            check((i,j) not in source.groups,"MPK clip count")
            labels = [labels[0]]+[f"MPK_{k+1:03}" for k in range(len(spans))]
        yield data,list(selections(i,j,labels,spans,n))


def entries(source,mesh):
    model = rig(source,mesh)
    for _,options in choices(source,model):
        yield from options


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
    from viir_motion import spherical as decode
    return decode(keys)


def build_motion(source,form,view,target,selection):
    from viir_motion import tracks
    mesh = form.get("motionMesh",form["mesh"])
    model = rig(source,mesh)
    check(isinstance(selection,str),"MPK key")
    if mesh==form["mesh"]:
        check(model["original"]==view["bones"] and model["parents"]==view["parents"],"MPK rig")
    legacy = re.fullmatch(r"\d{3}",selection)
    if legacy:
        # Keep older projects' three-digit clip keys for the initial MPK.
        i = model["archive"]
        rows = source.table(i)[1]
        j = next((k for k in range(model["member"]+1,len(rows)) if rows[k][2]=="mpk"),-1)
    else:
        match = re.match(r"^(\d{3})-(\d{5})-",selection)
        check(match,"MPK selection")
        i,j = map(int,match.groups())
    for data,options in choices(source,model,(i,j)):
        for name,span in options:
            if name==selection or legacy and name[10:13]==selection and span[-2]==0:
                channels = tracks(data,model["bones"],span)
                result = sample_tracks(model,target,1/30,range(span[-1]-span[-2]),channels)
                validate(result)
                return result
    raise ValueError("Virtual Stars · MPK motion selection")

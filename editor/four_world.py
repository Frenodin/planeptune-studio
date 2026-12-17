"""4GO PC · static actors in cooked maps. UE centimetres -> Y-up metres."""
import re
import struct
from four_go import Package,check,ii,texture
from classic_world import cell,np,png


def entries(p):
    b=p.raw
    count,offset=struct.unpack_from("<ii",b,57)
    check(0<count<=65536 and p.table+28*p.count<=offset and offset+72*count==ii(b,73)<=p.start,"exports")
    for j in range(count):
        typ,_,owner,idx,num,flag,size,start=struct.unpack_from('<8i',b,offset+j*72)
        check(-p.count<=typ<=count and p.start<=start<=start+size<=len(b),"export")
        if typ<0:yield p.name(ii(b,p.table+28*(-1-typ)+20)),start,size


def imports(p):
    for j in range(p.count):
        off=p.table+28*j
        kind=p.name(ii(p.raw,off+8))
        parent=ii(p.raw,off+16)
        if -p.count<=parent<0:
            ref=p.table+28*(-1-parent)+20
            package=p.name(ii(p.raw,ref))
            number=ii(p.raw,ref+4)
            if number>0:package+="_"+str(number-1)
            if package.startswith("/Engine/BasicShapes/"):package="/Game/Engine/Content/"+package[8:]
            if package.startswith("/Game/"):yield -1-j,kind,package[6:]+".uasset"


def props(p,e):
    b=p.raw
    pos=e[-2]
    end=pos+e[-1]
    result={}
    while pos+8<=end:
        name=p.name(ii(b,pos))
        if name=="None":return result,pos+8
        typ=p.name(ii(b,pos+8))
        size=ii(b,pos+16)
        pos+=24+dict(StructProperty=24,BoolProperty=1,ByteProperty=8,EnumProperty=8,ArrayProperty=8).get(typ,0)
        check(pos<end and b[pos]==0 and 0<=size<=end-pos-1,"property "+name)
        pos+=1
        result[name]=b[pos:pos+size] if typ!="BoolProperty" else b[pos-2:pos-1]
        pos+=size
    raise ValueError("4GO · properties")


def refs(b):
    n=ii(b,0)
    check(0<=n<=1024 and len(b)==4+4*n,"materials")
    return struct.unpack_from("<"+str(n)+"i",b,4)


def static(p):
    e=next(v for v in entries(p) if v[0]=="StaticMesh")
    a,z=props(p,e)
    materials={i:path for i,t,path in imports(p)}
    slots=[materials.get(k) for k in refs(a["Materials"])]
    b=p.raw[z:e[-2]+e[-1]]
    count=ii(b,44)
    v=52+28*count
    check(0<count<=1024 and v+16<=len(b),"sections")
    stride,n,step,num=struct.unpack_from("<4I",b,v)
    check(stride==step==12 and 0<n==num<=2000000,"LOD0 positions")
    xyz=np.frombuffer(b,"<f4",3*n,v+16).reshape(n,3)
    u=v+16+n*12+2
    channels,stride,num,hp,fp,step,copies=struct.unpack_from("<7I",b,u)
    tangent=16 if hp else 8
    check(1<=channels<=8 and stride==step==tangent+channels*(8 if fp else 4) and num==copies==n,"LOD0 vertices")
    raw=np.frombuffer(b,"u1",n*stride,u+28).reshape(n,stride)
    normal=raw[:,tangent//2:tangent].copy().view("<i2" if hp else "u1")[:,:3]
    normal=normal/32767 if hp else normal/127.5-1
    uv=raw[:,tangent:tangent+(8 if fp else 4)].copy().view("<f4" if fp else "<f2").astype(float)
    pos=u+28+n*stride+2
    width,amount=struct.unpack_from("<2I",b,pos)
    pos+=8
    if amount:
        check(amount==n and width==4 and struct.unpack_from("<2I",b,pos)==(4,n),"vertex colour")
        pos+=8+n*4
    wide,element,length=struct.unpack_from("<3I",b,pos)
    size=4 if wide else 2
    check(wide<=1 and element==1 and 0<length<=len(b)-pos-12 and length%(3*size)==0,"LOD0 index buffer")
    f=np.frombuffer(b,"<u"+str(size),length//size,pos+12)
    check(f.max()<n,"vertex index")
    parts={}
    for j in range(count):
        slot,q,total,lo,hi=struct.unpack_from("<5I",b,48+28*j)
        check(slot<len(slots) and q+total*3<=len(f) and lo<=hi<n,"section range")
        if total:parts.setdefault(slot,[]).append(f[q:q+total*3].reshape(-1,3)[:,::-1])
    check(parts and np.isfinite(xyz).all() and np.isfinite(uv).all(),"mesh")
    return dict(vertices=xyz[:,[0,2,1]]*.01,normals=normal[:,[0,2,1]],uv=uv,
                parts={k:np.concatenate(f) for k,f in parts.items()}),slots


def transform(a):
    def vec(name,d=0):
        return struct.unpack("<3f",a[name]) if name in a else (d,d,d)
    pitch,yaw,roll=np.radians(vec("RelativeRotation"))
    cp,cy,cr=np.cos([pitch,yaw,roll])
    sp,sy,sr=np.sin([pitch,yaw,roll])
    mat=np.eye(4)
    mat[:3,3]=np.array(vec("RelativeLocation"))*.01
    mat[:3,:3]=np.array([[cp*cy,sr*sp*cy-cr*sy,-cr*sp*cy-sr*sy],
                         [cp*sy,sr*sp*sy+cr*cy,-cr*sp*sy+sr*cy],
                         [sp,-sr*cp,cr*cp]])*vec("RelativeScale3D",1)
    check(np.isfinite(mat).all(),"transform")
    return mat[[0,2,1,3]][:,[0,2,1,3]]


def diffuse(s,path):
    visited=set()
    while path and path not in visited and len(visited)<12:
        visited.add(path)
        links=list(imports(Package(s.read(path))))
        candidates=[k for _,t,k in links if t=="Texture2D" and
            not re.search(r"_(nm\d*|n|ao|hm|rg|hl)(?:_|\.)|noise|NormalBase",k,re.I)]
        if candidates:
            for candidate in candidates:
                try:return png(texture(s.read(candidate)))
                except ValueError:continue
            raise ValueError(path)
        path=next((k for _,t,k in links if t in ("MaterialInstanceConstant","Material")),None)


def section(s,path):
    objects,images,meta=cell(s,path)
    p=Package(s.read(path))
    paths={k:name for k,t,name in imports(p)}
    batches={}
    for e in entries(p):
        if e[0]!="StaticMeshComponent":continue
        a,_=props(p,e)
        if "StaticMesh" not in a or a.get("bVisible")==b"\0":continue
        mesh=paths.get(ii(a["StaticMesh"],0))
        if not mesh:
            meta["skipped"].append("StaticMeshComponent "+str(e[1]))
            continue
        overrides=tuple(paths.get(k) for k in refs(a.get("OverrideMaterials",bytes(4))))
        batches.setdefault((mesh,overrides),[]).append(transform(a))
    for (name,overrides),matrices in batches.items():
        try:obj,slots=static(Package(s.read(name)))
        except (ValueError,KeyError,StopIteration,struct.error) as error:
            meta["skipped"].append(name+" "+str(error))
            continue
        obj["instances"]=np.asarray(matrices)
        names={}
        for slot in obj["parts"]:
            ref=(slot<len(overrides) and overrides[slot]) or slots[slot] or name
            if ref not in images:
                try:images[ref]=diffuse(s,ref)
                except (ValueError,KeyError,struct.error):
                    images[ref]=None
                    meta["missing"].append(ref)
            names[slot]=ref
        objects.append((name,obj,names))
    return objects,images,meta


def cells(s,asset):
    path=asset.split("#")[0]
    m=re.fullmatch(r"bg/Maps/map(\d{2})_(\d{2})\.umap",path)
    check(m and path in s.rows and asset in (path,path+"#"+str(s.rows[path][0])),"selection")
    code,area=m.groups()
    sections=sorted(k for k in s.rows if re.fullmatch(fr"bg/Maps/map{code}_(\d{{2}})\.umap",k))
    return code,area,((k[-7:-5],section(s,k)) for k in sections)

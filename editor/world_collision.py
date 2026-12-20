"""Collision layers for .svsworld. Local float32 positions + triangle indices + affine instances."""
import base64
import hashlib
import io
import re
import struct
from donor_world import Image,np,check

LIMIT=128<<20


def collider(v,f,poses=None):
    v=np.asarray(v,dtype="<f4")
    f=np.asarray(f)
    poses=np.asarray([np.eye(4)] if poses is None else poses,dtype="<f4")
    check(v.ndim==2 and v.shape[1]==3 and np.isfinite(v).all() and f.ndim==2 and f.shape[1]==3
          and f.dtype.kind in "iu" and poses.ndim==3 and poses.shape[1:]==(4,4)
          and np.isfinite(poses).all() and np.allclose(poses[:,3],[0,0,0,1]),"collision data")
    if not f.size:return
    check(0<=f.min() and f.max()<len(v),"collision index")
    faces=[]
    for start in range(0,len(f),65536):
        part=f[start:start+65536]
        a,b,c=v[part].transpose(1,0,2)
        cross=np.cross(b-a,c-a)
        faces.append(part[np.sum(cross*cross,axis=1)>1.e-16])
    f=np.concatenate(faces)
    poses=poses[np.abs(np.linalg.det(poses[:,:3,:3]))>1.e-12]
    if not f.size or not poses.size:return
    used,idx=np.unique(f.reshape(-1),return_inverse=True)
    return v[used],idx.astype("<u4").reshape(-1,3),poses


def pack(groups):
    b=bytearray(b"SVC1"+bytes(4))
    amount=triangles=copies=0
    for group in groups:
        if group is None:continue
        v,f,m=group
        amount+=1
        copies+=len(m)
        triangles+=len(f)*len(m)
        check(amount<=65536 and copies<=200000 and triangles<=100000000 and
              len(b)+12+v.nbytes+f.nbytes+m.nbytes<=LIMIT,"collision limit")
        b.extend(struct.pack("<III",len(v),len(f),len(m)))
        for a in (v,f,m):b.extend(a.tobytes())
    if not amount:return
    struct.pack_into("<I",b,4,amount)
    return bytes(b),triangles,copies


def unpack(b):
    check(8<=len(b)<=LIMIT and b[:4]==b"SVC1","SVC1")
    n=struct.unpack_from("<I",b,4)[0]
    check(0<n<=65536,"SVC count")
    q=8
    groups=[]
    copies=triangles=0
    for _ in range(n):
        check(q+12<=len(b),"SVC header")
        nv,nf,nm=struct.unpack_from("<III",b,q)
        q+=12
        copies+=nm
        triangles+=nm*nf
        check(nv>=3 and nf and nm and copies<=200000 and triangles<=100000000 and
              q+12*(nv+nf)+64*nm<=len(b),"SVC length")
        v=np.frombuffer(b,"<f4",nv*3,q).reshape(-1,3)
        f=np.frombuffer(b,"<u4",nf*3,q+nv*12).reshape(-1,3)
        q+=12*(nv+nf)
        m=np.frombuffer(b,"<f4",nm*16,q).reshape(-1,4,4)
        q+=nm*64
        check(np.isfinite(v).all() and np.isfinite(m).all() and np.allclose(m[:,3],[0,0,0,1])
              and f.max()<nv,"SVC mesh")
        groups.append((v,f,m))
    check(q==len(b),"SVC trailing")
    return groups


def from_visual(objects):
    ignore=re.compile(r"(?:^|[_. /-])(?:sky(?:box|dome|map)?|water|sea|shadow|cloud|fog|grass|effect|fx)(?:\d|[_. /-]|$)",re.I)
    for name,obj,materials in objects:
        if ignore.search(name):continue
        fs=[f for k,f in obj["parts"].items() if not ignore.search(str(materials[k]))]
        if fs:yield collider(obj["vertices"],np.concatenate(fs),obj.get("instances"))


def write(z,put,key,objects,meta):
    native=meta.pop("_colliders",{})
    # Menu panels and marker-only source scenes have no walkable surface.
    # Keep any explicit source layer without deriving another from their art.
    allow_visual=not meta.pop("_noVisualCollision",False)
    layers={}
    for kind in ("ground","camera"):
        data=pack(native.get(kind,()))
        mode="source"
        if not data:
            if not allow_visual:continue
            mode="generated"
            if kind=="camera" and layers:
                layers[kind]=dict(layers["ground"],mode="shared")
                continue
            data=pack(from_visual(objects))
        if not data:continue
        b,count,copies=data
        sha=hashlib.sha256(b).hexdigest()
        path="collision/"+sha+".svc"
        if path not in z.NameToInfo:put(z,path,b,True)
        layers[kind]=dict(sha=sha,triangles=count,instances=copies,mode=mode)
    meta["collision"]=layers


def read(z,row,kind):
    check(kind in ("ground","camera"),"collision layer")
    entry=row.get("collision",{}).get(kind)
    check(entry,"no collision data")
    digest=entry["sha"]
    check(re.fullmatch("[0-9a-f]{64}",digest),"SVC path")
    name="collision/"+digest+".svc"
    check(z.getinfo(name).file_size<=LIMIT,"SVC size")
    b=z.read(name)
    check(hashlib.sha256(b).hexdigest()==digest,"SVC checksum")
    return unpack(b)


def visual(groups,kind,colors=None):
    from classic_world import normals
    pixels=io.BytesIO()
    Image.new("RGB",(4,4),{"ground":(60,201,170),"camera":(238,155,66),"nav":(105,176,255)}[kind]).save(pixels,"PNG")
    def code(a):return base64.b64encode(a.tobytes()).decode("ascii")
    meshes=[]
    textures={"0":base64.b64encode(pixels.getvalue()).decode("ascii")}
    for i,(v,f,m) in enumerate(groups):
        token=str(i) if colors else "0"
        if colors:
            pixels=io.BytesIO()
            Image.new("RGB",(4,4),colors[i]).save(pixels,"PNG")
            textures[token]=base64.b64encode(pixels.getvalue()).decode("ascii")
        meshes.append(dict(positions=code(v),normals=code(normals(v,f).astype("<f4")),
            uv=code(np.zeros((len(v),2),"<f4")),instances=code(m),
            parts=[dict(texture=token,indices=code(f))]))
    return dict(meshes=meshes,textures=textures)


def ism_layers(source,prefix,load):
    from donor_static import rigid
    layers={}
    errors=[]
    for kind in ("ground","camera"):
        path=prefix+"col_"+kind+".ism2"
        if path not in source.entries:continue
        try:
            v=rigid(load(path),ps3=source.game in (15,16),collision=True)
            layers[kind]=[collider(v["vertices"],np.concatenate(list(v["parts"].values())))]
        except (ValueError,KeyError,IndexError,struct.error) as error:errors.append([path,str(error)])
    return layers,errors

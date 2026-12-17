"""Non-destructive terrain strokes shared by the rendered world, collision and navigation."""
import base64
import hashlib
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path
import numpy as np
from world_collision import check

MAX_FACES=2000000


def file(path,key):
    check(re.fullmatch(r"\d{1,6}",key),"terrain key")
    return path.with_suffix("."+key+".svsterrain.json")


def validate(ops):
    check(type(ops)==list and len(ops)<=256,"terrain strokes")
    for mode,x,y,z,r,h,band in ops:
        check(mode in ("lift","level") and all(type(k) in (float,int) and abs(k)<=1.e6 for k in (x,y,z))
              and .1<=r<=256 and abs(h)<=1000 and .01<=band<=100,"terrain settings")
    return ops


def load(path,row):
    source=file(path,row["id"])
    if not source.exists():return []
    check(source.stat().st_size<=131072,"terrain file")
    doc=json.loads(source.read_text("utf8"))
    check(doc["format"]==1 and doc["source"]==row["sha"],"terrain source")
    return validate(doc["strokes"])


def digest(row,ops):
    ground=row["collision"]["ground"]["sha"]
    if not ops:return ground
    return hashlib.sha256((ground+json.dumps(ops,allow_nan=False)).encode()).hexdigest()


def refine(vertices,faces,op):
    mode,x,y,z,r,h,band=op
    # Bisect on existing edges, including shared edges across submeshes. Interpolate UVs too.
    v=vertices
    f=faces
    start=len(f)
    for _ in range(56):
        check(len(f)<=MAX_FACES and len(f)-start<=250000,"terrain tessellation")
        selected=[]
        for q in range(0,len(f),32768):
            t=v[f[q:q+32768],:3]
            mask=((t.max(1)>=[x-r,y-band,z-r]) & (t.min(1)<=[x+r,y+band,z+r])).all(1)
            if mask.any():selected.append(q+np.flatnonzero(mask))
        if not selected:break
        ids=np.concatenate(selected)
        a=f[ids]
        p=v[a,:3]
        lengths=np.sum((p-np.roll(p,-1,axis=1))**2,axis=2)
        split=np.argmax(lengths,axis=1)
        keep=lengths.max(1)>(r/6)**2
        if not keep.any():break
        # Split all incident triangles, including neighbours outside the brush.
        # This keeps a single edge at every seam and avoids cracking the NavMesh.
        nodes=np.unique(v[:,:3],axis=0,return_inverse=True)[1].reshape(-1).astype(np.int64)
        def keys(a,b):
            i,j=nodes[a],nodes[b]
            return (np.minimum(i,j)<<32)+np.maximum(i,j)
        a=a[keep]
        q=np.arange(len(a))
        j=split[keep]
        cut=keys(a[q,j],a[q,(j+1)%3])
        mask=np.isin(keys(f,np.roll(f,-1,axis=1)),cut)
        degree=mask.sum(1)
        result=[f[degree==0]]
        for num in (1,2,3):
            active=degree==num
            if not active.any():continue
            local=f[active]
            rot=np.argmax(mask[active] if num==1 else ~mask[active],axis=1)
            i=np.arange(len(local))
            a,b,c=(local[i,(rot+k)%3] for k in range(3))
            def midpoint(left,right):
                nonlocal v
                pair,which=np.unique(np.sort(np.column_stack((left,right)),axis=1),axis=0,return_inverse=True)
                mid=which.ravel()+len(v)
                v=np.vstack((v,v[pair].mean(axis=1)))
                return mid
            def emit(x,y,z):result.append(np.column_stack((x,y,z)))
            if num==1:
                ab=midpoint(a,b)
                emit(a,ab,c);emit(ab,b,c)
            else:
                bc=midpoint(b,c)
                ca=midpoint(c,a)
                emit(c,ca,bc)
                if num==2:
                    emit(a,b,bc);emit(a,bc,ca)
                else:
                    ab=midpoint(a,b)
                    emit(a,ab,ca);emit(b,bc,ab);emit(ab,bc,ca)
        f=np.vstack(result)
    else:raise ValueError("terrain precision")
    d=np.hypot(v[:,0]-x,v[:,2]-z)/r
    w=np.clip((1-d)/.8,0,1)
    w=w*w*(3-2*w)
    w[abs(v[:,1]-y)>band]=0
    if not w.any():return vertices,faces,0
    result=v.copy()
    result[:,1]+=w*(h if mode=="lift" else h-v[:,1])
    return result,f,int(np.count_nonzero(w))


def deform(v,f,poses,ops,budget):
    lo,hi=v[:,:3].min(0),v[:,:3].max(0)
    center=poses[:,:3,:3]@((hi+lo)/2)+poses[:,:3,3]
    extent=np.abs(poses[:,:3,:3])@((hi-lo)/2)
    hit=np.zeros(len(poses),bool)
    for _,x,y,z,r,h,band in ops:
        hit|=(abs(center-[x,y,z])<=extent+[r,band,r]).all(1)
    for mat in poses[hit]:
        data=v.copy()
        data[:,:3]=data[:,:3]@mat[:3,:3].T+mat[:3,3]
        faces=f
        changed=0
        for op in ops:
            data,faces,n=refine(data,faces,op)
            changed=n
        budget[0]-=len(faces)
        check(budget[0]>=0,"terrain instance limit")
        yield data,faces,np.eye(4,dtype="<f4")[None],changed
    if not hit.all():yield v,f,poses[~hit],0


def collision(groups,ops,require_hit=False):
    if not ops:return groups
    budget=[MAX_FACES]
    result=[(v,np.asarray(f,"<u4"),m,n) for p,a,b in groups for v,f,m,n in deform(p,a,b,ops,budget)]
    if require_hit:check(any(n for v,f,m,n in result),"terrain miss")
    return [(v,f,m) for v,f,m,n in result]


def array(raw,dim,fmt="<f4"):
    return np.frombuffer(base64.b64decode(raw),fmt).reshape(-1,dim)


def encode(a,fmt="<f4"):
    return base64.b64encode(np.asarray(a,dtype=fmt).tobytes()).decode("ascii")


def scene(data,ops):
    if not ops:return data
    from classic_world import normals
    meshes=[]
    budget=[MAX_FACES]
    for obj in data["meshes"]:
        p=array(obj["positions"],3)
        v=np.column_stack((p,array(obj["uv"],2)))
        poses=array(obj["instances"],16).reshape(-1,4,4) if "instances" in obj else np.eye(4,dtype="<f4")[None]
        for part in obj["parts"]:
            f=array(part["indices"],3,"<u4")
            ids,index=np.unique(f.reshape(-1),return_inverse=True)
            for a,b,m,n in deform(v[ids],index.reshape(-1,3),poses,ops,budget):
                pos=a[:,:3]
                meshes.append(dict(positions=encode(pos),normals=encode(normals(pos,b)),uv=encode(a[:,3:]),
                    instances=encode(m),parts=[dict(texture=part["texture"],indices=encode(b,"<u4"))]))
    return dict(textures=data["textures"],meshes=meshes)


def edit(path,key,mode,values,expected):
    from world_project import manifest,read_cell
    from world_nav import filename,load as nav_load,generate
    from world_collision import read
    with zipfile.ZipFile(path) as z:
        row,=[r for r in manifest(z)["cells"] if r["id"]==key]
        current=load(path,row)
        ops=list(current)
        if mode=="undo":
            check(ops,"terrain empty")
            ops.pop()
        else:ops.append([mode,*values])
        validate(ops)
        groups=read(z,row,"ground")
        collision(groups,ops,mode!="undo")
    read_cell(path,key,ops)
    nav=filename(path,key)
    meta=None
    if nav.exists():
        try:meta=nav_load(nav,key,digest(row,current))[0]
        except (ValueError,KeyError,zipfile.BadZipFile):pass
    dest=file(path,key)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        pending=Path(tmp)/"write"
        pending.write_text(json.dumps(dict(format=1,source=row["sha"],strokes=ops),allow_nan=False),"utf8")
        check((hashlib.sha256(dest.read_bytes()).hexdigest() if dest.exists() else "-")==expected,"terrain version")
        pending.replace(dest)
    state=""
    if meta:
        try:
            generate(path,key,meta["slope"],meta["step"],meta["radius"],meta["side"],meta.get("height",1.8))
            state="updated"
        except (OSError,ValueError,KeyError):state="invalid"
    return dict(strokes=len(ops),nav=state,sha=hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__=="__main__":
    path,key,mode,version,*values=sys.argv[1:]
    result=edit(Path(path),key,mode,list(map(float,values)),version)
    from workspace import checkpoint_world
    checkpoint_world(path)
    print(json.dumps(result))

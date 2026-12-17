"""Walkable triangles and traversable edges bound to a single collision layer."""
from pathlib import Path
import hashlib
import heapq
import subprocess
import os
import math
import json
import re
import struct
import sys
import tempfile
import zipfile
import numpy as np
import world_terrain
from world_collision import read,visual,check


def build(groups,slope,step,radius,side="up",height=0):
    check(height==0 or .1<=height<=20,"NavMesh height")
    solid=[]
    total=0
    check(0<=slope<=85 and 0<=step<=5 and 0<=radius<=5 and side in ("up","down","both"),"NavMesh settings")
    limit=np.cos(np.radians(slope))
    rows=[]
    size=0
    for v,f,poses in groups:
        for m in poses:
            tri=(v@m[:3,:3].T+m[:3,3])[f]
            if height:
                total+=len(tri)
                check(total<=2000000,"NavMesh · 2000000")
                solid.append(tri.astype("<f4",copy=False))
            a,b,c=tri.transpose(1,0,2)
            n=np.cross(b-a,c-a)
            norm=np.linalg.norm(n,axis=1)
            y=n[:,1]
            up=y if side=="up" else -y if side=="down" else abs(y)
            keep=(norm>1.e-8)&(up>=limit*norm-1.e-7*norm)
            t=tri[keep]
            if not len(t):continue
            if (y[keep]<0).any():t[y[keep]<0]=t[y[keep]<0,::-1]
            size+=len(t)
            check(size<=500000,"NavMesh · 500000")
            rows.append(t)
    check(rows,"NavMesh · 0")
    triangles=np.concatenate(rows).astype("<f4")
    check(np.abs(triangles).max()<1.e6,"NavMesh bounds")
    cli=nav_executable()
    if height:
        check(cli,"NavMesh CLI")
        p=subprocess.run([cli,"nav-ceiling",str(len(triangles)),str(height)],
            input=b"".join(v.tobytes() for v in [triangles,*solid]),capture_output=True,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=120)
        check(p.returncode==0 and len(p.stdout)==len(triangles),"NavMesh headroom "+p.stderr[:120].decode("utf8","replace"))
        triangles=triangles[np.frombuffer(p.stdout,"u1")!=0]
        check(len(triangles),"NavMesh · 0")
    if cli and len(triangles)>=2048:
        return triangles,native_links(cli,triangles,slope,step,radius)
    return triangles,python_links(triangles,slope,step,radius)


def nav_executable():
    root=Path(__file__).resolve().parents[1]
    if "SVS_NAV_CLI" in os.environ:
        return os.environ["SVS_NAV_CLI"]
    for folder in (root,root/"gui/bin"):
        cli=folder/"svs-mod-manager.exe"
        if cli.is_file():return cli


def native_links(cli,triangles,slope,step,radius):
    height=step+radius*np.tan(np.radians(slope))+.001
    run=subprocess.run([cli,"nav-links",str(step),str(radius),str(float(height))],
        input=triangles.astype("<f4",copy=False).tobytes(),capture_output=True,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=120)
    if run.returncode:
        # Legacy manager shipped before nav-links.
        if b"svs-mod-manager verify PACKAGE" in run.stderr:
            return python_links(triangles,slope,step,radius)
        raise ValueError(run.stderr.decode("utf8","replace")[:512])
    check(len(run.stdout)%16==0 and len(run.stdout)<=32000000,"NavMesh links")
    links=np.frombuffer(run.stdout,"<u4").reshape(-1,4)
    check(not len(links) or links[:,:2].max()<len(triangles) and links[:,2:].max()<3,"NavMesh portal")
    return links


def python_links(triangles,slope,step,radius):
    # Match oppositely directed, overlapping edges, including T junctions.
    # Snap to millimetres for line keys only. Keep the original Y on each side.
    coords=np.rint(triangles[:,:,[0,2]]*1000).astype(np.int64)
    buckets={}
    for i,verts in enumerate(coords.tolist()):
        for j,(x,z) in enumerate(verts):
            bx,bz=verts[(j+1)%3]
            dx,dz=bx-x,bz-z
            scale=math.gcd(dx,dz)
            if not scale:continue
            forward=dx>0 or dx==0 and dz>0
            if not forward:scale=-scale
            a,b=dx//scale,dz//scale
            lo,hi=sorted((x*a+z*b,bx*a+bz*b))
            buckets.setdefault((a,b,a*z-b*x),[]).append((lo,hi,forward,i,j))
    links=[]
    narrow=[]
    boundary=[]
    for (a,b,_),segments in buckets.items():
        if len(segments)<2:
            boundary.append(segments[0][3:]);continue
        joined=set()
        active=[]
        threshold=2000*radius*math.hypot(a,b)
        for seg in sorted(segments):
            lo,hi,forward,i,j=seg
            active=[v for v in active if v[1]>lo]
            check(len(active)<512,"NavMesh stacked edges")
            for _,end,other,k,q in active:
                if forward==other or i==k:continue
                u,v=portal(triangles,i,k,j,q)
                if np.max(abs(u[:,1]-v[:,1]))<=step+.0001:
                    joined.update([(i,j),(k,q)])
                    if min(hi,end)-lo<threshold:narrow.append((len(links),np.mean([u,v],axis=(0,1))))
                    links.append((i,k,j,q))
                    check(len(links)<=2000000,"NavMesh links")
            active.append(seg)
        boundary.extend(s[3:] for s in segments if s[3:] not in joined)
    # Interior tessellation edges are not doorways. Test nearby exterior edges
    # before discarding a short connection inside a continuous floor.
    if boundary and narrow:
        ids,edge=np.asarray(boundary).T
        p=triangles[ids,edge]
        d=triangles[ids,(edge+1)%3]-p
        flat=d[:,[0,2]]
        norm=np.maximum(np.sum(flat*flat,axis=1),1.e-12)
        removed=set()
        # Sort by X to avoid an all-pairs pass on dense sections.
        order=np.argsort(np.minimum(p[:,0],p[:,0]+d[:,0]))
        starts=np.minimum(p[:,0],p[:,0]+d[:,0])[order]
        ends=np.maximum(p[:,0],p[:,0]+d[:,0])[order]
        def near(c):
            top=np.searchsorted(starts,c[0]+radius)
            active=order[:top][ends[:top]>=c[0]-radius]
            delta=c-p[active]
            t=np.clip(np.sum(delta[:,[0,2]]*flat[active],1)/norm[active],0,1)
            dist=delta-d[active]*t[:,None]
            return np.any((np.hypot(dist[:,0],dist[:,2])<radius-1.e-6)&
                          (np.abs(dist[:,1])<=step+radius*np.tan(np.radians(slope))+.001))
        for index,c in narrow:
            if near(c):removed.add(index)
        links=[link for i,link in enumerate(links) if i not in removed]
    return np.array(links,dtype="<u4").reshape(-1,4)


def portal(t,i,k,j,q):
    a=t[i,[j,(j+1)%3]].astype(float)
    b=t[k,[q,(q+1)%3]].astype(float)
    axis=0 if abs(a[1,0]-a[0,0])>abs(a[1,2]-a[0,2]) else 2
    x,y=a[:,axis],b[:,axis]
    end=np.array([max(min(x),min(y)),min(max(x),max(y))])
    def at(m,c):
        diff=c[1]-c[0]
        check(abs(diff)>1.e-10,"NavMesh portal")
        return m[0]+np.clip((end-c[0])/diff,0,1)[:,None]*(m[1]-m[0])
    return at(a,x),at(b,y)


def adjacency(n,links):
    g=[[] for _ in range(n)]
    for a,b,i,j in links.tolist():
        g[a].append((b,i,j))
        g[b].append((a,j,i))
    return g


def islands(g):
    labels=[-1]*len(g)
    count=0
    for i in range(len(g)):
        if labels[i]>=0:continue
        queue=[i]
        labels[i]=count
        while queue:
            for j,_,_ in g[queue.pop()]:
                if labels[j]<0:
                    labels[j]=count
                    queue.append(j)
        count+=1
    return np.array(labels),count


def route(triangles,links,start,end,weights=None,faces=None):
    g=adjacency(len(triangles),links)
    check(0<=start<len(g) and 0<=end<len(g),"NavMesh endpoints")
    if weights is not None and (not weights[start] or not weights[end]):return []
    centers=triangles.mean(1)
    def distance(i,j):return float(np.linalg.norm(centers[i]-centers[j]))
    costs={start:0}
    prev={}
    queue=[(0,0,start)]
    while queue:
        _,cost,i=heapq.heappop(queue)
        if i==end:break
        if cost>costs[i]:continue
        for j,a,b in g[i]:
            if weights is not None and not weights[j]:continue
            d=cost+distance(i,j)*(1 if weights is None else float(weights[i]+weights[j])*.5)
            if d<costs.get(j,float("inf")):
                prev[j]=(i,a,b)
                costs[j]=d
                heapq.heappush(queue,(d+distance(j,end),d,j))
    if end not in costs:return []
    path=[centers[end].tolist()]
    if faces is not None:faces.append(end)
    while end!=start:
        i,a,b=prev[end]
        left,right=portal(triangles,i,end,a,b)
        path.extend([right.mean(0).tolist(),left.mean(0).tolist()])
        end=i
        if faces is not None:faces.append(end)
    if faces is not None:faces.reverse()
    path.append(centers[start].tolist())
    return [v for i,v in enumerate(path[::-1]) if i==0 or v!=path[len(path)-i]]


def filename(path,key):
    check(re.fullmatch(r"\d{1,6}",key),"NavMesh key")
    return path.with_suffix("."+key+".svsnav")


def generate(path,key,slope,step,radius,side,height=1.8):
    from world_project import manifest,put
    with zipfile.ZipFile(path) as z:
        row,=[r for r in manifest(z)["cells"] if r["id"]==key]
        ops=world_terrain.load(path,row)
        groups=world_terrain.collision(read(z,row,"ground"),ops)
    t,links=build(groups,slope,step,radius,side,height)
    _,regions=islands(adjacency(len(t),links))
    data=t.tobytes()+links.tobytes()
    meta=dict(format=1,cell=key,source=world_terrain.digest(row,ops),slope=slope,step=step,
        radius=radius,side=side,height=height,triangles=len(t),portals=len(links),regions=regions,
        sha=hashlib.sha256(data).hexdigest())
    blocked_count=int(blocked(t,path,key,height,radius).sum())
    dest=filename(path,key)
    if dest.exists():
        try:
            with zipfile.ZipFile(dest) as z:
                check(z.getinfo("nav.json").file_size<65536,"NavMesh directory")
                prior=json.loads(z.read("nav.json"))
        except (KeyError,zipfile.BadZipFile,ValueError):
            prior={}
        if prior.get("cell")==key and prior.get("paint"):
            meta["paint"]=prior["paint"]
    save_nav(dest,meta,data)
    return dict(meta,path=str(dest),blocked=blocked_count)


def save_nav(dest,meta,data,expected=None):
    from world_project import put
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        pending=Path(tmp)/"write"
        with zipfile.ZipFile(pending,"w") as z:
            put(z,"nav.json",json.dumps(meta,sort_keys=True,allow_nan=False).encode())
            put(z,"mesh.bin",data,True)
        load(pending,meta["cell"],meta["source"])
        if expected is not None:
            from catalog import sha
            check(sha(dest)==expected,"NavMesh version")
        pending.replace(dest)


def load(file,key,source):
    with zipfile.ZipFile(file) as z:
        check(len(z.infolist())==2 and z.getinfo("nav.json").file_size<65536,"NavMesh directory")
        meta=json.loads(z.read("nav.json"))
        validate(meta.get("paint",{}))
        n,k=meta["triangles"],meta["portals"]
        check(.1<=meta.get("height",1.8)<=20 and 0<=meta["radius"]<=5,"NavMesh body")
        check(meta["format"]==1 and meta["cell"]==key and meta["source"]==source and
              type(n)==type(k)==int and 0<n<=500000 and 0<=k<=2000000 and
              z.getinfo("mesh.bin").file_size==36*n+16*k,"NavMesh source")
        data=z.read("mesh.bin")
        check(hashlib.sha256(data).hexdigest()==meta["sha"],"NavMesh checksum")
    t=np.frombuffer(data,"<f4",9*n).reshape(n,3,3)
    links=np.frombuffer(data,"<u4",4*k,36*n).reshape(k,4)
    check(np.isfinite(t).all() and (not k or links[:,:2].max()<n and links[:,2:].max()<3),"NavMesh data")
    return meta,t,links


def obstacle_mask(t,entries,height,radius,active=None,completed=()):
    """Dynamic mask, independent of the baked surface and its revision."""
    off=np.zeros(len(t),bool)
    lo,hi=t.min(1),t.max(1)
    for v in entries:
        if not v.get("blocksPath") or (v["id"] not in active if active is not None else (v.get("logic") or {}).get("disabled")):continue
        if v["id"] in completed and v["kind"] in ("destroy_object","treasure"):continue
        x,y,z=v["x"],v["y"],v["z"]
        r=v["scale"]*.5+radius
        idx=np.where(~off & (lo[:,0]<=x+r)&(hi[:,0]>=x-r)&(lo[:,2]<=z+r)&(hi[:,2]>=z-r)&
                     (hi[:,1]+height>y)&(lo[:,1]<y+v["scale"]))[0]
        if not len(idx):continue
        p=t[idx][:,:,[0,2]]-[x,z]
        d=np.roll(p,-1,axis=1)-p
        cross=p[:,:,0]*d[:,:,1]-p[:,:,1]*d[:,:,0]
        inside=(cross>=0).all(1)|(cross<=0).all(1)
        u=np.clip(-(p*d).sum(2)/np.maximum((d*d).sum(2),1.e-14),0,1)
        off[idx]=inside|(((p+d*u[:,:,None])**2).sum(2)<r*r).any(1)
    return off


def blocked(t,path,key,height,radius):
    from world_review import objects
    from catalog import sha
    source=path.with_suffix("."+key+".svsobjects.json")
    if not source.exists():return np.zeros(len(t),bool)
    objects(source,sha(path),key)
    return obstacle_mask(t,json.loads(source.read_bytes())["entries"],height,radius)


def enabled(links,mask):
    return links[~mask[links[:,:2]].any(axis=1)]


def validate(paint):
    def number(x):return type(x) in (float,int) and -1.e6<=x<=1.e6
    check(type(paint)==dict and not set(paint)-{"start","end","areas"},"NavMesh paint")
    for k in ("start","end"):
        if k in paint:
            v=paint[k]
            check(type(v)==list and len(v)==3 and all(map(number,v)),"NavMesh point")
    areas=paint.get("areas",[])
    check(type(areas)==list and len(areas)<=256,"NavMesh limit")
    for a in areas:
        check(type(a)==list and len(a)==6 and all(map(number,a)) and .01<=a[3]<=500 and
              .01<=a[4]<=100 and (a[5]==0 or 1<=a[5]<=100),"NavMesh range")


def weights_for(t,paint):
    costs=np.ones(len(t),"<f4")
    if not paint.get("areas"):return costs
    x,y,z=t.mean(1).T
    for u,v,w,r,band,cost in paint["areas"]:
        costs[((x-u)**2+(z-w)**2<=r*r)&(abs(y-v)<=band)]=cost
    return costs


def face_at(t,point):
    if point is None:return None
    # Match the walker's containment and floor-height tolerance.
    x,y,z=point
    a,b,c=t.transpose(1,0,2)
    ux,_,uz=(b-a).T
    vx,_,vz=(c-a).T
    dx,dz=x-a[:,0],z-a[:,2]
    det=ux*vz-uz*vx
    with np.errstate(divide="ignore",invalid="ignore"):
        u=(dx*vz-dz*vx)/det
        v=(ux*dz-uz*dx)/det
        d=np.abs(a[:,1]+u*(b[:,1]-a[:,1])+v*(c[:,1]-a[:,1])-y)
    inside=(abs(det)>=1e-9)&(u>=-.0001)&(v>=-.0001)&(u+v<=1.0001)&(d<1)
    return int(np.argmin(np.where(inside,d,np.inf))) if inside.any() else None


def inspect_route(path,key,meta,t,links):
    paint=meta.get("paint",{})
    weights=weights_for(t,paint)
    mask=blocked(t,path,key,meta.get("height",1.8),meta["radius"])|(weights==0)
    start,end=(face_at(t,paint.get(k)) for k in ("start","end"))
    faces=[]
    points=[]
    state="incomplete"
    if "start" in paint and "end" in paint:
        if start is None or end is None:state="outside"
        elif mask[start] or mask[end]:state="blocked"
        else:
            points=route(t,enabled(links,mask),start,end,weights,faces)
            state="reachable" if points else "unreachable"
    info=dict(cell=key,state=state,start=start,end=end,points=points,faces=faces,
              areas=len(paint.get("areas",[])),closed=int(mask.sum()),costly=int((weights>1).sum()),
              source=meta["source"],paint=paint)
    return info,mask,weights


def edit(path,key,op,version,*values):
    from world_project import manifest
    from catalog import sha
    dest=filename(path,key)
    check(sha(dest)==version,"NavMesh version")
    with zipfile.ZipFile(path) as z:
        row,=[r for r in manifest(z)["cells"] if r["id"]==key]
    meta,t,links=load(dest,key,world_terrain.digest(row,world_terrain.load(path,row)))
    paint=meta.setdefault("paint",{})
    areas=paint.setdefault("areas",[])
    if op in ("start","end"):
        paint[op]=list(values)
        validate(paint)
        check(face_at(t,values)!=None,"NavMesh miss")
    elif op=="area":
        areas.append(list(values))
        validate(paint)
        x,y,z=t.mean(1).T
        u,v,w,r,h,_=values
        check((((x-u)**2+(z-w)**2<=r*r)&(abs(y-v)<=h)).any(),"NavMesh miss")
    elif op=="undo":
        check(areas,"NavMesh empty")
        areas.pop()
    else:check(op=="review","NavMesh action")
    info,_,_=inspect_route(path,key,meta,t,links)
    if op!="review":
        save_nav(dest,meta,t.tobytes()+links.tobytes(),version)
        from workspace import checkpoint_world
        checkpoint_world(path)
    info["version"]=sha(dest)
    report=dest.with_suffix(".nav-report.json")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        pending=Path(tmp)/"report"
        pending.write_text(json.dumps(info,allow_nan=False),encoding="utf-8")
        pending.replace(report)
    return {k:v for k,v in info.items() if k not in ("paint","points","faces")}|dict(steps=len(info["faces"]))


def preview(path,row):
    key=row["id"]
    meta,t,links=load(filename(path,key),key,world_terrain.digest(row,world_terrain.load(path,row)))
    info,mask,weights=inspect_route(path,key,meta,t,links)
    labels,count=islands(adjacency(len(t),enabled(links,mask)))
    # A thin seam around each triangle makes the tessellation legible in 3D.
    t=t*.985+t.mean(axis=1,keepdims=True)*.015
    groups=[]
    ids=labels%6
    ids[weights>1]=7
    ids[mask]=6
    ids[info["faces"]]=8
    if info["start"] is not None:ids[info["start"]]=9
    if info["end"] is not None:ids[info["end"]]=10 if info["state"] in ("reachable","incomplete") and not mask[info["end"]] else 11
    colors=[]
    for i in np.unique(ids):
        v=t[ids==i].reshape(-1,3)
        f=np.arange(len(v),dtype="<u4").reshape(-1,3)
        groups.append((v,f,np.eye(4,dtype="<f4")[None]))
        colors.append(["#4ebfea","#f39360","#77ce99","#b594ef","#e989bb","#d7c445","#ab4054",
                       "#ff9325","#fff570","#18efb0","#3847ff","#ff0033"][i])
    return visual(groups,"nav",colors)


if __name__=="__main__":
    if sys.argv[1]=="edit":
        _,_,path,key,op,version,*values=sys.argv
        print(json.dumps(edit(Path(path),key,op,version,*map(float,values))))
        sys.exit(0)
    path,key,slope,step,radius,side,*height=sys.argv[1:]
    result=generate(Path(path),key,float(slope),float(step),float(radius),side,float(height[0]) if height else 1.8)
    from workspace import checkpoint_world
    checkpoint_world(path)
    print(json.dumps(result))

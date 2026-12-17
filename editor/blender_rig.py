"""Add glTF skins and TRS tracks to the geometry currently in Studio's viewport."""
from pathlib import Path
import base64,json,os,struct,subprocess
from donor_world import np,check
from stand import MANAGER,MOD,PORTABLE


def unpack(raw,fmt,dim):
    return np.frombuffer(base64.b64decode(raw,validate=True),fmt).reshape(-1,dim)


def native(source,clip,folder):
    request=folder/"pose.json"
    request.write_text(json.dumps(dict(source,rigClip=clip)),"utf8")
    app=(MOD if PORTABLE else MANAGER/"gui/bin")/"AnimationPlayer/StudioAnimation.exe"
    log=folder/"sample.log"
    job=subprocess.run([app,"-batchmode","-nographics","-logFile",log],cwd=app.parent,
                       env=dict(os.environ,PLANEPTUNE_BAKE_REQUEST=str(request)),creationflags=subprocess.CREATE_NO_WINDOW,timeout=120)
    if job.returncode:
        raise ValueError("Unity · "+" ".join(s for s in log.read_text("utf8",errors="replace").splitlines() if "Exception" in s)[-500:])
    with request.with_suffix(".json.svsanim").open("rb") as f:
        n,frames,dt,parts=struct.unpack("<iifi",f.read(16))
        check(1<=n<=2048 and 2<=frames<=3601 and 0<dt and n*frames<=2500000 and parts==len(source["meshes"]),"rig")
        def number():return struct.unpack("<i",f.read(4))[0]
        names=[]
        parents=[]
        for i in range(n):
            size=number()
            check(0<=size<=1024,"name")
            names.append(f.read(size).decode("utf8"))
            parents.append(number())
        joints=[]
        for _ in range(parts):
            size=number()
            check(0<size<=2048,"skeleton")
            joints.append(np.fromfile(f,"<i4",size))
        trs=np.fromfile(f,"<f4").reshape(frames+1,n,10)
    # Mirror Unity X as in model_preview. For rotations, mirror the other two components.
    trs[:,:,[0,4,5]]*=-1
    return names,parents,trs,dt,joints


def imported(scene):
    from donor_motion import quat
    source=scene["animation"]["imported"]
    rig=json.loads(scene["meshes"][0]["rig"])
    bones=rig["nodes"]
    n=len(bones)
    frames=source["frames"]
    check(1<=n<=512 and frames*n<=2200000,"joint count")
    parents=[b["parent"] for b in bones]
    mirror=np.diag([-1.,1.,1.,1.])
    local=mirror@np.array([b["local"] for b in bones]).reshape(n,4,4)@mirror
    world=global_pose(local,parents)
    tracks=unpack(source["matrices"],"<f4",12).reshape(frames,source["bones"],3,4)
    check(len(rig["mapping"])==n and min(rig["mapping"])>=0 and max(rig["mapping"])<source["bones"],"skin mapping")
    posed=np.tile(np.eye(4),(frames,n,1,1))
    posed[:,:,:3]=tracks[:,rig["mapping"]]
    posed=posed@world
    # Compute locals from global motion without re-applying the parent's rotation.
    out=np.empty((frames+1,n,10),"<f4")
    for i,p in enumerate(parents):
        mat=posed[:,i] if p<0 else np.linalg.inv(posed[:,p])@posed[:,i]
        mat=np.concatenate((local[None,i],mat))
        out[:,i,:3]=mat[:,:3,3]
        size=np.linalg.norm(mat[:,:3,:3],axis=1)
        out[:,i,3:7]=quat(mat[:,:3,:3]/size[:,None])
        out[:,i,7:]=size
    return [b["name"] for b in bones],parents,out,source["step"],[np.arange(n)]


def global_pose(local,parents):
    result=np.empty_like(local)
    done=set()
    for _ in range(len(parents)):
        for i,p in enumerate(parents):
            if i in done or (p!=-1 and p not in done):continue
            result[i]=local[i] if p==-1 else result[p]@local[i]
            done.add(i)
        if len(done)==len(parents):return result
    raise ValueError("Hierarchy")


def matrices(trs):
    x,y,z,w=trs[:,3:7].T
    m=np.tile(np.eye(4),(len(trs),1,1))
    m[:,:3,3]=trs[:,:3]
    m[:,:3,:3]=np.stack((1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),
                       2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),
                       2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)),axis=1).reshape(-1,3,3)*trs[:,None,7:]
    return m


def attach(blob,scene,folder):
    source=scene["animation"]
    clip=scene["clip"]
    names,parents,trs,dt,joints=imported(scene) if source.get("imported") else native(source,clip,folder)
    check(len(joints)==len(scene["meshes"]) and np.isfinite(trs).all(),"pose")
    norm=np.linalg.norm(trs[:,:,3:7],axis=2)
    check(np.allclose(norm,1,atol=.002),"rotation")
    trs[:,:,3:7]/=norm[:,:,None]
    length=struct.unpack_from("<I",blob,12)[0]
    doc=json.loads(blob[20:20+length])
    stream=bytearray(blob[28+length:])
    def add(a,kind,ushort=False):
        a=np.ascontiguousarray(a,dtype="<u2" if ushort else "<f4")
        check(np.isfinite(a).all() and len(stream)+a.nbytes<=384<<20,"buffer")
        field=dict(bufferView=len(doc["bufferViews"]),componentType=5123 if ushort else 5126,count=len(a),type=kind)
        if kind=="SCALAR":field.update(min=[float(a.min())],max=[float(a.max())])
        doc["bufferViews"].append(dict(buffer=0,byteOffset=len(stream),byteLength=a.nbytes))
        stream.extend(a.tobytes());stream.extend(bytes(-len(stream)%4))
        doc["accessors"].append(field)
        return len(doc["accessors"])-1
    base=len(doc["nodes"])
    world=global_pose(matrices(trs[0]),parents)
    doc["nodes"].extend(dict(name=n) for n in names)
    doc["skins"]=[]
    anim=dict(name=clip,samplers=[],channels=[])
    time=add(np.arange(len(trs)-1)*dt,"SCALAR")
    for i,p in enumerate(parents):
        node=doc["nodes"][i+base]
        if p<0:doc["scenes"][0]["nodes"].append(i+base)
        else:doc["nodes"][p+base].setdefault("children",[]).append(i+base)
        for key,a,b,kind in (("translation",0,3,"VEC3"),("rotation",3,7,"VEC4"),("scale",7,10,"VEC3")):
            values=trs[:,i,a:b]
            node[key]=values[0].tolist()
            if np.allclose(values,values[0],rtol=0,atol=1.e-6):continue
            if key=="rotation":
                flip=(values[1:]*values[:-1]).sum(1)<0
                values[1:]*=np.where(np.cumsum(flip)%2,-1,1)[:,None]
            anim["channels"].append(dict(sampler=len(anim["samplers"]),target=dict(node=i+base,path=key)))
            anim["samplers"].append(dict(input=time,output=add(values[1:],kind),interpolation="LINEAR"))
    check(anim["channels"],"empty animation")
    doc["animations"]=[anim]
    for i,ids in enumerate(joints):
        check(len(ids) and ids.min()>=0 and ids.max()<len(names),"binding")
        m=scene["meshes"][i]
        count=len(base64.b64decode(m["positions"]))//12
        if m.get("rig"):
            skin=json.loads(m["rig"])
            indices=unpack(skin["indices"],"<u2",4)
            weights=unpack(skin["weights"],"<f4",4)
        else:
            check(len(ids)==1,"missing skin weights")
            indices=np.zeros((count,4),"<u2")
            weights=np.zeros((count,4),"<f4");weights[:,0]=1
            skin={}
        check(len(indices)==len(weights)==count and indices.max()<len(ids) and weights.min()>=0 and
              np.allclose(weights.sum(1),1,atol=.002),"weights")
        if "bind" in skin:
            mirror=np.diag([-1.,1.,1.,1.])
            binds=mirror@unpack(skin["bind"],"<f4",16).reshape(len(ids),4,4)@mirror
        else:binds=np.linalg.inv(world[ids])
        joints_id=add(indices,"VEC4",True)
        values_id=add(weights/weights.sum(1,keepdims=True),"VEC4")
        for prim in doc["meshes"][i]["primitives"]:
            prim["attributes"].update(JOINTS_0=joints_id,WEIGHTS_0=values_id)
        doc["nodes"][i]["skin"]=i
        doc["skins"].append(dict(joints=(ids+base).tolist(),inverseBindMatrices=add(binds.transpose(0,2,1),"MAT4")))
    doc["buffers"][0]["byteLength"]=len(stream)
    h=json.dumps(doc,allow_nan=False,separators=(",",":")).encode()
    h+=b" "*(-len(h)%4)
    return struct.pack("<4sIII4s",b"glTF",2,28+len(h)+len(stream),len(h),b"JSON")+h+struct.pack("<I4s",len(stream),b"BIN\0")+stream

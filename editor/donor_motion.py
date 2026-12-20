"""Resample ISM2 cubic tracks to compact world-space rotations for the SvS display skeleton."""
from struct import pack,unpack_from
import hashlib
import re
import numpy as np
from rebirth_motion import motion,region,label,byte_order
from rebirth_rig import MAP,canonical_bones,resolved_bones


def check(ok,key):
    if not ok:raise ValueError("CL3 · "+key)


def controls(data,q,dt,order="<",*,inspect=False):
    """Return times in seconds and four cubic controls per component."""
    tag,width,n,_,fmt,k,_,_=unpack_from(order+"8I",region(data,q+64,32))
    extended=fmt in (65548,65554)
    if extended:fmt-=65536
    check((tag,width)==(68,32) and fmt in (12,18) and k-int(extended) in (3,5,7,13) and 1<=n//k<=4096,"Bezier")
    tail=n%k
    check(tail==0 or (tail==2 and not extended and k in (5,13)),"Bezier END")
    size=2 if fmt==18 else 4
    raw=np.frombuffer(region(data,q+96,n*size),dtype=order+"f"+str(size)).astype(float)
    a=raw[:n-tail].reshape(-1,k)
    if extended:
        # Frame-number keys include a packed flags word after the time.
        a=np.delete(a,1,1)
        a[:,0]*=dt
    if a.shape[1] in (3,7):
        # Linear segments store two endpoints per component. Degree-elevate
        # to a cubic so the renderer and the inspector use the same path.
        pair=a[:,1:].reshape(len(a),-1,2)
        first,last=pair[:,:,0],pair[:,:,1]
        values=np.stack([first,(first*2+last)/3,(first+last*2)/3,last],axis=2)
        a=np.column_stack((a[:,0],values.reshape(len(a),-1)))
    if tail:
        # Some mk2 and Sega Hard Girls tracks carry a terminal time and the last component,
        # without another complete Bezier segment.
        check(np.isfinite(raw[-2:]).all() and raw[-2]>=a[-1,0],"terminal key")
        end=np.r_[raw[-2],np.repeat(a[-1,4::4],4)]
        a=np.vstack((a,end))
        if abs(a[0,0]-dt)<.001:a[:,0]-=a[0,0]
    t=a[:,0]
    # Preserve out-of-scale source values in the read-only inspector. They
    # must still be rejected before applying a transform to a game skeleton.
    check(np.isfinite(a).all() and (np.diff(t)>=0).all() and
          (inspect or abs(a).max()<100000),"keys")
    return a


def interpolate(a,frames):
    t=a[:,0]
    # Each row starts a cubic segment with four controls per axis.
    i=(np.searchsorted(t,frames+1.e-6,side="right")-1).clip(0,len(t)-1)
    start=t[i]
    end=t[(i+1).clip(max=len(t)-1)]
    u=np.where(end>start,((frames-start)/np.maximum(1.e-8,end-start)).clip(0,1),0)
    v=1-u
    basis=np.stack((v**3,3*v*v*u,3*v*u*u,u**3),axis=1)
    return np.einsum("nk,njk->nj",basis,a[i,1:].reshape(len(i),-1,4))


def curve(data,q,frames,dt,order="<"):
    return interpolate(controls(data,q,dt,order),frames)


def auxiliary_track(mesh,key):
    """Keep ambiguous controls in the inspector only if no target joint uses them."""
    if not mesh or key in ("point","root"):
        return False
    source=mesh.get("sourceBones",mesh["bones"])
    names=resolved_bones(mesh)
    if key in MAP or key in names and key not in source:
        return False
    drivers=set()
    for i,name in enumerate(names):
        if name in MAP:
            while i!=-1 and i not in drivers:
                drivers.add(i)
                i=mesh["parents"][i]
    return all(key!=source[i] for i in drivers)


def tracks(data,*,mesh=None,report=None):
    clip,sections,count,dt,seconds=motion(data,True)
    order=byte_order(clip)
    check(0<count<=1024 and .008<=dt<=1 and 0<seconds<=60,"timing")
    frames=np.arange(min(3600,int(round(seconds/dt))),dtype=float)*dt
    check(2<=len(frames)<=3600 and abs(len(frames)*dt-seconds)<dt,"duration")
    pos=sections[33]
    kind,width,total=unpack_from(order+"3I",region(clip,pos,12))
    check((kind,width)==(33,12) and 1<=total<=65536,"strings")
    strings=unpack_from(order+f"{total}I",region(clip,pos+width,4*total))
    result={}
    # VII 301/001 stores several rotation channels with the same axis tag
    # on camera controls. They do not drive the character. Still decode and
    # validate their curves, and never relax axis checks on an actual joint.
    helpers={"group3","camerarotateZ_con","camera1_group","camera1_aim","camera1_up","locator2","camerarotateZ"}
    if mesh is None or "sourceBones" not in mesh:
        helpers.clear()
    else:
        helpers.difference_update(mesh["bones"])
        helpers.difference_update(mesh.get("sourceBones",()))
    for offset in unpack_from(order+f"{count}I",region(clip,sections[52]+32,count*4)):
        tag,width,n,index=unpack_from(order+"4I",region(clip,offset,16))
        check((tag,width)==(80,32) and n<=8192 and index<total,"track")
        start=strings[index]
        check(start<len(clip),"name")
        key=label(clip[start:start+256])
        check(key and key not in result,"joint "+key)
        if n>16:
            # VII skinCluster nodes may carry thousands of morph channels.
            # These are data tracks, never skeleton transforms.
            check(key.startswith("skinCluster") and all(
                unpack_from(order+"I",region(clip,q+48,4))[0]&65535==12
                for q in unpack_from(order+f"{n}I",region(clip,offset+width,4*n))),
                "morph track")
            if report is not None:report.append(f"channel|{key} · {n} × 12")
            continue
        curves={}
        auxiliary=set()
        for q in unpack_from(order+f"{n}I",region(clip,offset+width,4*n)):
            channel=unpack_from(order+"13I",region(clip,q,52))
            check(channel[:3]==(15,64,1) and (channel[12]&65535) in (1,2,3,4,5,12),"channel · "+key+" · "+str(channel[12]))
            axis=channel[12]&65535
            if axis<=4:
                try:values=curve(clip,q,frames,dt,order)
                except ValueError as exc:raise ValueError(f"{exc} · {key} · {axis}") from exc
                if (mesh and mesh.get("reverse") and key=="L_elbow_hojo_02" and n==1
                        and axis==1 and values.shape[1]==1 and auxiliary_track(mesh,key)):
                    # ReVerse 603 stores a scalar helper translation without
                    # an axis. The target rig has no such helper.
                    if report is not None:report.append(f"aux|{key} · 1")
                    continue
                # The camera in a character take can use a scalar control
                # on tag 1. It is still decoded above and remains available
                # in motion_channels, but cannot drive a joint translation.
                if (mesh is not None and key not in mesh["bones"] and key not in mesh.get("sourceBones",())
                        and (axis==1 and values.shape[1]==1 and n==1
                             and key in ("ROT_Z","FOVY","ZOOM","FOVY_dummy")
                             or axis==4 and values.shape[1]==3 and n==5 and axis in curves
                             and key in ("camerarotateZ","camerarotateZ_con"))):
                    if report is not None:report.append(f"channel|{key} · {axis}")
                    continue
                check(values.shape[1]==(3 if axis==1 else 1),f"axis size · {key} · {axis}")
                if axis==2 and channel[12]==0x60002 and key in helpers:
                    continue
                if axis in auxiliary:
                    check(channel[12] in (0x60001,0x60002),"auxiliary axis")
                    continue
                if (axis in curves and channel[12] in (0x60001,0x60002) and mesh
                        and "sourceBones" in mesh and auxiliary_track(mesh,key)):
                    # Preserve the three identically tagged hair controls in
                    # the chart. No reliable XYZ order is declared for them.
                    del curves[axis]
                    auxiliary.add(axis)
                    if report is not None:report.append(f"aux|{key} · {axis}")
                    continue
                check(axis not in curves,f"duplicate axis · {key} · {axis}")
                curves[axis]=values
            elif report is not None:
                report.append(f"channel|{key} · {axis}")
        result[key]=curves
    if (mesh and mesh.get("reverse") and "head" not in result and "head" in mesh["bones"]
            and {2,3,4}<=result.get("neck",{}).keys()):
        # Two ReVerse 601 clips explicitly list head among the unanimated
        # joints. Its own rest transform follows the animated neck.
        head=mesh["bones"].index("head")
        neck=mesh["parents"][head]
        if (neck>=0 and mesh["bones"][neck]=="neck" and
                any(clip[pos:pos+5]==b"head\0" for pos in strings)):
            result["head"]={}
            if report is not None:report.append("joint|head · rest")
    return dt,frames,result


def rotation(x,y,z):
    x,y,z=np.radians([x,y,z])
    a,b,c=np.cos([x,y,z])
    d,e,f=np.sin([x,y,z])
    return np.stack((b*c,d*e*c-a*f,a*e*c+d*f,b*f,d*e*f+a*c,a*e*f-d*c,-e,d*b,a*b),axis=1).reshape(-1,3,3)


def quat(m):
    # Vectorized, stable through 180 degrees. xyzw, Unity left handed.
    x,y,z=m[:,0,0],m[:,1,1],m[:,2,2]
    a=np.zeros((len(m),4,4))
    a[:,0,0]=1+x-y-z
    a[:,1,1]=1-x+y-z
    a[:,2,2]=1-x-y+z
    a[:,3,3]=1+x+y+z
    for i,j,k in ((0,1,2),(1,2,0),(2,0,1)):
        a[:,i,j]=a[:,j,i]=m[:,i,j]+m[:,j,i]
        a[:,i,3]=a[:,3,i]=m[:,k,j]-m[:,j,k]
    q=a[np.arange(len(m)),np.diagonal(a,axis1=1,axis2=2).argmax(1)]
    return q/np.linalg.norm(q,axis=1,keepdims=True)


def sample(data,mesh,target,*,report=None):
    return sample_tracks(mesh,target,*tracks(data,mesh=mesh,report=report),report=report)


def channel_lookup(mesh,names,channels):
    source=mesh.get("sourceBones",mesh["bones"])
    check(len(source)==len(names) and len(set(source))==len(source),"source skeleton")
    # A rewritten display name (e.g. spine_02) can also be the *original*
    # identifier of another joint. Resolve before applying display aliases.
    restored=dict(zip(source,names))
    remap={}
    if mesh.get("boneMap") is not None:
        original=canonical_bones(mesh["bones"],mesh["parents"])
        remap={k:n for k,n in zip(original,names) if k in MAP and original.count(k)==1}
    labels=[restored.get(key,remap.get(alias,alias)) for key,alias in zip(channels,canonical_bones(list(channels)))]
    check(len(labels)==len(set(labels)),"ambiguous tracks")
    return dict(zip(labels,channels.values()))


def sample_tracks(mesh,target,dt,frames,channels,*,report=None):
    names=resolved_bones(mesh)
    lookup=channel_lookup(mesh,names,channels)
    parents=mesh["parents"]
    rest=mesh["rest"][:,:3,:3]
    world={}
    def evaluate(i):
        if i in world:return world[i]
        p=parents[i]
        c=lookup.get(names[i],{})
        local=rest[i] if p<0 else rest[p].T@rest[i]
        if "matrix" in c:local=c["matrix"]
        elif all(axis in c for axis in (2,3,4)):
            local=rotation(*(c[axis][:,0] for axis in (2,3,4)))
        world[i]=(np.broadcast_to(local,(len(frames),3,3)) if p<0 else evaluate(p)@local)
        return world[i]
    missing=[k for k in ("head","root","L_arm","R_arm","R_leg_01","L_leg_01") if k not in lookup]
    check(not missing,"skeleton · "+", ".join(missing))
    if report is not None:
        for name,axes in lookup.items():
            if name=="point":continue
            if name not in names:report.append("joint|"+name)
            elif "matrix" not in axes and not all(j in axes for j in (2,3,4)):
                report.append("axes|"+name)
            elif name not in MAP:report.append("aux|"+name)
    # The target order is parent-first, including the fingers.
    order=[]
    def visit(name):
        if name in order:return
        parent=target[name][0]
        if parent in keys:visit(parent)
        order.append(name)
    keys={"Character1_"+MAP[k]:names.index(k) for k in names if k in MAP}
    for key in keys:visit(key)
    check(16<=len(keys)<=128,"bones")
    header=pack("<4sHHf",b"SVM1",len(order),len(frames),dt)
    rotations=[]
    mirror=np.diag([-1.,1.,1.])
    for key in order:
        index=keys[key]
        anim=mirror@evaluate(index)@rest[index].T@mirror@target[key][1][:3,:3]
        q=quat(anim)
        check(np.isfinite(q).all(),"rotation")
        rotations.append(q)
        header+=pack("<64s",key.encode("ascii"))
    base=header+np.rint(np.stack(rotations,axis=1)*32767).astype("<i2").tobytes()
    # ISM2 exposes the centre of mass relative to the optional point track.
    root=lookup["root"].get(1)
    point=lookup.get("point",{}).get(1)
    if root is None and point is None:return base
    travel=np.zeros((len(frames),3))
    for channel in (root,point):
        if channel is not None:
            check(channel.shape==travel.shape,"root channel")
            travel+=channel-channel[:1]
    travel*=mesh.get("motionScale",1)
    travel[:,0]*=-1
    if np.max(abs(travel))<1.e-6:return base
    return b"SVM4"+base[4:]+travel.astype("<f4").tobytes()+bytes(1)


def root_track(data):
    if data[:4]!=b"SVM4":return None
    n,count=unpack_from("<HH",data,4)
    return np.frombuffer(data,"<f4",count=count*3,offset=12+64*n+8*n*count).reshape(count,3)


def with_faces(clip,faces):
    check(len(faces) in (1,6) or len(faces)==10 and clip[:4]==b"SVM4","expression count")
    if clip[:4]==b"SVM4":
        check(clip[-1]==0 and len(clip)==13+64*unpack_from("<H",clip,4)[0]+root_track(clip).size*4+
              8*np.prod(unpack_from("<HH",clip,4)),"duplicate expressions")
        return clip[:-1]+bytes([len(faces)])+b"".join(pack("<I",len(f))+f for f in faces)
    if len(faces)==1:return b"SVM2"+clip[4:]+faces[0]
    return b"SVM3"+clip[4:]+b"".join(pack("<I",len(f))+f for f in faces)


def validate(data,*,faces=None):
    magic,joints,count,dt=unpack_from("<4sHHf",region(data,0,12))
    offset=12+64*joints
    check(magic in (b"SVM1",b"SVM2",b"SVM3",b"SVM4") and 16<=joints<=128 and 2<=count<=3600 and .008<=dt<=1 and
          count*dt<=61 and offset+8*joints*count<=len(data)<=4*1024**2,"SVM1")
    names=[data[p:p+64].rstrip(b"\0").decode("ascii") for p in range(12,offset,64)]
    check(len(set(names))==joints and set(names)<={"Character1_"+k for k in MAP.values()},"joint names")
    end=offset+8*joints*count
    entries=6 if magic==b"SVM3" else 1 if magic==b"SVM2" else 0
    if magic==b"SVM4":
        end+=12*count
        check(end<len(data),"root length")
        root=root_track(data)
        entries=data[end]
        end+=1
        check(entries in (0,1,6,10) and np.isfinite(root).all() and np.max(np.abs(root))<=100 and not root[0].any(),"root motion")
    if entries:
        from PIL import Image
        import io
        shape=None
        for i in range(entries):
            size=len(data)-end
            if magic!=b"SVM2":
                size,=unpack_from("<I",region(data,end,4))
                end+=4
            check(32<=size<=len(data)-end,"face length")
            with Image.open(io.BytesIO(data[end:end+size])) as image:
                check(image.format=="PNG" and max(image.size)<=2048 and shape in (None,image.size),"expression")
                shape=image.size
                image.verify()
            if faces is not None:faces.append(data[end:end+size])
            end+=size
        check(end==len(data),"face tail")
    else:check(len(data)==end,"length")
    arr=np.frombuffer(data,"<i2",offset=offset,count=count*joints*4).reshape(count,joints,4)/32767.
    check(np.allclose(np.linalg.norm(arr,axis=2),1,atol=.0001),"quaternion")
    return names,arr,dt


def face_report(clip):
    """Compare decoded cells from the packed clip, including the 4 MiB fallback."""
    import io
    from PIL import Image
    faces=[]
    validate(clip,faces=faces)
    if len(faces)<6:
        return faces,dict(states=len(faces),blink=False,mouth=[],missing=["blink","mouth"])
    hashes=[]
    for cell in faces:
        with Image.open(io.BytesIO(cell)) as im:
            hashes.append(hashlib.sha256(im.convert("RGBA").tobytes()).hexdigest())
    pairs=[(0,3),(6,8),(1,4),(7,9),(2,5)]
    levels=[]
    missing=[]
    for level,(a,b) in enumerate(pairs):
        if b>=len(hashes):
            missing.append("mouth "+str(level))
            continue
        if hashes[a]==hashes[b]:missing.append("blink "+str(level))
        if any(hashes[a]==hashes[pairs[k][0]] or hashes[b]==hashes[pairs[k][1]] for k in levels):
            missing.append("mouth "+str(level))
        else:levels.append(level)
    return faces,dict(states=len(faces),blink=hashes[0]!=hashes[3],mouth=levels,missing=missing)


def path(store,key):
    check(re.fullmatch("[0-9a-f]{64}",key),"sha256")
    return store/"Assets"/(key+".svsanim")


def read(store,key,*,details=False):
    asset=path(store,key)
    check(asset.stat().st_size<=4*1024**2,"size")
    data=asset.read_bytes()
    check(hashlib.sha256(data).hexdigest()==key,"checksum")
    result=validate(data)
    return result if details else data

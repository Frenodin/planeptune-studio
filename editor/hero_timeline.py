"""Non-destructive clip edits. Source frame numbers always refer to the untrimmed clip."""
import base64
import struct
import numpy as np
from donor_motion import read,validate,check,root_track


def settings(names,count,dt,doc):
    if doc is None:doc={}
    check(type(doc)==dict and set(doc)<={"start","end","speed","reverse","keys","inPlace"},"timeline")
    start,end=doc.get("start",0),doc.get("end",count-1)
    speed=doc.get("speed",100)
    reverse=doc.get("reverse",False)
    fixed=doc.get("inPlace",False)
    check(type(fixed)==bool,"root motion")
    keys=doc.get("keys",[])
    check(all(type(n)==int for n in (start,end,speed)) and 0<=start<end<count and 25<=speed<=400 and
          type(reverse)==bool and .008<=dt*100/speed<=1 and (end-start+1)*dt*100/speed<=61,"range / speed")
    check(type(keys)==list and len(keys)<=2048,"key count")
    ids=set()
    for key in keys:
        check(type(key)==list and len(key)==5 and all(type(i)==int for i in key),"key")
        frame,joint,*angles=key
        check(0<=frame<count and 0<=joint<len(names) and all(-180<=a<=180 for a in angles)
              and (frame,joint) not in ids,"key range / duplicate")
        ids.add((frame,joint))
    result=dict(start=start,end=end,speed=speed,reverse=reverse,keys=sorted(keys))
    if fixed:result["inPlace"]=True
    return result


def multiply(q,p):
    qv,pv=q[:,:3],p[:,:3]
    return np.column_stack((qv*p[:,3:]+pv*q[:,3:]+np.cross(qv,pv),
                            q[:,3]*p[:,3]-(qv*pv).sum(axis=1)))


def tracks(q,doc):
    n=len(q)
    q=q.copy()
    for joint in {k[1] for k in doc["keys"]}:
        knots={0:[0,0,0],n-1:[0,0,0]}
        knots.update({k[0]:k[2:] for k in doc["keys"] if k[1]==joint})
        frames=sorted(knots)
        for axis in range(3):
            values=np.array([knots[f][axis] for f in frames])
            angle=np.interp(np.arange(n),frames,np.radians(values)*.5)
            delta=np.zeros((n,4))
            delta[:,3]=np.cos(angle)
            delta[:,axis]=np.sin(angle)
            q[:,joint]=multiply(delta,q[:,joint])
        q[:,joint]/=np.linalg.norm(q[:,joint],axis=1,keepdims=True)
    return q


def bake(data,doc):
    if not doc:return data
    names,raw,dt=validate(data)
    opt=settings(names,len(raw),dt,doc)
    q=tracks(raw,opt)[opt["start"]:opt["end"]+1]
    if opt["reverse"]:q=q[::-1]
    offset=12+64*len(names)
    tail=data[offset+len(names)*len(raw)*8:]
    travel=root_track(data)
    if travel is not None:
        cut=travel[opt["start"]:opt["end"]+1]
        if opt["reverse"]:cut=cut[::-1]
        new=np.zeros_like(cut) if opt.get("inPlace") else cut-cut[0]
        tail=new.astype("<f4").tobytes()+tail[travel.nbytes:]
    result=(data[:6]+struct.pack("<Hf",len(q),dt*100/opt["speed"])+data[12:offset]+
            np.rint(q*32767).astype("<i2").tobytes()+tail)
    validate(result)
    return result


def preview(store,request):
    from hero_assets import load_rig
    from model_preview import prefab_transform
    data=read(store,request["motion"])
    names,raw,dt=validate(data)
    travel=root_track(data)
    opt=settings(names,len(raw),dt,request.get("timeline"))
    q=tracks(raw,opt)
    library,report=load_rig(store,request["sha"])
    check(request["address"] in report["compatibility"],"address")
    nodes={}
    def walk(t,parent,offset,depth):
        check(depth<256,"depth")
        p=t.m_LocalPosition
        pos=offset+np.array([p.x,p.y,p.z])
        name=t.m_GameObject.read().m_Name
        if name in names:
            nodes[name]=(parent,pos)
            parent=names.index(name)
            pos=np.zeros(3)
        for child in t.m_Children:walk(child.read(),parent,pos,depth+1)
    walk(prefab_transform(library,request["address"]),-1,np.zeros(3),0)
    points=np.zeros(q.shape[:2]+(3,))
    parents=[]
    for i,name in enumerate(names):
        parent,v=nodes[name]
        check(-1<=parent<i,"joint order")
        parents.append(parent)
        if parent<0:points[:,i]=v
        else:
            rot=q[:,parent,:3]
            a=np.cross(rot,v)
            points[:,i]=points[:,parent]+v+2*(q[:,parent,3:]*a+np.cross(rot,a))
    points[:,:,0]*=-1
    return dict(names=names,parents=parents,count=len(raw),dt=dt,travel=None if travel is None else travel.tolist(),
                points=base64.b64encode(points.astype("<f4").tobytes()).decode("ascii"),timeline=opt)

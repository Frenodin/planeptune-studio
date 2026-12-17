"""PS3 PSSG local quaternion keys. Skip shader and purely static channels."""
import numpy as np
from ps3_mesh import tree
from ps3_disc import check
from donor_motion import sample_tracks,validate


def entries(source,mesh):
    t=tree(source.read("obj_chara",mesh))
    channels={n["id"]:n for _,n,_,_ in t["ANIMATIONCHANNEL"]}
    blocks={n["id"]:(n,d) for _,n,d,_ in t["ANIMATIONCHANNELDATABLOCK"]}
    for _,a,_,refs in sorted(t["ANIMATION"],key=lambda a:a[1]["id"]):
        values={}
        animated=0
        for tag,r,_,_ in refs:
            name=r["targetName"]
            name=("head" if name in ("head1","head2") else name).replace("_pinky_","_pinkey_").replace("_elbow_01","_elbow").replace("_foot_02","_toe")
            if tag=="CONSTANTCHANNEL" and r["keyType"]=="Rotation":
                values[name]=np.zeros(1),np.frombuffer(r["value"],">f4").reshape(1,4)
            if tag!="CHANNELREF":continue
            ch=channels[r["channel"][1:]]
            v,raw=blocks[ch["valueBlock"][1:]]
            if v["keyType"]!="Rotation":continue
            time,keys=blocks[ch["timeBlock"][1:]]
            count=v["keyCount"]
            check(time["keyType"]=="Time" and 1<=count==time["keyCount"]<=65536 and
                  len(raw)==12+16*count and len(keys)==12+4*count,"PSSG keys")
            times=np.frombuffer(keys,">f4",offset=12).astype(float)
            data=np.frombuffer(raw,">f4",offset=12).reshape(count,4).astype(float)
            check(np.isfinite(times).all() and (np.diff(times)>0).all() and np.isfinite(data).all(),"PSSG range")
            values[name]=(times,data)
            if count>=2:animated+=1
        if animated and "root" in values:yield a["id"],values


def rotation(q):
    norm=np.linalg.norm(q,axis=1,keepdims=True)
    check(np.allclose(norm,1,atol=.005),"PSSG quaternion")
    x,y,z,w=(q/norm).T
    return np.stack((1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),
                     2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),
                     2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)),axis=1).reshape(-1,3,3)


def tracks(values):
    keys=np.unique(np.concatenate([t for t,q in values.values() if len(t)>1]))
    dt=float(np.median(np.diff(keys)))
    check(.008<=dt<=1 and 0<keys[-1]-keys[0]<60,"PSSG timing")
    frames=np.arange(round((keys[-1]-keys[0])/dt)+1)*dt+keys[0]
    channels={}
    for name,(t,q) in values.items():
        signs=np.r_[1,np.cumprod(np.where((q[1:]*q[:-1]).sum(1)<0,-1,1))]
        adjusted=q*signs[:,None]
        samples=np.stack([np.interp(frames,t,c) for c in adjusted.T],axis=1)
        norm=np.linalg.norm(samples,axis=1,keepdims=True)
        check(np.all(norm>1.e-6),"PSSG empty key")
        channels[name]={"matrix":rotation(samples/norm)}
    return dt,frames,channels


def build_motion(source,form,view,target,selection):
    for key,values in entries(source,form["mesh"]):
        if key==selection:
            result=sample_tracks(view,target,*tracks(values))
            validate(result)
            return result
    raise ValueError("PSSG selection")

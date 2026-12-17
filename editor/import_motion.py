"""Preview the actual imported skin and clip, without building any project assets."""
import base64
from pathlib import Path
import numpy as np
from donor_motion import validate,check


def packed(a):
    return base64.b64encode(a.astype("<f4",copy=False).tobytes()).decode("ascii")


def matrices(spec,clip):
    names,q,dt=validate(clip)
    q=q/np.linalg.norm(q,axis=2,keepdims=True)
    x,y,z,w=q.transpose(2,0,1)
    rotations=np.stack((1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),
                        2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),
                        2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)),axis=-1).reshape(len(q),len(names),3,3)
    # Each non-animated descendant inherits the nearest animated joint's skin matrix.
    # This keeps only one 3x4 transform per track per frame, even on large rigs.
    bones=spec["bones"]
    check(0<len(bones)<=512 and set(names)<={b["name"] for b in bones},"motion skeleton")
    local=np.array([b["local"] for b in bones]).reshape(-1,4,4)
    track=np.full(len(bones),-1)
    skin=np.tile(np.eye(4),(len(q),len(names)+1,1,1))
    world=np.empty_like(local)
    pending=set()
    def visit(i):
        check(0<=i<len(bones) and i not in pending,"parent")
        if track[i]>=0:return
        pending.add(i)
        b=bones[i]
        p=b["parent"]
        if p!=-1:
            visit(p)
            world[i]=world[p]@local[i]
            parent=track[p]
        else:
            world[i]=local[i]
            parent=0
        if b["name"] in names:
            k=names.index(b["name"])+1
            r=rotations[:,k-1]@np.linalg.inv(world[i,:3,:3])
            offset=world[i,:3,3]
            skin[:,k,:3,:3]=r
            skin[:,k,:3,3]=skin[:,parent,:3,3]+(skin[:,parent,:3,:3]-r)@offset
            track[i]=k
        else:track[i]=parent
        pending.remove(i)
    for i in range(len(bones)):visit(i)
    from donor_motion import root_track
    travel=root_track(clip)
    if travel is not None:skin[:,:,:3,3]+=travel[:,None,:]
    skin[:,:,0,:]*=-1
    skin[:,:,:,0]*=-1
    check(np.isfinite(skin).all(),"skin matrix")
    return skin[:,:,:3],track,dt


def render(spec,data,images,clip,label):
    from rebirth_preview import scene
    n=spec["vertexCount"]
    width=spec.get("jointBytes",1)
    stride=48+4*width
    check(width in (1,2) and 0<n<=250000 and len(data)==stride*n+sum(p["count"]*4 for p in spec["parts"]),"geometry")
    xyz=np.frombuffer(data,"<f4",3*n).reshape(n,3).copy()
    normals=np.frombuffer(data,"<f4",3*n,12*n).reshape(n,3).copy()
    uv=np.frombuffer(data,"<f4",2*n,24*n).reshape(n,2).copy()
    joints=np.frombuffer(data,"u1" if width==1 else "<u2",4*n,32*n).reshape(n,4)
    weights=np.frombuffer(data,"<f4",4*n,(32+width*4)*n).reshape(n,4)
    xyz[:,0]*=-1
    normals[:,0]*=-1
    uv[:,1]=1-uv[:,1]
    parts={}
    start=n*stride
    for p in spec["parts"]:
        parts[p["name"]]=np.frombuffer(data,"<i4",p["count"],start).reshape(-1,3)[:,::-1]
        start+=p["count"]*4
    skin,track,dt=matrices(spec,clip)
    check(joints.max()<len(track) and np.allclose(weights.sum(axis=1),1,atol=.0005),"motion weights")
    if "animated0" in images or "expression" in images:
        images=dict(images,face_c=images.get("animated0",images.get("expression")))
    result=scene(dict(vertices=xyz,normals=normals,uv=uv,parts=parts),images)
    import json
    result["meshes"][0]["rig"]=json.dumps(dict(nodes=spec["bones"],mapping=track.tolist(),
        indices=base64.b64encode(joints.astype("<u2").tobytes()).decode("ascii"),weights=packed(weights)),default=int)
    result["animation"]=dict(controller=label,floorY=float(xyz[:,1].min()),imported=dict(
        frames=len(skin),step=dt,bones=skin.shape[1],matrices=packed(skin),
        joints=packed(track[joints]),weights=packed(weights),points=packed(xyz)))
    if "animated0" in images:
        from donor_motion import face_report
        faces,report=face_report(clip)
        result["animation"]["imported"].update(
            expressions=[base64.b64encode(f).decode("ascii") for f in faces],
            missingChannels=report["missing"])
    return result


def preview(folder,tools,request):
    from catalog import game_assets
    from rebirth_build import open_donor,prepare
    options=request["options"]
    check(options.get("motion") and options["slot"] in ("normal","hdd","next"),"selection")
    source=open_donor(dict(game=request["game"],folder=folder),tools)
    report=[]
    with game_assets(Path(request["svs"])) as assets:
        data=prepare(source,assets,None,request["person"],options,tools,track_report=report)
    result=render(*data,options["motion"])
    details=result["animation"]["imported"]
    details["notes"]=report
    if options.get("effect"):
        from battle_fx import catalog
        path=catalog(source).get(options["effect"])
        time=options.get("fxTime")
        check(path and type(time) is int and 0<=time<=99,"effect / time")
        details.update(effect=options["effect"],effectPath=path,fxTime=time)
    return result

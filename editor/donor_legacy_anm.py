"""Original NodeAnm and UVAnm channels in a Hyperdevotion Noire PCK."""
import struct
import numpy as np
from donor_legacy_model import check
from noire import words


NODE_NAMES=("XYZ","X","Y","Z","RX","RY","RZ","Quaternion","Scale","SX","SY","SZ","Visibility")
UV_NAMES=("U","V","U2","V2","U3","V3","U4","V4","U5","V5")


def _block(raw,at,uv):
    stride=71 if uv else 92
    check(raw[at:at+8]==(b"UVAnm   " if uv else b"NodeAnm "),"ANM section")
    size,_,count,n=words(raw,at+8,4)
    check(size>=24 and at+size<=len(raw) and count<=512 and n<=16384,"ANM size")
    ids=words(raw,at+24,count)
    base=at+24+4*count
    table=base+count*stride*4
    offsets=[at+12+i for i in words(raw,table,n)]+[at+size]
    check(offsets[0]==table+4*n and len(set(ids))==count,"ANM index")
    arrays=[]
    for p,end in zip(offsets,offsets[1:]):
        length,=words(raw,p)
        check(1<=length<=65536 and p+12+length*4==end<=at+size,"ANM vector")
        a=np.frombuffer(raw,"<f4",length,p+12)
        check(np.isfinite(a).all(),"ANM number")
        arrays.append(a)
    result={}
    for i,ident in enumerate(ids):
        row=words(raw,base+4*i*stride,stride)
        check(0<row[0] and not row[0]&~(0xf if uv else 0xf7f),"ANM track flags")
        channels={}
        for channel in range(row[0].bit_length()):
            if not row[0]>>channel&1:continue
            ti,vi=row[4+7*channel:6+7*channel]
            check(max(ti,vi)<n,"ANM reference")
            t,v=arrays[ti],arrays[vi]
            width=3 if not uv and channel in (0,8) else 1
            check(len(v)==width*len(t) and t[0]>=-120 and t[-1]<=120 and
                  (t[1:]>=t[:-1]).all(),"ANM timing")
            channels[channel]=(t,v.reshape(-1,width),offsets[vi]+12)
        result[ident]=channels
    return result,at+size


def read(raw):
    check(raw[:8]==b"AnmName " and words(raw,8)[0]==44,"ANM header")
    nodes,end=_block(raw,44,False)
    uvs,end=_block(raw,end,True)
    check(len(raw)-end in (0,4),"ANM extent")
    return nodes,uvs


def _hierarchy(t):
    raw=t["Node"]
    count,=words(raw,12)
    check(0<count<=512 and 20+count*196<=len(raw),"ANM skeleton size")
    fields=np.ndarray((count,18),"<f4",raw,80,(196,4)).astype(float)
    inverse=np.ndarray((count,4,4),"<f4",raw,152,(196,4,16)).astype(float)
    check(np.isfinite(fields).all() and np.isfinite(inverse).all(),"ANM bind pose")
    parents={}
    pending=[(0,-1)]
    while pending:
        j,parent=pending.pop()
        if j==-1:continue
        check(0<=j<count and j not in parents,"ANM hierarchy")
        parents[j]=parent
        child,sibling=struct.unpack_from("<ii",raw,72+196*j)
        pending.extend(((sibling,parent),(child,j)))
    check(len(parents)==count,"ANM unlinked nodes")
    return fields,inverse,parents


def _sample(track,times):
    t,v,_=track
    return np.stack([np.interp(times,t,a) for a in v.T],axis=1)


def _local(fields,channels,times):
    from donor_motion import rotation
    data=np.broadcast_to(fields,(len(times),18)).copy()
    for channel,track in channels.items():
        dest={0:0,1:0,2:1,3:2,4:6,5:7,6:8,8:12,9:12,10:13,11:14}[channel]
        value=_sample(track,times)
        data[:,dest:dest+value.shape[1]]=value
    # Node records carry joint orientation, animated Euler rotation, local
    # orientation, scale and a pivot offset in addition to the translation.
    m=rotation(*data[:,6:9].T)
    if fields[3:6].any():m=rotation(*fields[None,3:6].T)@m
    if fields[9:12].any():m=m@rotation(*fields[None,9:12].T)
    m*=data[:,None,12:15]
    result=np.broadcast_to(np.eye(4),(len(times),4,4)).copy()
    result[:,:3,:3]=m
    result[:,:3,3]=data[:,:3]+m@fields[15:18]
    return result


def _skin(t,nodes,times,joints,weights):
    fields,inv,parents=_hierarchy(t)
    check(all(i in parents for i in nodes) and joints.min()>=0 and joints.max()<len(fields),"ANM palette")
    # Descendants without their own channels share the parent's skin matrix.
    # This leaves identity for the stationary branches of an animated map.
    link=np.zeros(len(fields),dtype=np.int32)
    count=1
    for j,parent in parents.items():
        if j in nodes:
            link[j]=count
            count+=1
        elif parent!=-1:link[j]=link[parent]
    active=np.where(weights>0,link[joints],0)
    palette=np.unique(active)
    check(len(palette)*len(times)<=129*3600,"ANM frame budget")
    selected={idx:i for i,idx in enumerate(palette)}
    skin=np.broadcast_to(np.eye(4)[:3],(len(times),max(2,len(palette)),3,4)).copy()
    if nodes:
        bind=np.linalg.inv(inv)
        transforms={0:np.eye(4)}
        for j,parent in parents.items():
            if j not in nodes:continue
            matrix=_local(fields[j],nodes[j],times)
            if parent!=-1:matrix=transforms[link[parent]]@bind[parent]@matrix
            transform=matrix@inv[j]
            transforms[link[j]]=transform
            if link[j] in selected:skin[:,selected[link[j]]]=transform[:,:3]
    check(np.isfinite(skin).all(),"ANM transforms")
    return skin,np.searchsorted(palette,active)


def _uv(t,rows,times,mesh,n):
    from noire_mesh import entries
    from import_motion import packed
    # Draw vertices are contiguous after MDL merge. Materials shared by
    # several draws still use the same pair of UV curves.
    sizes=[words(m,4)[0] for m in entries(t["Mesh"],4096)]
    offsets=np.zeros((len(times),len(rows)+1,2))
    ids=np.zeros(n)
    channels={}
    for i,(ident,row) in enumerate(rows.items(),1):
        check(ident<words(t["Material"],12)[0],"UV material")
        channels[ident]=i
        for axis in (0,1):
            if axis in row:offsets[:,i,axis]=_sample(row[axis],times)[:,0]
    start=0
    draws=t["DrawList"]
    for i in range(words(draws,12)[0]):
        _,index,mat=words(draws,16+116*i,3)
        count=sizes[index]
        ids[start:start+count]=channels.get(mat,0)
        start+=count
    check(n==start and len(rows)<=256,"UV material spans")
    return dict(uvTracks=len(rows)+1,uvPoints=mesh["uv"],uvIndices=packed(ids),uvOffsets=packed(offsets))


def attach(scene,raw,t,label,xyz,joints,weights):
    from import_motion import packed
    nodes,uvs=read(raw)
    if not nodes and not uvs:
        # Some outfit packs contain named, empty clips. Preserve the MDL pose.
        scene["emptyClip"]=True
        return
    duration=max((float(track[0][-1]) for row in (*nodes.values(),*uvs.values())
                  for track in row.values()),default=0.)
    count=max(2,round(duration*30)+1)
    check(count<=3600 and 1<=len(xyz)<=250000,"ANM duration or mesh")
    step=1/30
    times=np.arange(count)*step
    skin,links=_skin(t,nodes,times,joints,weights)
    clip=dict(frames=count,step=step,bones=skin.shape[1],matrices=packed(skin),
              joints=packed(links),weights=packed(weights),points=packed(xyz))
    if uvs:clip.update(_uv(t,uvs,times,scene["meshes"][0],len(xyz)))
    scene["animation"]=dict(controller=label,floorY=float(xyz[:,1].min()),imported=clip)


def data_rows(source,archive,name,index):
    from donor_legacy_noire import load,_label
    _,t,model,_,raw=load(source,archive,name,index)
    check(raw is not None,"ANM name")
    nodes,uvs=read(raw)
    yield dict(key="ANM",offset=12,kind="AnmName",text=_label(raw[12:44]) or name,
               fields=f"{model}\nNodeAnm × {len(nodes)} · UVAnm × {len(uvs)}")
    for group,kind,key,start,stride,names in ((nodes,"NodeAnm","Node",20,196,NODE_NAMES),
                                               (uvs,"UVAnm","Material",16,56,UV_NAMES)):
        for ident,row in group.items():
            pos=start+stride*ident
            title=_label(t[key][pos:pos+48]) or str(ident)
            for channel,(times,values,position) in row.items():
                heading=f"{title} · {names[channel]}"
                for p in range(0,len(times),32):
                    values_text="\n".join(f"{time:.7g} s   "+"   ".join(f"{v:.7g}" for v in sample)
                                        for time,sample in zip(times[p:p+32],values[p:p+32]))
                    yield dict(key=f"{kind}/{ident}/{channel}/{p}",offset=position+p*values.shape[1]*4,
                               kind=kind,text=heading,fields=values_text)

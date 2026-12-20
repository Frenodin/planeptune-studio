"""Read the PS3 PSSG animation set selected in the CPK catalogue."""
import base64
from dataclasses import dataclass
import re
import struct
import numpy as np
from donor_legacy_model import check,_identity
from donor_legacy_motion import _channel
from donor_legacy_pssg import alternate,payload
from import_motion import packed
from ps3_mesh import tree


# BLUS30701 stores every PSSG compressed in its CPK. Avoid a full disc
# extraction for catalogue flags. The actual animation nodes are checked on open.
_ANIMATED=re.compile(
    r"3d/(?:unit/(?:\d+(?:_d)?/)+(?:model\d*|locate)|battle/1100/model03|"
    r"dungeon/0500/(?:000[1456789]|001[0135678])/model01|world/000[1-4]/locator)"
    r"\.pssg(?:#\d+)?",re.I)


def candidate(name):
    return bool(_ANIMATED.fullmatch(name)) or alternate(name.partition("#")[0])


def motion_files(source):
    check(source.game==14,"PSSG game")
    return {(source.archives[arc].name,row[1]) for arc in ("obj_chara","object")
            for key,row in source.table(arc).items() if candidate(key)}


def _float(value):
    return struct.unpack(">f",struct.pack(">I",value))[0]


# Constant parameters occupy four floats even for a scalar. The inactive
# tail of scrollTexCoord and scalar parameters contains unrelated padding.
_WIDTH={"Translation":3,"Rotation":4,"Scale":3,"ShaderInstanceParameter":2,
        "UserAttributeFloat":1,"ShaderInstanceFloatParameter":1}
_AXIS={"Translation":1,"Rotation":6,"Scale":5}


@dataclass
class Track:
    target:str
    kind:str
    times:np.ndarray
    values:np.ndarray
    offset:int
    time_offset:int

    def sample(self,times):
        values=self.values
        quaternion=self.kind=="Rotation"
        if quaternion:
            direction=np.where((values[1:]*values[:-1]).sum(1)<0,-1.,1.)
            values=values*np.r_[1.,np.cumprod(direction)][:,None]
        if len(values)==1:out=np.broadcast_to(values,(len(times),values.shape[1]))
        else:out=np.stack([np.interp(times,self.times,col) for col in values.T],axis=1)
        if quaternion:
            n=np.linalg.norm(out,axis=1,keepdims=True)
            check(np.all(n>1.e-6),"PSSG quaternion")
            out=out/n
        return out


class Animation:
    """Preserve native key times independently of the playback sample grid."""
    def __init__(self,node,tracks):
        self.title=node[1]["id"]
        self.tracks=tracks
        starts=[float(t.times[0]) for t in tracks]
        stops=[float(t.times[-1]) for t in tracks]
        if "constantChannelEndTime" in node[1]:stops.append(_float(node[1]["constantChannelEndTime"]))
        start=min(starts)
        end=max(stops)
        check(np.isfinite([start,end]).all() and -60<=start<=end<=120 and end-start<60,"PSSG time")
        # Prefer the coarsest authored 24/30/48/60 Hz grid that preserves
        # key timing. Off-grid keys remain exact in the graph and use 120 Hz
        # samples only where the regular grids cannot represent the curve.
        instants=np.unique(np.concatenate([t.times for t in tracks]+[np.array([end])]))
        fps=120
        for rate in (24,30,48,60):
            frames=instants*rate
            if np.all(np.abs(frames-np.rint(frames))<.001):
                fps=rate
                break
        count=max(2,round((end-start)*fps)+1)
        check(count<=3600,"PSSG frames")
        self.step=1/fps
        self.times=start+np.arange(count)*self.step
        self.times[-1]=end


class Library:
    def __init__(self,source,archive,name,index):
        _identity(source,archive,name,index)
        arc,=(k for k,p in source.archives.items() if p.name==archive)
        key=name.rsplit("#",1)[0]
        self.path=key
        self.offsets={}
        data=payload(source,arc,key)
        nodes=tree(data,locations=self.offsets)
        self.asset=arc,key,nodes
        self.nodes=nodes
        self.channels={n[1]["id"]:n[1] for n in nodes["ANIMATIONCHANNEL"]}
        self.blocks={n[1]["id"]:n for n in nodes["ANIMATIONCHANNELDATABLOCK"]}
        self.clips={n[1]["id"]:n for n in nodes["ANIMATION"]}
        check(0<len(self.clips)==len(nodes["ANIMATION"])<=4096,"PSSG animation set")
        self.names=sorted(self.clips)

    def track(self,ref,initial):
        tag,d,_,_=ref
        target=d["targetName"]
        if tag=="CONSTANTCHANNEL":
            kind=d["keyType"]
            check(len(d["value"])==16,"PSSG constant")
            values=np.frombuffer(d["value"],">f4",4).reshape(1,4)
            offset=self.offsets[id(ref)]
            time_offset=0
            times=np.asarray([initial])
        else:
            check(tag=="CHANNELREF","PSSG channel")
            link=self.channels[d["channel"].removeprefix("#")]
            node=self.blocks[link["valueBlock"].removeprefix("#")]
            timer=self.blocks[link["timeBlock"].removeprefix("#")]
            kind=node[1]["keyType"]
            count=node[1]["keyCount"]
            width=4 if kind=="ShaderInstanceParameter" else _WIDTH[kind]
            check(timer[1]["keyType"]=="Time" and 1<=count==timer[1]["keyCount"]<=65536
                  and len(timer[2])==12+4*count and len(node[2])==12+4*width*count,"PSSG keys")
            times=np.frombuffer(timer[2],">f4",count,12).astype(float)
            values=np.frombuffer(node[2],">f4",count*width,12).reshape(count,width)
            offset=self.offsets[id(node)]
            time_offset=self.offsets[id(timer)]
        values=values[:,:_WIDTH[kind]].astype(float)
        check(np.isfinite(times).all() and np.all(times[1:]>=times[:-1]) and
              np.isfinite(values).all(),"PSSG finite keys")
        return Track(target,kind,times,values,offset,time_offset)

    def select(self,name=None):
        if name is None:name=self.names[0]
        check(name in self.clips,"PSSG clip selection")
        node=self.clips[name]
        count=node[1]["channelCount"]+node[1]["constantChannelCount"]
        check(0<count==len(node[3])<=4096,"PSSG track count")
        start=_float(node[1].get("constantChannelStartTime",0))
        return Animation(node,[self.track(q,start) for q in node[3]])


def _library(source,archive,name,index):
    path=name.rsplit("#",1)[0]
    check(source.game==14 and (path.lower().endswith(".pssg") or alternate(path)),"PSSG source")
    key=(archive,name,index)
    old,lib=getattr(source,"_pssg_motion",(None,None))
    if old!=key:
        lib=Library(source,*key)
        source._pssg_motion=key,lib
    return lib


def describe(source,archive,name,index,member=None):
    lib=_library(source,archive,name,index)
    clip=lib.select(member)
    channels=[]
    ids={}
    limit=0
    for track in clip.tracks:
        number=ids.setdefault(track.target,len(ids))
        axis=_AXIS.get(track.kind,12)
        sampled=track.sample(clip.times)
        row=_channel(number,track.target,axis,track.offset,track.times,track.values,sampled)
        if track.time_offset:row["offsets"]=[track.time_offset,track.offset]
        limit+=len(row["values"])+len(row["keys"])+256
        check(limit<=30<<20,"PSSG graph size")
        channels.append(row)
    ordinal=lib.names.index(clip.title)
    return dict(member=clip.title,members=lib.names,skeleton=name,model=f"{name}@motion/{ordinal}.pssg",
                tracks=len(ids),channels=channels,frames=len(clip.times),start=float(clip.times[0]),
                step=clip.step,seconds=clip.step*len(clip.times))


def _transforms(nodes):
    result={}
    def branch(node,parent):
        tag,d,_,kids=node
        if tag not in ("ROOTNODE","NODE","RENDERNODE","JOINTNODE","SKINNODE"):return
        key=d.get("id")
        check(key and key not in result,"PSSG transform name")
        local=np.eye(4)
        for child in kids:
            if child[0]=="TRANSFORM":
                check(len(child[2])==64,"PSSG local transform")
                local=np.frombuffer(child[2],">f4").reshape(4,4).T.astype(float)
                check(np.isfinite(local).all(),"PSSG transform values")
        result[key]=(parent,local)
        for child in kids:branch(child,key)
    for root in nodes["ROOTNODE"]:branch(root,None)
    return result


def _local(bind,channels,times):
    """PSSG keys replace the local TRS; unkeyed components stay in scene space."""
    if not channels:return bind
    result=np.broadcast_to(bind,(len(times),4,4)).copy()
    if "Translation" in channels:result[:,:3,3]=channels["Translation"].sample(times)
    if "Rotation" in channels or "Scale" in channels:
        from pssg_motion import rotation
        scale=np.linalg.norm(bind[:3,:3],axis=0)
        if "Rotation" in channels:
            rot=rotation(channels["Rotation"].sample(times))
        else:
            rot=bind[:3,:3]/np.where(scale>1.e-10,scale,1.)
        if "Scale" in channels:
            values=channels["Scale"].sample(times)[:,None,:]
        else:values=scale
        result[:,:3,:3]=rot*values
    return result


def _world(hierarchy,channels,times,labels):
    computed={}
    def visit(key):
        if key not in computed:
            parent,bind=hierarchy[key]
            matrix=_local(bind,channels.get(key),times)
            if parent is not None:matrix=visit(parent)@matrix
            computed[key]=matrix
        return computed[key]
    return [visit(k) for k in labels]


def _skin_stream(stream,blocks,count,n):
    values={}
    for row in stream[3][1:]:
        block=blocks[row[1]["dataBlock"].removeprefix("#")]
        attrs=[x[1] for x in block[3] if x[0]=="DATABLOCKSTREAM"]
        d=attrs[row[1].get("subStream",0)]
        tag=d["renderType"]
        if tag not in ("SkinWeights","SkinIndices"):continue
        raw,=(x[2] for x in block[3] if x[0]=="DATABLOCKDATA")
        kind,dtype,width=("float4",">f4",16) if tag=="SkinWeights" else ("uchar4","u1",4)
        check(d["dataType"]==kind and d["stride"]==width and d["offset"]==0 and
              block[1]["elementCount"]==n and len(raw)==width*n,"PSSG skin stream")
        values[tag]=np.frombuffer(raw,dtype).reshape(n,4)
    indices=values["SkinIndices"].astype(int)
    weights=values["SkinWeights"].astype(float)
    check(np.isfinite(weights).all() and weights.min()>=0 and indices.max()<count and
          np.allclose(weights.sum(1),1.,atol=.001),"PSSG weights")
    return indices,weights


def _skin_layout(nodes):
    skeleton,=nodes["SKELETON"]
    skin,=nodes["SKINNODE"]
    labels=[q[1]["joint"].removeprefix("#") for q in nodes["SKINJOINT"]]
    check(0<len(labels)==len(set(labels))==skin[1]["jointCount"]==skeleton[1]["matrixCount"]<=256
          and skin[1]["skeleton"]=="#"+skeleton[1]["id"],"PSSG skeleton")
    inv=np.stack([np.frombuffer(v[2],">f4").reshape(4,4).T
                  for v in skeleton[3] if v[0]=="INVERSEBINDMATRIX"]).astype(float)
    check(len(inv)==len(labels) and np.isfinite(inv).all(),"PSSG inverse bind")
    return labels,inv


def _merge(meshes):
    def join(key):return base64.b64encode(b"".join(base64.b64decode(m[key]) for m in meshes)).decode("ascii")
    parts=[]
    count=0
    for m in meshes:
        n=len(base64.b64decode(m["positions"]))//12
        for part in m["parts"]:
            tri=np.frombuffer(base64.b64decode(part["indices"]),"<i4")
            check(tri.min()>=0 and tri.max()<n,"PSSG draw bounds")
            parts.append(dict(part,indices=base64.b64encode((tri+count).astype("<i4").tobytes()).decode("ascii")))
        count+=n
    check(0<count<=250000,"PSSG animation vertices")
    return dict(positions=join("positions"),normals=join("normals"),uv=join("uv"),parts=parts)


def _locator_mesh(scene,labels,origin):
    """Render the animated locator positions explicitly, including marker-only files."""
    from PIL import Image
    from classic_world import png
    colors=((80,215,221),(249,167,63),(206,152,248),(112,216,129))
    scale=max(.01,float(np.linalg.norm(np.ptp(origin,axis=0)))*.019)
    basis=np.vstack([np.eye(3),-np.eye(3)])
    # Give the front spike more length so rotations can be seen as well.
    positions=basis.copy()
    positions[2]*=1.65
    coords=(origin[:,None,:]+scale*positions[None]).reshape(-1,3)
    parts=[]
    for i,label in enumerate(labels):
        indices=np.array([[0,1,2],[1,3,2],[3,4,2],[4,0,2],[1,0,5],[3,1,5],[4,3,5],[0,4,5]],"<i4")+6*i
        color=i%len(colors)
        key="locator"+str(color)
        if key not in scene["textures"]:
            scene["textures"][key]=base64.b64encode(png(Image.new("RGB",(2,2),colors[color]))).decode("ascii")
        parts.append(dict(texture=key,sourcePart="Node · "+label,
                          indices=base64.b64encode(indices.tobytes()).decode("ascii")))
    return dict(positions=packed(coords),normals=packed(np.tile(basis,(len(labels),1))),
                uv=packed(np.zeros((len(coords),2))),parts=parts)


class Rig:
    """Share a single bind pose and material table across all takes in one PSSG."""
    def __init__(self,source,archive,name,index,lib):
        from donor_legacy_pssg import _walk,scene
        nodes=lib.nodes
        self.hierarchy=_transforms(nodes)
        self.skinned=bool(nodes["SKELETON"])
        if self.skinned:
            self.labels,self.inverse=_skin_layout(nodes)
            check(set(self.labels)<=self.hierarchy.keys(),"PSSG palette target")
        else:
            self.labels=list(dict.fromkeys(q[1]["targetName"] for n in nodes["ANIMATION"] for q in n[3]
                                           if q[1]["targetName"] in self.hierarchy))
            check(0<len(self.labels)<1024,"PSSG locator count")
        meshes=[]
        indices=[]
        weights=[]
        spans=[]
        if nodes["RENDERDATASOURCE"]:
            base=scene(source,archive,name,index,True,asset=lib.asset)
            meshes=base["meshes"]
            instances=[(tag,d) for root in nodes["ROOTNODE"] for tag,d,_ in _walk(root,np.eye(4))]
            streams={q[1]["id"]:q for q in nodes["RENDERDATASOURCE"]}
            blocks={q[1]["id"]:q for q in nodes["DATABLOCK"]}
            for (tag,d),mesh in zip(instances,meshes,strict=True):
                count=len(base64.b64decode(mesh["positions"]))//12
                check(0<count<=250000,"PSSG vertices")
                if self.skinned:
                    check(tag=="MODIFIERNETWORKINSTANCE","PSSG skin draw")
                    stream=streams[d["indices"].removeprefix("#")]
                    j,w=_skin_stream(stream,blocks,len(self.labels),count)
                else:
                    # Animated locators in the dungeon are siblings of the
                    # static floor. Do not assign their motion to the floor.
                    j=np.zeros((count,4),int)
                    w=np.zeros((count,4))
                    w[:,0]=1.
                spans.append((d["shader"].removeprefix("#"),count))
                indices.append(j)
                weights.append(w)
        else:
            base=dict(meshes=meshes,textures={},missingDiffuse=0,textureIssues=[],nodeOnly=True)
        if not self.skinned:
            rest=_world(self.hierarchy,{},np.array([0.]),self.labels)
            centers=np.stack([m[:3,3] for m in rest])
            self.inverse=np.tile(np.eye(4),(len(self.labels),1,1))
            self.inverse[:,:3,3]=-centers
            meshes.append(_locator_mesh(base,self.labels,centers))
            j=np.zeros((len(self.labels)*6,4),int)
            j[:,0]=np.repeat(np.arange(len(self.labels))+1,6)
            w=np.zeros_like(j,float)
            w[:,0]=1.
            indices.append(j)
            weights.append(w)
            spans.append(("",len(w)))
        self.spans=spans
        self.mesh=_merge(meshes)
        self.scene=dict(base,meshes=[self.mesh])
        self.joints=packed(np.concatenate(indices))
        self.weights=packed(np.concatenate(weights))
        self.floor=float(np.frombuffer(base64.b64decode(self.mesh["positions"]),"<f4")[1::3].min())

    def _uv(self,tracks,times):
        ids={}
        groups=[np.zeros((len(times),2))]
        spans=[]
        for name,count in self.spans:
            if name not in ids:
                track=tracks.get(name)
                ids[name]=len(groups) if track else 0
                if track:groups.append(track.sample(times))
            spans.append(np.full(count,ids[name]))
        if len(groups)==1:return {}
        check(len(groups)<=257,"PSSG animated materials")
        return dict(uvTracks=len(groups),uvPoints=self.mesh["uv"],uvIndices=packed(np.concatenate(spans)),
                    uvOffsets=packed(np.stack(groups,axis=1)))

    def render(self,clip):
        n=len(clip.times)
        bones=len(self.labels)+int(not self.skinned)
        check(n*max(2,bones)<=3600*129,"PSSG animation budget")
        channels={}
        uv={}
        for track in clip.tracks:
            if track.kind in _AXIS:
                channels.setdefault(track.target,{})[track.kind]=track
            elif track.kind=="ShaderInstanceParameter" and track.target.endswith("#scrollTexCoord"):
                uv[track.target.removeprefix("#").rsplit("#",1)[0]]=track
        poses=_world(self.hierarchy,channels,clip.times,self.labels)
        matrices=np.broadcast_to(np.eye(4)[:3],(n,max(bones,2),3,4)).copy()
        for i,(world,inv) in enumerate(zip(poses,self.inverse)):
            matrices[:,i+int(not self.skinned)]=(world@inv)[...,:3,:]
        check(np.isfinite(matrices).all() and np.abs(matrices).max()<1.e8,"PSSG motion matrix")
        imported=dict(frames=n,step=clip.step,bones=matrices.shape[1],points=self.mesh["positions"],
                      joints=self.joints,weights=self.weights,matrices=packed(matrices))
        if uv:imported.update(self._uv(uv,clip.times))
        animation=dict(controller=clip.title,floorY=self.floor,imported=imported)
        return dict(self.scene,animation=animation)


def model(source,archive,name,index):
    file,marker,label=name.rpartition("@motion/")
    check(marker and re.fullmatch(r"[0-9]{1,4}\.pssg",label),"PSSG take")
    lib=_library(source,archive,file,index)
    ordinal=int(label[:-5])
    check(ordinal<len(lib.names),"PSSG clip index")
    if not hasattr(lib,"rig"):lib.rig=Rig(source,archive,file,index,lib)
    return lib.rig.render(lib.select(lib.names[ordinal]))

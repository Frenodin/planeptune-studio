"""Neptunia U / MegaTagmension stage triangles and mission placements.

FIELD lists the stage. Its geometry, environment and spatial collision grids
live in a separate CAT. A mission contains one or more actions per locator.
"""
import math
import re
import struct
import numpy as np
from action_u import directory,words
from classic_world import cell
from donor_legacy_layout import layout,add
from donor_legacy_world import row
from donor_legacy_tmd import _groups,_slice,scene
from donor_world import check
from world_collision import collider


_STAGE=re.compile(r"bg/bg(\d\d)_(\d\d)\.cat")
_MISSION=re.compile(r"bg/(?:colosseum|floor|main|sub|multi|story)/[a-z0-9_]+\.cat")


def catalog(source,rows):
    return {name:(arc,i) for name,arc,i in rows if
            (_STAGE.fullmatch(arc) or _MISSION.fullmatch(arc)) and
            re.fullmatch(r"(?:data|texture|6|9|11)#\d+",name[len(arc)+1:])}


def _cat(source,archive,only=None):
    """Read the selected binary sections and their original names."""
    path=source.path(archive)
    with path.open("rb") as stream:
        index={(k,i):(p,n) for k,i,p,n in directory(stream,path.stat().st_size)}
        labels=_groups(stream,index)
        check(labels,"stage CAT labels")
        chosen={key:(pos,n) for key,(pos,n) in index.items() if key[0]==9 and
                (only is None or labels[key] in only)}
        check(sum(n for p,n in chosen.values())<=96<<20,"stage CAT size")
        chunks={labels[key]:_slice(stream,p,n) for key,(p,n) in chosen.items()}
        return labels,chunks


class _Reader:
    def __init__(self,b):
        self.b=b
        self.p=0

    def take(self,fmt):
        fmt="<"+fmt
        n=struct.calcsize(fmt)
        check(self.p+n<=len(self.b),"placement record")
        out=struct.unpack_from(fmt,self.b,self.p)
        self.p+=n
        check(all(not isinstance(x,float) or math.isfinite(x) for x in out),"placement number")
        return out

    def word(self):
        return self.take("I")[0]

    def count(self):
        n=self.word()
        check(n<=4096,"placement count")
        return n

    def label(self):
        n=self.take("B")[0]
        check(self.p+n<=len(self.b),"placement string")
        self.p+=n
        return self.b[self.p-n:self.p].decode("cp932")

    def peek(self):
        p=self.p
        if p==len(self.b):return ""
        title=self.label()
        self.p=p
        return title

    def done(self):
        check(self.p==len(self.b),"placement trailing data")


def _field(raw):
    r=_Reader(raw)
    check(r.label()=="Ver." and r.take("II")== (101,1),"mission version")
    stage=r.label()
    check(re.fullmatch(r"bg\d\d(?:_\d\d)?",stage),"mission background")
    check(r.take("II")== (0,0),"mission background data")
    extra=[]
    for _ in range(r.count()):extra.append((r.label(),r.take("9f")))
    r.done()
    if "_" not in stage:stage+="_00"
    return "bg/"+stage+".cat",extra


def _enemy(r):
    # The display label is not a reliable selector: a node called "Solo"
    # can have a Group block, or even both Solo and Group actions.
    actions=[]
    while r.peek() in ("Group","Solo"):
        mode=r.label()
        variants=[]
        for _ in range(5 if mode=="Group" else 1):
            ident,attribute=r.label(),r.label()
            count,level,a,b,weight,flags,target=r.take("ii2fiBi")
            variants.append(dict(name=ident,attribute=attribute,count=count,level=level,
                                 factors=[a,b],value=weight,flags=flags,target=target))
        kind=r.word()
        arg=r.label() if kind==3 else r.word()
        end=r.take("B")[0]
        actions.append(dict(mode=mode,variants=variants,condition=kind,argument=arg,end=end))
        check(len(actions)<=64,"mission enemy actions")
    return actions


def _barrier(r):
    check(r.label()=="Box","barrier shape")
    box=r.take("6f")
    check(r.label()=="EffectOut","barrier effect")
    effect=r.take("IB")
    actions={}
    while r.peek() in ("AppearOut","EndOut"):
        op=r.label()
        check(op not in actions,"barrier action")
        kind=r.word()
        target=r.label() if (op,kind) in (("EndOut",3),("AppearOut",12)) else r.word()
        actions[op]=[kind,target]
    return dict(box=box,effect=effect,**actions)


def _records(data,game,kind,raw):
    r=_Reader(raw)
    if kind=="data":check(r.label()=="Ver." and r.word()==100,"stage version")
    for j in range(r.count()):
        start=r.p
        name=r.label()
        p=r.take("9f")
        fields=dict(section=kind,offset=start,rotation=p[3:6],scale=p[6:9])
        target="trigger"
        title=name
        if kind=="ENEMY":
            actions=fields["actions"]=_enemy(r)
            labels=[v["name"] for a in actions for v in a["variants"] if v["count"]]
            if actions:target="enemy"
            if labels:title+=" · "+", ".join(labels)
        elif kind=="OBJECT":
            fields.update(_barrier(r))
            target="switch"
        elif kind=="EVENT":
            if r.peek() in ("TutorialOut","ItemOut","EscapeOut"):
                action=r.label()
                fields[action]=r.take("3i")
            if name=="Start" or name.startswith(("AreaEscape","AreaGoal")):target="warp"
            if name=="AreaItem":target="treasure"
        add(data,game,j,title,np.array(p[:3])*.01,target,yaw=p[4],tag=name,fields=fields)
    r.done()


def _mission(source,archive,ident):
    chunks=_cat(source,archive)[1]
    stage,extra=_field(chunks["FIELD"])
    out=layout(ident,archive)
    out["dungeon"].update(stage=stage,transforms=extra)
    for name in ("OBJECT","ENEMY","EVENT"):_records(out,source.game,name,chunks[name])
    return stage,out


def _triangles(b):
    h=words(b,0,16)
    n=h[2]*h[3]
    check(h[:2]==(64,0) and 0<n<=1_000_000 and h[10:13]==(64,len(b),len(b)),"collision grid")
    starts=np.frombuffer(b,"<u4",n,64).astype(np.int64)
    check(starts[0]>=64+n*4 and starts[-1]+16<=len(b) and (np.diff(starts)>=16).all(),"collision cells")
    end=np.append(starts[1:],len(b))
    counts=np.frombuffer(b,"<u4")[starts//4]
    check(not (starts%4).any() and np.array_equal(end-starts,16+80*counts.astype(np.int64)),"collision sizes")
    chunks=[np.ndarray((int(size),3,3),"<f4",b,int(p)+32,(80,16,4))
            for p,size in zip(starts,counts) if size]
    if not chunks:return np.empty((0,3,3))
    points=np.concatenate(chunks).astype(float)*.01
    check(np.isfinite(points).all(),"collision coordinates")
    return points


def _ground(b):
    tris=_triangles(b)
    if not len(tris):return
    # Some boundaries occur in both neighbouring cells. Do not join opposite
    # winding, since this would lose real two-sided source faces.
    _,keep=np.unique(tris,axis=0,return_index=True)
    v,indices=np.unique(tris[np.sort(keep)].reshape(-1,3),axis=0,return_inverse=True)
    return collider(v,indices.reshape(-1,3))


def _grid(b):
    magic,version,start,size,*head=struct.unpack_from("<4sIII7fII",b)
    count=head[7]
    check((magic,version,start,size)==(b"TIT\0",131072,16,52) and 0<count<=4096,"TIT grid")
    pos=52+20*count
    for i in range(count):
        x,z,w,h,p=struct.unpack_from("<ffIII",b,52+i*20)
        # Empty floors use a 0 × 0 rectangle and a sentinel origin.
        check(p==pos and (w==0)==(h==0) and w*h<=(len(b)-p)//4,"TIT layer")
        if not w:x=z=None
        pos=p+w*h*4
        data=np.frombuffer(b,"<u2",2*w*h,p).reshape(h,w,2)
        yield i,p,(x,z,w,h),head,data
    check(pos==len(b),"TIT trailing data")


def _layers(source,table):
    cached=getattr(source,"_cat_layouts",None)
    if cached is None:
        cached={}
        for name,(arc,ident) in table.items():
            if not name.endswith("/9#0") or not _MISSION.fullmatch(arc):continue
            stage,logic=_mission(source,arc,ident)
            cached.setdefault(stage,[]).append(logic)
        source._cat_layouts=cached
    return cached


def _collect(source,table,stage,mission):
    objects,images,meta=cell(source,stage)
    _,part=_STAGE.fullmatch(stage).groups()
    meta["titleRu"]=f"{part} · Арена {stage[3:-4]}"
    meta["titleEn"]=f"{part} · Arena {stage[3:-4]}"
    labels,chunks=_cat(source,stage)
    for k,i in labels:
        if k!=0:continue
        name=stage+"/data#"+str(i)
        arc,ident=table[name]
        extra,textures=scene(source,arc,name,ident,True,world=True)
        for label,view,refs in extra:objects.append((labels[k,i],view,refs))
        images.update(textures)
    check(objects,"CAT stage models")
    colliders=[]
    for label,b in chunks.items():
        if label.endswith(("_G","_W","_R")):
            group=_ground(b)
            if group:colliders.append(group)
    meta["_colliders"]=dict(ground=colliders)
    meta["_noVisualCollision"]=True
    layouts=sorted(_layers(source,table).get(stage,()),key=lambda x:x["path"]!=mission)
    if "data" in chunks:
        base=layout(table[stage+"/data#0"][1],stage)
        _records(base,source.game,"data",chunks["data"])
        if base["entries"]:layouts.append(base)
    if layouts:meta["_logic"]=layouts
    return objects,images,meta


def cells(source,table,asset):
    archive=table[asset][0]
    mission=None
    if _MISSION.fullmatch(archive):
        mission=archive
        archive=_field(_cat(source,archive,{"FIELD"})[1]["FIELD"])[0]
    code,chosen=_STAGE.fullmatch(archive).groups()
    stages={m[2]:arc for arc,_ in table.values() if (m:=_STAGE.fullmatch(arc)) and m[1]==code}
    check(chosen in stages,"missing CAT stage")
    return code,chosen,((k,_collect(source,table,stage,mission)) for k,stage in sorted(stages.items()))


def data_rows(source,table,asset):
    archive,ident=table[asset]
    labels,chunks=_cat(source,archive)
    tag=asset[len(archive)+1:]
    if tag=="11#0":
        for j,((k,i),label) in enumerate(labels.items()):
            segment={0:"data",1:"texture"}.get(k,str(k))
            path=f"{archive}/{segment}#{i}"
            yield dict(row(j,"CAT",label,path,16+32*j),link=path)
        return
    check(tag.startswith("9#"),"CAT data entry")
    name=labels[9,int(tag[2:])]
    b=chunks[name]
    if name.endswith("_I"):
        for i,p,(x,z,w,h),head,values in _grid(b):
            active=values[:,:,1]!=255
            samples=values[:,:,0][active]
            yield row(i,"TIT",name,dict(x=x,z=z,width=w,height=h,origin=head[1:4],step=head[4:7],
                occupied=int(active.sum()),range=[int(samples.min()),int(samples.max())] if samples.size else []),p)
    elif name.endswith(("_G","_W","_R")):
        v=_triangles(b)
        yield row(0,"CAT",name,dict(grid=words(b,8,2),triangles=len(v),stride=80))
        for i in range(0,len(v),32):
            yield row(i+1,"Triangle",name+" · "+str(i),v[i:i+32].tolist())
    elif name in ("mapbin","param"):
        yield row(0,"CAT",name,struct.unpack(f"<{len(b)//4}f",b))
    elif name=="FIELD":
        stage,extra=_field(b)
        yield row(0,name,stage,extra)
    elif name in ("data","OBJECT","ENEMY","EVENT"):
        data=layout(ident,archive)
        _records(data,source.game,name,b)
        yield row(0,name,archive,dict(count=len(data["entries"])))
        for j,record in enumerate(data["records"]):
            locator=record["locator"]
            details=next(v[0] for k,v in locator.items() if k.startswith("type_"))
            yield row(j+1,name,locator["name_"],locator,details["offset"])

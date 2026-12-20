"""Catalog and graph the native Tamsoft TMO0/TMO1 and Noire ANM records."""
import re
import struct
import numpy as np
from action_u import directory,words
from donor_legacy_model import check,_records,_identity
from import_motion import packed


PACKAGES=(".tactpkg",".tdemopkg")
MAGIC=re.compile(rb"tmo1\x10\0\0\0[\0\x01]\0\0\0")


def _candidate(game,name):
    base=name.lower().split("#",1)[0].split("@motion/",1)[0]
    if game in (8,9):return base.endswith((".cat/2",".cat/3",".cat/6"))
    return base.endswith((".tmo2",".tcm",".btmv","_mot.cat/3","mot/action.cat/0",*PACKAGES))


def _keys(header):
    if header[:4] not in (b"tmo0",b"tmo1") or len(header)<64:return False
    if words(header,4)[0]==96:
        return len(header)>=140 and bool(words(header,132)[0])
    return bool(words(header,52 if header[:4]==b"tmo1" else 48)[0])


def motion_files(source):
    """Reuse the shared index. Skip CAT name sections and clips with no keys."""
    check(source.game in (8,9,10),"motion game")
    from donor_cat_channels import lip,material
    groups={}
    hits=set()
    for i,(arc,key,size,offset) in _records(source).items():
        if source.game in (8,9) and (lip(key) or material(key)):
            if size>=40:hits.add((arc,i))
        elif source.game==8 and re.fullmatch(r"adv/[^/]+/[^/]+\.cat/9#(?:[2-9]|\d{2,})",key):
            if size>=128:hits.add((arc,i))
        elif size>=16 and (_candidate(source.game,key) or source.game in (8,9) and
                           key.startswith("sfx/") and ".cat/9#" in key and size<=8<<20):
            groups.setdefault(arc,[]).append((i,size,offset))
    for arc,items in groups.items():
        package=arc.lower().endswith(PACKAGES)
        with source.path(arc).open("rb") as f:
            for i,size,offset in items:
                f.seek(offset)
                if source.game in (8,9) and arc.startswith("sfx/") and ".cat/9#" in _records(source)[i][1]:
                    from donor_cat_effects import has_motion
                    if has_motion(f.read(size)):hits.add((arc,i))
                elif package:
                    # Every shipped package starts its first complete TMO before
                    # 26 KiB. Continue in overlapping blocks for other builds.
                    rest=size
                    previous=b""
                    while rest>0:
                        chunk=f.read(min(rest,65536))
                        if not chunk:break
                        rest-=len(chunk)
                        data=previous+chunk
                        if any(_keys(data[m.start():m.start()+64]) for m in MAGIC.finditer(data)):
                            hits.add((arc,i))
                            break
                        previous=data[-63:]
                elif arc.lower().endswith(".btmv"):
                    frames,draws,typ,res=struct.unpack("<fIII",f.read(16))
                    if (frames.is_integer() and 1<=frames<=3600 and 1<=draws<=4096 and
                        typ<=1 and not res and size==16+frames*draws):hits.add((arc,i))
                elif _keys(f.read(min(144,size))):hits.add((arc,i))
    return hits


def _bytes(source,archive,name,index):
    _identity(source,archive,name,index)
    _,_,size,offset=_records(source)[index]
    check(16<=size<=96<<20 and _candidate(source.game,name),"TMO record")
    key,payload=getattr(source,"_legacy_motion_package",(None,None))
    if key==(archive,index):return payload
    with source.path(archive).open("rb") as f:
        f.seek(offset)
        b=f.read(size)
        check(len(b)==size,"TMO truncated")
    if archive.lower().endswith(PACKAGES):source._legacy_motion_package=((archive,index),b)
    return b


def _cat_names(source,archive):
    from donor_legacy_tmd import _groups
    if not archive.lower().endswith(".cat"):return {}
    cache=getattr(source,"_legacy_cat_names",None)
    if cache is None:cache=source._legacy_cat_names={}
    if archive not in cache:
        path=source.path(archive)
        with path.open("rb") as f:
            members={(k,i):(at,n) for k,i,at,n in directory(f,path.stat().st_size,ninja=source.game==10)}
            if source.game!=10:cache[archive]=_groups(f,members)
            else:
                cache[archive]={}
                if (3,0) in members:
                    pos,size=members[3,0]
                    check(size<=1<<20,"TMO labels")
                    f.seek(pos)
                    for j,line in enumerate(f.read(size).splitlines(),1):
                        cache[archive][3,j]=line.split(b",",1)[0].decode("cp932","replace").strip()
    return cache[archive]


def _directory(data,origin,end):
    check(0<=origin<=end-36 and end<=len(data),"TMO directory")
    n=words(data,origin+32)[0]
    check(n<=4096 and origin+36+72*n<=end,"TMO package")
    for i in range(n):
        pos=origin+36+72*i
        title=data[pos:pos+64].split(b"\0",1)[0].decode("cp932","replace")
        offset,length=words(data,pos+64,2)
        start=origin+offset
        check(offset>=36+72*n and start+length<=end,"TMO member")
        yield i,title,start,start+length


def _members(source,archive,name,data):
    if archive.lower().endswith(PACKAGES):
        # Follow the outer directory. TMO ordinals stay stable when camera
        # and per-draw visibility sections are added to the same selection.
        sections={}
        for _,_,lo,hi in _directory(data,0,len(data)):
            tag=data[lo:min(hi,lo+28)].split(b"\0",1)[0]
            if tag in (b"acttmo_pkg",b"tmo_files",b"cam_mot_files",b"acttmv_pkg",b"tmv_files"):
                check(tag not in sections,"TMO duplicate section")
                sections[tag]=(lo,hi)
        check(b"acttmo_pkg" in sections or b"tmo_files" in sections,"TMO directory")
        for tag,prefix in ((b"acttmo_pkg",""),(b"tmo_files",""),(b"cam_mot_files","CAM "),
                           (b"acttmv_pkg","VIS "),(b"tmv_files","VIS ")):
            if tag not in sections:continue
            for i,title,start,end in _directory(data,*sections[tag]):
                check(end-start>=(16 if prefix=="VIS " else 64),"TMO member size")
                if prefix=="VIS " or _keys(data[start:min(end,start+144)]):
                    yield f"{prefix}{i:03}   {title}",(start,end,None if prefix else i)
        return
    label=name.rsplit("/",1)[-1]
    if archive.lower().endswith(".cat"):
        kind,number=map(int,label.split("#"))
        label=_cat_names(source,archive).get((kind,number)) or label
    yield label,(0,len(data),None)


def _select(source,archive,name,index,member):
    check(source.game in (8,9,10),"TMO game")
    data=_bytes(source,archive,name,index)
    entries=dict(_members(source,archive,name,data))
    if member is None and entries:member=next(iter(entries))
    if member and member not in entries and member.isdecimal():
        member=next((k for k,v in entries.items() if v[2]==int(member)),member)
    check(member in entries,"TMO selection")
    start,end,ordinal=entries[member]
    if member.startswith("VIS ") or archive.lower().endswith(".btmv"):
        clip=Visibility(memoryview(data)[start:end],start)
    else:clip=Clip(memoryview(data)[start:end],start)
    return clip,list(entries),member,ordinal


class Visibility:
    """BTMV stores one visibility byte per frame, grouped by source draw."""
    def __init__(self,raw,offset=0):
        self.offset=offset
        frames,self.count,typ,res=struct.unpack_from("<fIII",raw)
        check(frames.is_integer() and 1<=frames<=3600 and 1<=self.count<=4096 and
              typ<=1 and not res and 0<=len(raw)-16-frames*self.count<16,"BTMV layout")
        n=int(frames)
        self.last=n-1
        self.rows=np.frombuffer(raw,"u1",n*self.count,16).reshape(self.count,n)
        check(self.rows.max()<=1,"BTMV value")

    def curves(self):
        for i,visible in enumerate(self.rows):
            change=np.flatnonzero(np.r_[True,visible[1:]!=visible[:-1]])
            # Keep both the last held sample and the first changed sample.
            keys=np.unique(np.r_[change,np.maximum(0,change-1),self.last])
            yield _channel(i,f"Draw {i}",12,self.offset+16+i*(self.last+1),keys/60.,
                           visible[keys,None],visible[:,None])


class Clip:
    """Nine local channels per joint. TMO0 cameras have an extended header."""
    def __init__(self,raw,offset=0):
        self.offset=offset
        ninja=raw[:4]==b"tmo1"
        h=words(raw,0,16)
        self.camera=raw[:4] in (b"tmo0",b"tmo1") and h[1]==96
        if self.camera:
            h=words(raw,0,36)
            prefix=21
            wide=h[24]
        else:
            check((ninja and h[1]==16 and h[4]==1) or
                  (raw[:4]==b"tmo0" and h[1]==12 and h[3]==1),"TMO header")
            prefix=int(ninja)
            wide=h[2]
        self.unit=struct.unpack_from("<f",raw,12)[0] if ninja and not self.camera else 10.
        check(wide in (0,1) and self.unit in (10.,1000.),"TMO coding")
        frame=h[4+prefix]
        ids,total,table,length,start=h[9+prefix:14+prefix]
        check(64<=ids<=frame<=len(raw)-4,"TMO frame descriptor")
        self.last,self.count=struct.unpack_from("<HH",raw,frame)
        check(0<=self.last<3600 and 1<=self.count<=512 and total==9*self.count and
              ids+4*self.count<=frame and frame+4<=table and table+12*total<=start and
              0<length<=4000000 and start+length*(8 if wide else 4)<=len(raw),"TMO layout")
        self.ids=words(raw,ids,self.count)
        check(not self.camera or self.count==3,"TMO camera")
        self.wide=bool(wide)
        self.table=table
        self.tracks=np.frombuffer(raw,"<u4",3*total,table).reshape(self.count,9,3)
        check(np.max(self.tracks[:,:,0].astype(int)+self.tracks[:,:,1])<=length,"TMO keys")
        dtype=[("time","<i2"),("pad","<u2"),("value","<f4")] if wide else [("time","<i2"),("value","<i2")]
        self.keys=np.frombuffer(raw,dtype,length,start)
        check(np.isfinite(self.keys["value"]).all(),"TMO values")
        self.frames=np.arange(self.last+1,dtype=float)

    def curves(self,joint):
        for axis,(start,n,_) in enumerate(self.tracks[joint].tolist()):
            if not n:continue
            entries=self.keys[start:start+n]
            # Single keys can be held from negative frame numbers.
            time=entries["time"]
            check((time[1:]>time[:-1]).all(),"TMO key order")
            values=entries["value"].astype(float)
            if 3<=axis<6:
                if not self.wide:values*=np.pi/32767.
                values=np.degrees(np.unwrap(values))
            elif not self.wide:values/=self.unit if axis<3 else 100.
            yield axis,time,values,self.offset+self.table+(9*joint+axis)*12

    def pose(self,joint):
        local=np.zeros((len(self.frames),9))
        local[:,6:]=1.
        for axis,t,v,_ in self.curves(joint):
            local[:,axis]=np.interp(self.frames,t,v)
        return local


def _channel(track,name,axis,offset,times,keys,values):
    check(np.isfinite(values).all() and np.isfinite(keys).all(),"graph")
    width=values.shape[1]
    return dict(track=track,name=name,axis=axis,offset=offset,components=width,
                variation=float(np.ptp(values,axis=0).max()),values=packed(values),
                keys=packed(np.column_stack([times,keys])),keyStride=width+1)


def _labels(clip):
    from action_u_mesh import joint_labels
    if clip.camera:return ["Camera","Target","Lens"]
    names=joint_labels()
    return [names.get(code,f"0x{code:08X}") for code in clip.ids]


def _curves(clip):
    names=_labels(clip)
    for j in range(clip.count):
        data={axis:(time,v,q) for axis,time,v,q in clip.curves(j)}
        for base in (0,3,6):
            sub=[i for i in range(base,base+3) if i in data]
            if not sub:continue
            if (base!=3 and len(sub)==3 and
                all(np.array_equal(data[i][0],data[base][0]) for i in sub[1:])):
                t,_,offset=data[base]
                curves=np.stack([data[i][1] for i in sub],axis=1)
                values=np.stack([np.interp(clip.frames,t,data[i][1]) for i in sub],axis=1)
                row=_channel(j,names[j],1 if base==0 else 5,offset,t/60.,curves,values)
                row["offsets"]=[data[i][2] for i in sub]
                yield row
            else:
                for i in sub:
                    t,v,q=data[i]
                    label=names[j]
                    if base!=3:label+=(" · T" if base==0 else " · S")+"XYZ"[i-base]
                    samples=np.interp(clip.frames,t,v)[:,None]
                    yield _channel(j,label,i-1 if base==3 else 12,q,t/60.,v[:,None],samples)


def _anm(source,archive,name,index,member):
    from donor_legacy_noire import load,_label
    from donor_legacy_anm import read,_sample,NODE_NAMES,UV_NAMES
    _identity(source,archive,name,index)
    _,t,model,_,raw=load(source,archive,name,index)
    check(raw is not None,"ANM record")
    nodes,uvs=read(raw)
    title=_label(raw[12:44]) or name.rsplit("/",1)[-1]
    check(member in (None,title) and (nodes or uvs),"ANM selection")
    duration=max(float(track[0][-1]) for row in (*nodes.values(),*uvs.values()) for track in row.values())
    frames=max(2,round(duration*30)+1)
    times=np.arange(frames)/30
    rows=[]
    i=0
    for group,key,start,stride,names in ((nodes,"Node",20,196,NODE_NAMES),(uvs,"Material",16,56,UV_NAMES)):
        for ident,row in group.items():
            pos=start+stride*ident
            title_id=_label(t[key][pos:pos+48]) or str(ident)
            for channel,track in row.items():
                axis={0:1,4:2,5:3,6:4,8:5}.get(channel,12) if key=="Node" else 12
                label=title_id if axis!=12 else f"{title_id} · {names[channel]}"
                samples=_sample(track,times)
                rows.append(_channel(i,label,axis,track[2],track[0],track[1],samples))
            i+=1
    return dict(members=[title],member=title,skeleton=model,model=name,
                tracks=i,step=1/30,seconds=frames/30,frames=frames,channels=rows)


def _sibling(source,name,extension):
    if not hasattr(source,"_legacy_tmo_pairs"):
        source._legacy_tmo_pairs={k.lower():(a,k,i)
                                  for i,(a,k,n,p) in _records(source).items()
                                  if k.lower().endswith((".btmv",".tmo2"))}
    return source._legacy_tmo_pairs.get(name[:-5].lower()+extension)


def describe(source,archive,name,index,member=None):
    """Return one graph with linear keys and the matching indexed preview."""
    if source.game==11:return _anm(source,archive,name,index,member)
    if source.game in (8,9):
        import donor_cat_channels as cat
        if cat.lip(name) or cat.material(name):return cat.describe(source,archive,name,index,member)
        if source.game==8 and re.fullmatch(r"adv/[^/]+/[^/]+\.cat/9#(?:[2-9]|\d{2,})",name):
            from donor_sample_channels import describe as samples
            return samples(cat._bytes(source,archive,name,index),"amb",member)
        if name.startswith("sfx/") and ".cat/9#" in name:
            from donor_cat_effects import describe as effect
            return effect(source,archive,name,index,member)
    from donor_legacy_rig import plan
    clip,members,title,ordinal=_select(source,archive,name,index,member)
    target=name if ordinal is None else f"{name}@motion/{ordinal}.tmo"
    if isinstance(clip,Visibility):
        rows=list(clip.curves())
        parts=[]
        if name.lower().endswith(".btmv") and (pair:=_sibling(source,name,".tmo2")):
            motion,_,label,_=_select(source,*pair,None)
            if motion.last==clip.last:parts=plan(source,pair[0],pair[1],motion,label)
    else:
        parts=plan(source,archive,name,clip,title)
        rows=list(_curves(clip))
    check(rows and sum(len(r["values"])+len(r["keys"])+256 for r in rows)<=30<<20,"TMO graph size")
    return dict(members=members,member=title,tracks=clip.count,frames=clip.last+1,
                step=1/60,seconds=(clip.last+1)/60,channels=rows,model=target if parts else None,
                skeleton=" + ".join(p.rig.name for p in parts))


def model(source,archive,name,index):
    if source.game==11:
        from donor_legacy_model import model as preview
        return preview(source,archive,name,index)
    if source.game in (8,9):
        import donor_cat_channels as cat
        if cat.material(name):return cat.preview(source,archive,name,index)
    from donor_legacy_rig import plan,render
    member=None
    if "@motion/" in name:
        name,member=name.rsplit("@motion/",1)
        check(archive.lower().endswith(PACKAGES) and re.fullmatch(r"[0-9]{1,4}\.tmo",member),"TMO member ID")
        member=member[:-4]
    visibility=None
    if name.lower().endswith(".btmv"):
        visibility=_select(source,archive,name,index,None)[0]
        pair=_sibling(source,name,".tmo2")
        check(pair,"BTMV motion")
        archive,name,index=pair
    elif name.lower().endswith(".tmo2") and (pair:=_sibling(source,name,".btmv")):
        visibility=_select(source,*pair,None)[0]
    clip,members,title,_=_select(source,archive,name,index,member)
    check(isinstance(clip,Clip),"TMO skeleton")
    parts=plan(source,archive,name,clip,title)
    if not parts and member is None and len(members)>1:
        for key in members[1:]:
            if key.startswith(("CAM ","VIS ")):continue
            clip,_,title,_=_select(source,archive,name,index,key)
            parts=plan(source,archive,name,clip,title)
            if parts:break
    check(parts,"TMO skeleton")
    result=render(source,archive,name,index,clip,title,members,parts,visibility=visibility)
    if source.game in (8,9):return cat.attach_to_motion(source,archive,name,result)
    return result

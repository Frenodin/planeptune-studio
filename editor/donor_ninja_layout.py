"""Ninja Wars placement blocks. Only declared mission rows select a stage."""
import math
import re
import struct
import numpy as np
from action_u import words,directory
from donor_legacy_layout import layout,add
from donor_legacy_tmd import _slice
from donor_legacy_world import row
from donor_world import check


CONNECT="binary/FieldModelConnecter.bin"
LOW="binary/FieldModelConnecterLow.bin"
INFO="binary/FieldModelInfo.bin"
MISSIONS="binary/Mission/MissionInfo.bin"
OBJECTS="binary/Game/PlacementObject.bin"
CHESTS="binary/Placement/Path/chest_data.bin"
TABLES={CONNECT,LOW,INFO,MISSIONS,OBJECTS,CHESTS}
MISSION=re.compile(r"binary/Placement/(?:free|main|scenario|yomi|subquest|ms)\d\d\.cat/5#\d+")
PATH=re.compile(r"binary/Placement/Path/bg(\d\d)_(enm|obj|path)\.bin")
BARRIER=re.compile(r"binary/Game/FieldBarrier\.cat/0#(\d+)")


def _text(raw,p,size=32):
    return raw[p:p+size].partition(b"\0")[0].decode("cp932","replace")


def _bin(source,path):
    cache=getattr(source,"_ninja_tables",None)
    if cache is None:cache=source._ninja_tables={}
    if path not in cache:
        check(path in TABLES or PATH.fullmatch(path),"field table")
        b=source.read(path)
        check(len(b)<=4<<20,"field table size")
        cache[path]=b
    return cache[path]


def _cat(source,archive):
    path=source.path(archive)
    with path.open("rb") as f:
        index=list(directory(f,path.stat().st_size,ninja=True))
        check(sum(n for k,i,p,n in index)<=8<<20,"placement CAT size")
        return {archive+f"/{k}#{i}":_slice(f,p,n) for k,i,p,n in index}


def groups(source,low):
    """Use connector order, including reused stages and the original draw flags."""
    b=_bin(source,LOW if low else CONNECT)
    count=words(b,0)[0]
    check(0<count<=256 and 4+count*12<=len(b),"field connectors")
    for j in range(count):
        ref,n,offset=words(b,4+j*12,3)
        p=4+count*12+offset
        check(n<=128 and p+116*n<=len(b),"field model list")
        records=[]
        for q in range(p,p+n*116,116):
            model,role=_text(b,q),_text(b,q+32)
            check(re.fullmatch(r"(?:l_)?bg\d\d_\d\d",model) and role=="field_mdl","field model name")
            records.append(dict(model=model,role=role,flags=words(b,q+100,4)))
        yield j,ref,records,p


def missions(source):
    if not hasattr(source,"_ninja_missions"):
        data={}
        b=_bin(source,MISSIONS)
        count=words(b,0)[0]
        check(0<count<=4096 and 4+count*616<=len(b),"mission list")
        for i in range(count):
            p=4+i*616
            kind,number,stage=words(b,p,3)
            check(kind<4 and number<100 and stage<100,"mission link")
            stem=("main","subquest","free","yomi")[kind]+f"{number:02}"
            archive=f"binary/Placement/{stem}.cat"
            data[archive]=dict(stage=stage,bgm=_text(b,p+12,16),flag=_text(b,p+580),offset=p)
        source._ninja_missions=data
    return source._ninja_missions


def _objects(source):
    b=_bin(source,OBJECTS)
    n=words(b,0)[0]
    check(n<=4096 and 4+404*n==len(b),"placement objects")
    return {words(b,p)[0]:_text(b,p+4,64) for p in range(4,len(b),404)}


def barriers(source,archive,name):
    b=_cat(source,archive)[name]
    n=words(b,104)[0]
    check(0<n<=512 and 108+96*n<=len(b),"field barriers")
    primary=_text(b,0)
    secondary=_text(b,32)
    for i in range(n):
        pos=108+i*80
        ident=words(b,pos)[0]
        files=[_text(b,pos+4),_text(b,pos+36)]
        files=[k for k in files if k]
        check(all(re.fullmatch(r"bg\d\d_\d\d_[bc]",k) for k in files),"field barrier names")
        rel,count,start=words(b,pos+68,3)
        check(start+count*8<=len(b)-108-n*80,"field barrier links")
        links=words(b,108+n*80+start,count*2)
        yield dict(id=ident,offset=pos,models=[primary,secondary],collision=files,
                   flags=rel,links=list(zip(links[::2],links[1::2])))


def _path(data,name,b,count):
    pos=16+count*16
    for i in range(count):
        n,p,_,_=words(b,16+i*16,4)
        check(0<n<=4096 and p==pos and p+n*48<=len(b),"path points")
        for j in range(n):
            xyz=struct.unpack_from("<5f",b,pos)
            path,key=struct.unpack_from("<HH",b,pos+20)
            # One path can span two directory entries (e.g. bg14 and bg15).
            check(path<count and key<4096 and all(map(math.isfinite,xyz)),"path entry")
            fields=dict(source=name,offset=pos,block=i,path=path,key=key,distances=xyz[3:])
            add(data,10,pos,f"Path {path} · {key}",xyz[:3],tag="Path",fields=fields)
            pos+=48
    check(pos==len(b),"path size")


def placements(source,data,name,b):
    v,a,c,n=words(b,0,4)
    check((v,a,c)==(1,0,0) and n<=4096,"placement header")
    if name.endswith("_path.bin") or len(b)!=16+n*128:
        _path(data,name,b,n)
        return
    objects=_objects(source)
    for j in range(n):
        p=16+j*128
        xyz=struct.unpack_from("<9f",b,p)
        mode,ident,opt=words(b,p+36,3)
        check(mode in (0,1,3) and np.isfinite(xyz).all(),"placement transform")
        values=struct.unpack_from("<40H",b,p+48)
        fields=dict(source=name,offset=p,rotation=xyz[3:6],scale=xyz[6:],mode=mode,
                    id=ident,option=opt,parameters=values)
        if mode==0:
            label=f"Enemy {ident}"
            target="enemy"
        elif mode==1:
            label=objects.get(ident,f"Object {ident}")
            target=("warp" if label.endswith("_portal") else
                    "treasure" if label.startswith("tsudura_") else "trigger")
            if target=="treasure" and values[1]!=65535:
                label+=f" · #{values[1]}"
                fields["item"]=values[1]
        else:
            label=f"Area {ident}"
            target="trigger"
        add(data,10,j,label,xyz[:3],target,yaw=math.degrees(xyz[4]),tag=("Enemy","Object","","Area")[mode],fields=fields)


def mission_layout(source,table,archive):
    key=archive+"/5#0"
    out=layout(table[key][1],archive)
    out["dungeon"].update(missions(source).get(archive,{}))
    for name,b in _cat(source,archive).items():placements(source,out,name,b)
    return out


def layouts(source,table,stage,preferred):
    result=[]
    for archive,link in missions(source).items():
        if link["stage"]==stage and archive+"/5#0" in table:
            data=mission_layout(source,table,archive)
            if data["entries"]:result.append(data)
    for name,(_,index) in table.items():
        match=PATH.fullmatch(name)
        if not match or int(match[1])!=stage:continue
        data=layout(index,name)
        placements(source,data,name,_bin(source,name))
        if data["entries"]:result.append(data)
    return sorted(result,key=lambda t:t["path"]!=preferred)


def data_rows(source,table,name):
    archive,ident=table[name]
    if name in (CONNECT,LOW):
        for j,key,records,p in groups(source,name==LOW):
            yield row(j,"FieldModel",f"bg{j:02}",dict(ref=key,models=records),p)
    elif name==MISSIONS:
        for i,(arc,link) in enumerate(missions(source).items()):
            yield row(i,"Mission",arc,link,link["offset"])
    elif name==INFO:
        b=_bin(source,name)
        count=words(b,0)[0]
        check(4+116*count==len(b),"field info")
        for i in range(count):
            p=4+i*116
            yield row(i,"FieldModelInfo",f"bg{i:02}",struct.unpack_from("<29f",b,p),p)
    elif name==OBJECTS:
        for j,(i,title) in enumerate(_objects(source).items()):
            p=4+j*404
            b=_bin(source,name)
            refs=re.findall(rb"[A-Za-z0-9_]{3,}",b[p+4:p+404])
            yield row(i,"PlacementObject",title,[k.decode() for k in refs],p)
    elif name==CHESTS:
        b=_bin(source,name)
        n=words(b,0)[0]
        check(4+4*n==len(b),"chest list")
        for j,k in enumerate(words(b,4,n)):yield row(j,"Chest",f"bg{j:02}",dict(count=k),4+j*4)
    elif BARRIER.fullmatch(name):
        for j,block in enumerate(barriers(source,archive,name)):
            yield row(j,"FieldBarrier",", ".join(block["collision"]),block,block["offset"])
    else:
        data=layout(ident,name)
        b=_cat(source,archive)[name] if MISSION.fullmatch(name) else _bin(source,name)
        placements(source,data,name,b)
        link=missions(source).get(archive,{})
        yield row(0,"Placement",name,dict(count=len(data["entries"]),**link))
        for i,record in enumerate(data["records"]):
            locator=record["locator"]
            key,= [key for key in locator if key.startswith("type_")]
            yield row(i+1,key[5:-1],locator["name_"],locator,locator[key][0]["offset"])

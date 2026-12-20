"""Hyperdevotion Noire tactical mission links, placements and board actions."""
import re
import struct
import numpy as np
from action_u import words
from donor_legacy_layout import layout,add
from donor_legacy_model import _records
from donor_legacy_tmd import _slice
from donor_noire_db import _directory
from donor_noire_script import _instructions,_STAGE,_SCENE_TEXT,_STAGE_WIDTH
from donor_world import check


SCRIPT=re.compile(r"Script/(?:Script\.pck/)?Battle/Stage/btl(\d\d_\d\d_\d{3})\.bin(?:#\d+)?")
_DB=re.compile(r"(?:_DLC/\d+/)?Script/databaseA\d*\.bin")


def quests(source):
    if hasattr(source,"_noire_maps"):return source._noire_maps
    database={}
    scripts={}
    for i,(arc,name,n,offset) in _records(source).items():
        if match:=SCRIPT.fullmatch(name):
            scripts[match[1]]=(arc,name,i,n,offset)
        if not _DB.fullmatch(name) or arc!=name:continue
        raw=source.read(arc)
        for key,a,b in _directory(raw):
            if key!=10:continue
            def string(p):
                start,=words(raw,p)
                check(b<=start<len(raw),"mission name")
                return raw[start:raw.index(b"\0",start)].decode("cp932")
            for p in range(a,b,744):
                key=string(p)+f"_{raw[p+50]:03}"
                main,battle=string(p+12),string(p+16)
                check(re.fullmatch(r"\d\d_\d\d",main) and re.fullmatch(r"\d\d(?:_\d\d)?",battle)
                      and key not in database,"mission stage labels")
                placements=[]
                for pos in range(p+664,p+744,8):
                    ref,x,z,face,flags=struct.unpack_from("<I4B",raw,pos)
                    if any((ref,x,z,face,flags)):
                        placements.append(dict(id=ref,x=x,z=z,face=face,flags=flags,offset=pos))
                database[key]=dict(main=main,battle=battle,quest=string(p+4),database=arc,
                                   offset=p,placements=placements)
    result={name:dict(database[key],script=key,archive=arc,index=i,size=n,offsetInPack=int(offset))
            for key,(arc,name,i,n,offset) in scripts.items() if key in database}
    source._noire_maps=result
    return result


def _stage(source,info):
    path=source.path(info["archive"])
    with path.open("rb") as f:b=_slice(f,info["offsetInPack"],info["size"])
    check(b.startswith(b"STSC") and len(b)<=8<<20,"battle script")
    _,sections,_,_=_instructions(b,14,_STAGE,_SCENE_TEXT)
    for section,(start,end) in sections.items():
        size=_STAGE_WIDTH[section]
        for p in range(start,end,size):
            pos,id_=struct.unpack_from("<IH",b,p)
            check(end<=pos<len(b),"battle marker name")
            label=b[pos:b.index(b"\0",pos)].decode("cp932")
            tag={33:"Enemy",34:"Object",35:"Stage"}[section]
            fields=dict(id=id_,name=label,offset=p,section=section,
                        parameters=struct.unpack_from(f"<{size//2}H",b,p))
            face=0
            if section==33:
                x,z,face=b[p+88:p+91]
                fields.update(level=fields["parameters"][4],hp=words(b,p+12)[0])
                kind="enemy"
            elif section==34:
                x,z,face=b[p+57:p+60]
                if "Chest" in label:kind="treasure"
                elif label in ("Switch","Control Device"):kind="switch"
                elif label.startswith("Box"):kind="destroy_object"
                else:kind="trigger"
            else:
                x,z=b[p+7:p+9]
                kind="warp" if label.startswith("warp_") else "trigger"
            fields.update(x=x,z=z,face=face)
            yield tag,label or f"{tag} {id_}",fields,kind
    for j,item in enumerate(info["placements"]):
        yield "Start",f"Start {j+1}",item,"warp"


def layouts(source,code,grid,selected):
    result=[]
    left,bottom=grid["origin"]
    nx,nz=grid["size"]
    x0,z0=grid["min"]
    for script,info in quests(source).items():
        if info["main"]!=code:continue
        logic=layout(info["index"],script)
        logic["dungeon"].update(info)
        for j,(tag,name,raw,kind) in enumerate(_stage(source,info)):
            x,z=left+raw["x"],bottom+raw["z"]
            fields=dict(raw,column=x,row=z)
            if x<nx and z<nz and grid["valid"][z,x]:
                xyz=x0+x+.5,grid["y"][z,x],z0+z+.5
                add(logic,11,j,name,xyz,kind,yaw=90.*raw["face"],tag=tag,fields=fields)
            else:
                # The original contains two boxes and eight effect squares off
                # the playable grid. Retain the record without inventing a Y.
                fields["outsideGrid"]=True
                locator={"number_":j,"name_":name,f"type_{tag}_":[fields]}
                logic["records"].append(dict(locator=locator,entryKeys=[],events=[]))
        result.append(logic)
    return sorted(result,key=lambda r:r["path"]!=selected)

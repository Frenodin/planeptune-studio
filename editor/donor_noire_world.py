"""Noire battlefields, tactical boards, collision models and skill stages."""
import re
import struct
import numpy as np
from PIL import Image,ImageDraw
from action_u import words
from classic_world import cell,png
from donor_legacy_noire import load,scene
from donor_legacy_world import row
from donor_world import check
from donor_noire_layout import SCRIPT,layouts,quests
from world_collision import collider


_MODEL=re.compile(r"Model/Map/(Main/map|Battle/btmap|Collision/colmap|Skill/skmap)(\d\d)(?:_(\d\d))?\.pck/[^/]+\.(mdl|anm)#\d+")
_GRID=re.compile(r"(?:MapData/Map(?:Grid|Data)_(\d\d_\d\d)|Model/Map/Main/map(\d\d_\d\d)_GridBase)\.bin")
_SKILL="MapData/SkillMapData.bin"


def catalog(source,rows):
    result={}
    for name,arc,ident in rows:
        if _MODEL.fullmatch(name) or _GRID.fullmatch(name) or name==_SKILL or (
                SCRIPT.fullmatch(name) and name in quests(source)):
            result[name]=(arc,ident)
    return result


def _grid(tables):
    raw=tables["Grid"]
    nx,nz=words(raw,12,2)
    x,z,l,b,r,t=struct.unpack_from("<6f",raw,20)
    n=nx*nz
    check(0<n<=50000 and 44+20*n<=len(raw) and np.isfinite([x,z,l,b,r,t]).all(),"Noire grid")
    heights=np.frombuffer(raw,"<f4",4*n,44).reshape(nz,nx,4)
    check(np.isfinite(heights).all(),"Noire height")
    counts=np.frombuffer(raw,"<u4",n,44+n*16)
    check(44+20*n+36*int(counts.sum())==len(raw),"Noire grid triangles")
    triangles=np.frombuffer(raw,"<f4",offset=44+n*20).reshape(-1,3,3)
    check(np.isfinite(triangles).all(),"Noire triangle")
    # Identical triangles appear in every cell their bounds touch.
    faces=np.unique(triangles,axis=0)
    return dict(min=(x,z),size=(nx,nz),height=heights,triangles=faces,
                counts=counts.reshape(nz,nx),bounds=(l,b,r,t))


def _grid_model(source,table,name):
    arc,ident=table[name]
    return _grid(load(source,arc,name,ident)[1])


def _board(source,grid,code):
    nx,nz=grid["size"]
    b=source.read(f"Model/Map/Main/map{code}_GridBase.bin")
    check(len(b)==nx*nz*12,"GridBase size")
    flags=np.frombuffer(b,"<u4").reshape(nz,nx,3)
    valid=flags[:,:,0]==11
    check(valid.any(),"empty GridBase")
    z,x=np.nonzero(valid)
    height=grid["height"]
    known=height!=10000
    y=np.where(known,height,0.).sum(axis=2)/np.maximum(1,known.sum(axis=2))
    check(known[valid].any(axis=1).all(),"missing tile height")
    data=None
    if code!="00_01":
        b=source.read(f"MapData/MapGrid_{code}.bin")
        check(len(b)==nx*nz*4,"MapGrid size")
        data=np.frombuffer(b,"<u4").reshape(nz,nx)
    grid.update(origin=(int(x.min()),int(z.min())),valid=valid,y=y,data=data)


def _solid(grid):
    v,indices=np.unique(grid["triangles"].reshape(-1,3),axis=0,return_inverse=True)
    return collider(v,indices.reshape(-1,3))


def _tiles(source,code,grid):
    """Stand-alone colour key for the board. No collision is derived from it."""
    objects,images,meta=cell(source,"GridBase "+code)
    valid=grid["valid"]
    z,x=np.nonzero(valid)
    x0,z0=grid["min"]
    center=np.stack([x0+x+.5,grid["y"][valid],z0+z+.5],axis=1)
    corners=np.array([[-.5,0,.5],[.5,0,.5],[-.5,0,-.5],[.5,0,-.5]])
    points=(center[:,None,:]+corners).reshape(-1,3)
    faces=np.array([[0,1,2],[2,1,3]])+np.arange(len(center))[:,None,None]*4
    params=grid["data"]
    colors={0:(132,147,176),4:(88,161,231),5:(209,160,91),6:(160,115,225),
            7:(65,205,186),12:(232,126,101)}
    flags=(params[valid]&0xfffff) if params is not None else np.full(len(center),11)
    parts={}
    for flag in map(int,np.unique(flags)):
        img=Image.new("RGB",(32,32),colors.get(flag,(128,180,211)))
        ImageDraw.Draw(img).rectangle((0,0,31,31),outline=(31,48,66))
        label=f"Board_{flag}.png"
        parts[label]=faces[flags==flag].reshape(-1,3)
        images[label]=png(img)
    view=dict(vertices=points,uv=np.tile([[0,1],[1,1],[0,0],[1,0]],(len(center),1)),
              normals=np.tile([0.,1.,0.],(len(points),1)),parts=parts)
    objects.append((code,view,{label:label for label in parts}))
    return objects,images,meta


def preview(source,table,name):
    from donor_model import pack
    m=_GRID.fullmatch(name)
    check(m and ("MapGrid_" in name or "_GridBase" in name),"Noire board selection")
    code=m[1] or m[2]
    models=_models(table)
    grid=_grid_model(source,table,models["Main/map",code])
    _board(source,grid,code)
    objects,images,_=_tiles(source,code,grid)
    return pack(objects,images)


def _models(table):
    out={}
    for name in table:
        m=_MODEL.fullmatch(name)
        if not m or m[4]!="mdl":continue
        code=m[2]+("_"+m[3] if m[3] else "")
        out[m[1],code]=name
    return out


def _title(meta,key,ru,en,code):
    meta.update(titleRu=f"{key} · {ru} {code}",titleEn=f"{key} · {en} {code}",_noVisualCollision=True)


def _collect(source,table,name):
    arc,ident=table[name]
    objects,images=scene(source,arc,name,ident,True,world=True)
    return objects,images,cell(source,name)[2]


def _main(source,table,files,stage,preferred):
    for (kind,code),name in sorted(files.items()):
        if kind!="Main/map" or not code.startswith(stage+"_"):continue
        number=code[-2:]
        key="0"+number
        objects,images,meta=_collect(source,table,name)
        grid=_grid_model(source,table,name)
        _board(source,grid,code)
        _title(meta,key,"Поле","Field",code)
        meta["_colliders"]=dict(ground=[_solid(grid)])
        meta["boardSize"]=grid["size"]
        meta["boardOrigin"]=grid["origin"]
        assignments=layouts(source,code,grid,preferred)
        if assignments:meta["_logic"]=assignments
        yield key,(objects,images,meta)
        board=_tiles(source,code,grid)
        key="2"+number
        _title(board[2],key,"Клетки","Board",code)
        if assignments:board[2]["_logic"]=assignments
        yield key,board
        if ("Collision/colmap",code) in files:
            path=files["Collision/colmap",code]
            key="1"+number
            objects,images,meta=_collect(source,table,path)
            other=_grid_model(source,table,path)
            _title(meta,key,"Коллизии","Collision",code)
            meta["_colliders"]=dict(ground=[_solid(other)])
            yield key,(objects,images,meta)


def _decor(source,table,files,group,number):
    skill=group=="Skill/skmap"
    for (kind,code),name in sorted(files.items()):
        if kind!=group or not skill and code[:2]!=number:continue
        key=(code if skill else code[3:] or "01").zfill(3)
        objects,images,meta=_collect(source,table,name)
        _title(meta,key,"Навык" if skill else "Бой","Skill" if skill else "Battle",code)
        yield key,(objects,images,meta)


def cells(source,table,asset):
    files=_models(table)
    marker="0"
    if asset==_SKILL:
        return "200","001",_decor(source,table,files,"Skill/skmap",None)
    if SCRIPT.fullmatch(asset):
        code=quests(source)[asset]["main"]
    elif match:=_GRID.fullmatch(asset):
        code=match[1] or match[2]
        if "MapGrid_" in asset or "_GridBase" in asset:marker="2"
    else:
        group,number,part,_=_MODEL.fullmatch(asset).groups()
        if group=="Battle/btmap":
            return number,(part or "01").zfill(3),_decor(source,table,files,group,number)
        if group=="Skill/skmap":
            return "200",number.zfill(3),_decor(source,table,files,group,None)
        code=number+"_"+part
        if group=="Collision/colmap":marker="1"
    return "1"+code[:2],marker+code[3:],_main(source,table,files,code[:2],asset)


def data_rows(source,table,name):
    match=_MODEL.fullmatch(name)
    check(match and match[4]=="mdl","Noire map model")
    arc,ident=table[name]
    t=load(source,arc,name,ident)[1]
    code=match[2]+("_"+match[3] if match[3] else "")
    yield row(0,"MDL",arc,{k:dict(records=words(v,12)[0],bytes=len(v)) for k,v in t.items()})
    if "Grid" in t:
        grid=_grid(t)
        yield row(1,"Grid",code,dict(size=grid["size"],bounds=grid["bounds"],references=int(grid["counts"].sum()),
                  triangles=len(grid["triangles"]),eye=words(t["EyeColl"],12)[0]))
    if match[1]=="Main/map":
        _board(source,grid,code)
        for i,scenario in enumerate(layouts(source,code,grid,None)):
            info=scenario["dungeon"]
            unplaced=[v["locator"] for v in scenario["records"] if not v["entryKeys"]]
            yield dict(row(i+2,"Stage",info["quest"],dict(script=scenario["path"],battle=info["battle"],
                     markers=len(scenario["entries"]),outsideGrid=unplaced)),link=scenario["path"])
    elif match[1]=="Battle/btmap":
        for i,(script,info) in enumerate(quests(source).items()):
            if info["battle"]==code:
                yield dict(row(i+2,"Stage",info["quest"],dict(script=script,field=info["main"])),link=script)
    for i in range(words(t["Node"],12)[0]):
        p=20+196*i
        label=t["Node"][p:p+48].partition(b"\0")[0].decode("cp932","replace")
        inverse=np.frombuffer(t["Node"],"<f4",16,p+132).reshape(4,4).T
        check(np.isfinite(inverse).all(),"map node")
        yield row("node"+str(i),"Node",label,dict(inverse=inverse.tolist()))

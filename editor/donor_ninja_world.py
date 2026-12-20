"""Ninja Wars fields, loose TCH collision and source placements.

Section 999 is the connected scene. Numeric model sections stay available
for editing individual pieces. Optional barriers are separate from the static
terrain, since their enabled state depends on mission progress.
"""
import io
import re
import struct
import numpy as np
from PIL import Image
from action_u import words
from classic_world import cell,normals,png
from donor_legacy_layout import markers
from donor_legacy_tmd import scene
from donor_legacy_world import row
from donor_world import check
import donor_ninja_layout as layout
from donor_ninja_layout import TABLES,PATH,MISSION,BARRIER
from world_collision import collider


_MODEL=re.compile(r"mdl/(?:tmd|tex)/(l_)?bg(\d\d)_(\d\d)(_b)?\.(?:tmd2|lds)")
_TCH=re.compile(r"mdl/tch/(?:(l_)?bg(\d\d)(?:_(\d\d))?|touch)_(cam|kabe|yuka|b|c)\.tch")
_COLORS={"cam":(238,155,66),"yuka":(60,201,170),"kabe":(76,166,224),
         "b":(178,143,239),"c":(222,168,95)}


def catalog(source,rows):
    return {name:(arc,i) for name,arc,i in rows if name in TABLES or
            any(r.fullmatch(name) for r in (_MODEL,_TCH,PATH,MISSION,BARRIER))}


def _tch(b):
    version,materials,n=words(b,0,3)
    check(version in (2,3) and 0<materials<=1024 and 0<n<=2_000_000,"TCH header")
    p=12+8*materials
    count,=struct.unpack_from("<H",b,p)
    ids=np.frombuffer(b,"<u2",count,p+2)
    check(0<count<=4096 and np.array_equal(ids,np.arange(1,count+1)),"TCH groups")
    p=(p+2+2*count+3)&~3
    base=p+8*count
    width=4 if version==2 else 2
    dtype="<u"+str(width)
    groups=[]
    first=0
    for j in range(count):
        slot,end=words(b,p+8*j,2)
        check(slot<materials and first+width<=end<=len(b)-base,"TCH material")
        offset=base+first
        total=int(np.frombuffer(b,dtype,1,offset)[0])
        check(0<total<=3_000_000 and end-first==width*(1+5*total),"TCH group size")
        order=np.frombuffer(b,dtype,total,offset+width)
        stops=np.frombuffer(b,dtype,total,offset+width*(total+1))
        check(np.array_equal(order,np.arange(1,total+1)) and np.array_equal(stops,3*order),"TCH triangle order")
        faces=np.frombuffer(b,dtype,3*total,offset+width*(1+2*total)).reshape(-1,3)
        check(faces.max()<n,"TCH vertex")
        groups.append((slot,faces))
        first=end
    p=(base+first+3)&~3
    vertices=np.frombuffer(b,"<f4",n*3,p).reshape(-1,3)
    check(np.isfinite(vertices).all(),"TCH vertices")
    p+=12*n
    x,z,spacing,nx,nz,size=struct.unpack_from("<3f3I",b,p)
    check(0<size==nx*nz and 0<spacing and np.isfinite([x,z,spacing]).all(),"TCH grid")
    p+=24
    offsets=np.frombuffer(b,"<u4",size,p)
    p+=size*4
    check((offsets[1:]>=offsets[:-1]).all() and len(b)==p+int(offsets[-1])*8,"TCH cell boundaries")
    bounds=np.array([len(f) for _,f in groups])
    links=np.frombuffer(b,"<u4",offset=p).reshape(-1,2)
    check((links[:,0]<count).all() and (links[:,1]<bounds[links[:,0]]).all(),"TCH cell references")
    return vertices,groups,dict(x=-x,z=-z,spacing=spacing,width=nx,height=nz,links=len(links))


def _shape(source,path):
    vertices,groups,_=_tch(source.read(path))
    kind=_TCH.fullmatch(path)[4]
    parts={f"{kind} · {j} / {slot}":f for j,(slot,f) in enumerate(groups)}
    all_faces=np.concatenate(list(parts.values()))
    v=dict(vertices=vertices,normals=normals(vertices,all_faces),uv=np.zeros((len(vertices),2)),parts=parts)
    label=kind+".png"
    return (path,v,dict.fromkeys(parts,label)),{label:png(Image.new("RGB",(2,2),_COLORS[kind]))}


def preview(source,table,name):
    from donor_model import pack
    check(_TCH.fullmatch(name),"TCH preview")
    model,images=_shape(source,name)
    return pack([model],images)


def data_rows(source,table,name):
    if not _TCH.fullmatch(name):
        yield from layout.data_rows(source,table,name)
        return
    vertices,groups,grid=_tch(source.read(name))
    yield row(0,"TCH",name,dict(vertices=len(vertices),triangles=sum(len(f) for _,f in groups),
              bounds=[vertices.min(0).tolist(),vertices.max(0).tolist()],grid=grid))
    for j,(slot,faces) in enumerate(groups):
        yield row(j+1,"TCH Group",f"{j} · {slot}",dict(slot=slot,triangles=len(faces),
                  bounds=[vertices[faces].min((0,1)).tolist(),vertices[faces].max((0,1)).tolist()]))


def _title(meta,key,ru,en):
    meta.update(titleRu=key+" · "+ru,titleEn=key+" · "+en,_noVisualCollision=True)


def _solid(source,path):
    v,groups,_=_tch(source.read(path))
    return collider(v,np.concatenate([f for _,f in groups]))


def _surface(source,key,files,kind,ru,en):
    objects,images,meta=cell(source,files[0])
    groups=[]
    for path in files:
        obj,pics=_shape(source,path)
        objects.append(obj)
        images.update(pics)
        v=obj[1]
        groups.append(collider(v["vertices"],np.concatenate(list(v["parts"].values()))))
    _title(meta,key,ru,en)
    meta["_colliders"]={kind:groups}
    return key,(objects,images,meta)


def _images(objects,images):
    """Retain all detail on single parts. Fit the complete scene into its
    separate cell budget by reducing only its largest diffuse previews."""
    used=sum(len(v["vertices"])*32+sum(f.size*4 for f in v["parts"].values()) for _,v,_ in objects)
    budget=(124<<20)-used
    check(budget>0 and len(images)<=512,"field cell size")
    copies=images.copy()
    total=sum(map(len,copies.values()))
    if total<=budget:return copies
    # Prefer a common cap per pixel dimension. Small labels remain intact.
    sizes={}
    for k,data in images.items():
        with Image.open(io.BytesIO(data)) as im:sizes[k]=max(im.size)
    limit=1024
    while total>budget:
        limit=limit*3//4
        check(limit>=16,"field texture size")
        for k,size in sizes.items():
            if size>limit:
                with Image.open(io.BytesIO(images[k])) as im:copies[k]=png(im,limit=limit)
        total=sum(map(len,copies.values()))
    return copies


def _assembly(source,table,stage,low,preferred,records):
    stem=("l_" if low else "")+f"bg{stage:02}"
    models=list(dict.fromkeys(r["model"] for r in records))
    direct=[f"mdl/tmd/{key}.tmd2" for key in models]
    check(direct and all(path in table for path in direct),"connected field models")
    base=models[0][:models[0].rindex("_")]
    separate=[name for name in table if name.startswith(f"mdl/tmd/{base}_") and name not in direct]
    listed=[]
    objects,images,meta=cell(source,stem)
    for path in direct:
        archive,index=table[path]
        draws,pics=scene(source,archive,path,index,True,world=True)
        for _,v,_ in draws:
            for field in ("vertices","normals","uv"):v[field]=np.asarray(v[field],dtype="<f4")
        objects.extend(draws)
        images.update(pics)
        listed.append((path,draws,pics))
    colliders={"ground":[],"camera":[]}
    prefix="mdl/tch/"+base
    for layer in ("yuka","kabe","cam"):
        path=f"{prefix}_00_{layer}.tch"
        if path in table:colliders["camera" if layer=="cam" else "ground"].append(_solid(source,path))
    _title(meta,"999","Вся сцена "+stem,"Full scene "+stem)
    meta["_colliders"]=colliders
    meta["fieldModels"]=models
    variants=layout.layouts(source,table,stage,preferred)
    if variants:meta["_logic"]=variants
    yield "999",(objects,_images(objects,images),meta)
    camera=prefix+"_cam.tch"
    if camera in table:
        yield _surface(source,"998",[camera],"camera","Вариант камеры "+base,"Camera variant "+base)
    if not low:
        for i,tag in enumerate(("b","c")):
            files=sorted(k for k in table if k.startswith(prefix+"_") and k.endswith("_"+tag+".tch"))
            if files:
                yield _surface(source,str(900+i),files,"ground","Преграды "+tag.upper(),"Barriers "+tag.upper())
    for path in separate:
        archive,index=table[path]
        listed.append((path,*scene(source,archive,path,index,True,world=True)))
    def label(path):
        match=_MODEL.fullmatch(path)
        return ("8" if match[4] else "")+match[3]
    for path,draws,pics in sorted(listed,key=lambda r:label(r[0])):
        key=label(path)
        part=path[8:-5]
        objmeta=cell(source,path)[2]
        _title(objmeta,key,"Модель "+part,"Model "+part)
        yield key,(draws,pics,objmeta)


def cells(source,table,asset):
    archive,ident=table[asset]
    low=False
    preferred=None
    selected="999"
    if (match:=_MODEL.fullmatch(asset)):
        low=bool(match[1])
        stage=int(match[2])
        if match[4]:selected="8"+match[3]
    elif (match:=_TCH.fullmatch(asset)):
        if not match[2]:
            files=sorted(k for k in table if k.startswith("mdl/tch/touch_"))
            return "990","000",[_surface(source,"000",files,"ground","Коллизии touch","Touch collision")]
        low=bool(match[1])
        stage=int(match[2])
        if match[4] in ("b","c"):selected="900" if match[4]=="b" else "901"
        elif not match[3]:selected="998"
    elif (match:=PATH.fullmatch(asset)):
        stage=int(match[1])
        preferred=asset
    elif (match:=BARRIER.fullmatch(asset)):
        links=list(layout.barriers(source,archive,asset))
        stage=int(links[0]["models"][0][2:4])
        selected="900"
    else:
        check(MISSION.fullmatch(asset),"field selection")
        link=layout.missions(source).get(archive)
        if not link:
            # Unreferenced placement archives still have editable locators.
            # Do not place a prototype mission on an arbitrary field.
            data=layout.mission_layout(source,table,archive)
            objects,images=markers(data)
            meta=cell(source,archive)[2]
            _title(meta,"000","Точки "+archive,"Markers "+archive)
            meta.update(nodeOnly=True,_logic=[data])
            return str(data["map"]),"000",[("000",(objects,images,meta))]
        stage=link["stage"]
        preferred=archive
    records=next(group for j,key,group,p in layout.groups(source,low) if j==stage)
    if match and _MODEL.fullmatch(asset) and not match[4] and asset[8:].split(".")[0] not in {r["model"] for r in records}:
        selected=match[3]
    code=("1" if low else "")+f"{stage:02}"
    return code,selected,_assembly(source,table,stage,low,preferred,records)

"""Tamsoft effect geometry, named CAT references and source texture slots."""
import struct
from collections import namedtuple
import numpy as np
from PIL import Image
from action_u import words
from classic_world import png
from donor_legacy_tmd import _Atlas,_slice
from donor_legacy_model import check,link,_records
from donor_structured import fields,record


COMMON="sfx/effect_act.cat"
Entry=namedtuple("Entry","index name pos size title note")
Draw=namedtuple("Draw","pos step points colour normals uv facePos faces areaPos areas texture shades")


def candidate(game,name):
    return game in (8,9) and name.startswith("sfx/") and ".cat/9#" in name


def _texture_names(raw):
    count=words(raw,0)[0]+1
    total,tail=divmod(len(raw)-4,40)
    check(0<count<=total<=4096 and not tail,"BM texture count")
    names={}
    for i in range(total):
        start=4+40*i
        number,n=words(raw,start,2)
        check(i==number and 0<n<=32,"BM texture name")
        key=raw[start+8:start+8+n].decode("ascii")
        # A few banks repeat the last names after the indexed DDS array.
        check((i<count)==(key not in names),"BM texture alias")
        names.setdefault(key,i)
        yield start,i,key,names[key]


class Bank:
    def __init__(self,source,archive,rows):
        from donor_action_data import _names
        self.source=source
        self.arc=archive
        self.path=source.path(archive)
        self.entries={}
        self.models={}
        self.textures={}
        self.atlas=None
        self.mapping=None
        with self.path.open("rb") as f:
            i,key,p,n=rows[-1]
            check(key.endswith("/11#0") and n<=8<<20,"BM labels")
            labels=_names(_slice(f,p,n))
            for (i,key,p,n),(_,name,note) in zip(rows[:-1],labels,strict=True):
                item=self.entries[key]=Entry(i,key,p,n,name,note)
                if name=="BM_EFF_MODEL":
                    check(note and note not in self.models,"BM model name")
                    self.models[note]=item
                elif name=="BM_EFF_TEX":
                    check(self.atlas is None,"BM atlas")
                    self.atlas=_Atlas(self.path,p,n,key)
                elif name=="BM_EFF_TEX_ID":
                    check(self.mapping is None and n<=1<<20,"BM names")
                    self.mapping=item
                    for _,j,title,slot in _texture_names(_slice(f,p,n)):self.textures[title]=slot
        check(self.mapping and self.atlas and len(self.atlas.slots)==len(self.textures),"BM DDS count")

    def read(self,entry):
        check(entry.size<=8<<20,"BM model size")
        with self.path.open("rb") as f:return _slice(f,entry.pos,entry.size)

    def geometry(self,name):
        entry=self.entries[name]
        check(entry.title=="BM_EFF_MODEL","BR3M record")
        raw=self.read(entry)
        # MegaTagmension names common models locally with a single triangle,
        # all three vertices at the origin and a zero total area.
        if self.source.game==9 and self.arc!=COMMON and len(raw)==280:
            draws=list(_draws(raw))
            if len(draws)==1 and not draws[0].points.any() and not draws[0].areas.any():
                other=_bank(self.source,COMMON)
                check(entry.note in other.models,"shared BR3M")
                return other.geometry(other.models[entry.note].name)
        return self,entry,raw

    def texture(self,name):
        slot=self.textures[name]
        if self.source.game==9 and self.arc!=COMMON and self.atlas.slots[slot][1]==136:
            # Intentional white textures remain local if the shared slot is white too.
            common=_bank(self.source,COMMON)
            if name in common.textures:
                target=common.textures[name]
                if common.atlas.slots[target][1]>136:
                    with self.path.open("rb") as f:data=_slice(f,*self.atlas.slots[slot])
                    if words(data,12,2)==(4,4) and data[128:]==b"\xff\xff"+bytes(6):return common,target
        return self,slot


def _bank(source,archive):
    if not hasattr(source,"_cat_effects"):
        index={}
        for i,(arc,key,n,p) in _records(source).items():
            if arc.startswith("sfx/") and arc.endswith(".cat"):
                index.setdefault(arc,[]).append((i,key,p,n))
        source._cat_effects=index,{}
    index,cache=source._cat_effects
    if archive not in cache:
        check(archive in index,"BM archive")
        cache[archive]=Bank(source,archive,index[archive])
    return cache[archive]


def _draws(raw):
    h=words(raw,0,16)
    check(raw[:4]==b"BR3M" and h[1:5]==(35,1,0,64) and
          64<=h[5]<h[6]<h[7]<h[8]<h[9]==h[10]==len(raw),"BR3M header")
    count=h[12]&255
    check(count>0 and h[6]-h[5]==88*count,"BR3M material count")
    first=0
    points_end=faces_end=0
    for i in range(count):
        pos=h[5]+88*i
        w=words(raw,pos,22)
        texture=None
        if w[5]!=0xffffffff:
            at=64+w[5]
            end=raw.find(b"\0",at,h[5])
            check(at<end,"BR3M texture name")
            texture=raw[at:end].decode("ascii")
        stride,nv,pv,ni,pi=w[8:13]
        check(stride==(36 if texture else 28) and 0<nv<=65536 and 0<ni<=3_000_000 and ni%3==0,
              "BR3M buffers")
        check(points_end<=pv and faces_end<=pi,"BR3M draw order")
        points_end=pv+nv*stride
        faces_end=pi+ni*2
        check(h[7]+points_end<=h[8] and h[6]+faces_end<=h[7] and h[8]+4*(first+ni//3)<=h[9],
              "BR3M draw extent")
        start=h[7]+pv
        vertices=np.ndarray((nv,3),"<f4",raw,start,(stride,4))
        colour=np.ndarray((nv,4),"u1",raw,start+12,(stride,1))
        normals=np.ndarray((nv,3),"<f4",raw,start+16,(stride,4))
        uv=np.ndarray((nv,2),"<f4",raw,start+28,(stride,4)) if texture else np.zeros((nv,2))
        indices=np.frombuffer(raw,"<u2",ni,h[6]+pi).reshape(-1,3)
        areas=np.frombuffer(raw,"<f4",ni//3,h[8]+4*first)
        check(indices.max()<nv and all(np.isfinite(v).all() for v in (vertices,normals,uv,areas))
              and areas[0]>=0 and (areas[1:]>=areas[:-1]).all() and
              np.isclose(areas[-1],struct.unpack_from("<f",raw,pos+52)[0]),"BR3M indices and area")
        yield Draw(start,stride,vertices,colour,normals,uv,h[6]+pi,indices,h[8]+4*first,areas,texture,w[:4])
        first+=len(indices)
    check(0<=h[9]-h[8]-4*first<16,"BR3M cumulative triangle areas")


def _layer(bank,key):
    check(key in bank.textures,"BR3M texture")
    return bank.texture(key)


def image(source,archive,name,index,slot,level,info):
    bank=_bank(source,archive)
    if bank.entries[name].title!="BM_EFF_MODEL":
        if name==bank.mapping.name:
            key=next((k for _,i,k,_ in _texture_names(bank.read(bank.mapping)) if i==slot),None)
        else:
            from donor_cat_effects import _header,_resources
            raw=bank.read(bank.entries[name])
            names=_resources(raw,_header(raw))
            key=next((k for group,k,_,_ in names.values() if group!=1 and bank.textures[k]==slot),None)
        check(key,"BR3M image")
        atlas,j=bank.texture(key)
        return atlas.atlas.read(j,level,info)
    bank,entry,raw=bank.geometry(name)
    keys={d.texture for d in _draws(raw) if d.texture}
    match=next((k for k in keys if bank.textures.get(k)==slot),None)
    check(match,"BR3M image")
    atlas,j=_layer(bank,match)
    return atlas.atlas.read(j,level,info)


def scene(source,archive,name,index,render):
    from donor_model import pack
    bank,entry,raw=_bank(source,archive).geometry(name)
    slots=[]
    links=[]
    objects=[]
    textures={}
    for i,draw in enumerate(_draws(raw)):
        texture=draw.texture
        refs=[]
        title=f"{entry.note} [{i}]"
        if texture:
            actual,slot=_layer(bank,texture)
            origin=f"{actual.atlas.label}/{slot} · {texture}"
            refs=[link(source.game,archive,name,index,bank.textures[texture],"colour",origin)]
            title+=" · "+texture
        slots.append(dict(name=title,triangles=len(draw.faces),images=[r["path"] for r in refs]))
        if not render:continue
        key=texture or f"solid/{i}"
        if key not in textures:
            if texture:im=actual.atlas.read(slot)
            else:
                colour=draw.shades[1]
                im=Image.new("RGBA",(2,2),tuple(colour.to_bytes(4,"little")))
            textures[key]=png(im)
        mesh=dict(vertices=draw.points*.01,normals=draw.normals,uv=draw.uv,parts={i:draw.faces})
        objects.append((entry.note,mesh,{i:key}))
        links.append(refs)
    if not render:return slots
    result=pack(objects,textures)
    for mesh,row,refs in zip(result["meshes"],slots,links,strict=True):
        mesh["parts"][0].update(sourcePart=row["name"],sourceMaps=refs)
    return result


def _details(bank,entry,base):
    target,material,raw=bank.geometry(entry.name)
    if bank!=target:
        yield record("Shared","BR3M",base,entry.note,fields(dict(vertices=3,area=0,source=material.name)),material.name)
        return
    h=words(raw,0,16)
    yield record("BR3M","BR3M",base,entry.note,fields(dict(version=h[1],parts=h[12]&255,
                 textures=(h[12]>>8)&255,indices=h[6],points=h[7],areas=h[8])))
    for i,draw in enumerate(_draws(raw)):
        texture=None
        slot=None
        target=None
        if draw.texture:
            owner,slot=_layer(bank,draw.texture)
            texture=owner.atlas.label
            target=owner.mapping.name
        info=dict(vertices=len(draw.points),stride=draw.step,triangles=len(draw.faces),
                  texture=draw.texture,slot=slot,bank=texture,colours=[f"{v:08X}" for v in draw.shades],
                  lastArea=float(draw.areas[-1]))
        yield record(i,"Material",base+h[5]+88*i,entry.note+" · "+(draw.texture or str(i)),fields(info),target)
        for j in range(0,len(draw.points),32):
            rows=slice(j,j+32)
            info=dict(xyz=draw.points[rows].tolist(),normal=draw.normals[rows].tolist(),
                      colour=draw.colour[rows].tolist())
            if draw.texture:info["uv"]=draw.uv[rows].tolist()
            yield record(f"{i}.{j}","Vertex",base+draw.pos+draw.step*j,f"{entry.note} [{i}] · {j}",fields(info))
        for j in range(0,len(draw.faces),32):
            rows=slice(j,j+32)
            info=dict(indices=draw.faces[rows].tolist(),areaOffset=base+draw.areaPos+4*j,
                      accumulatedArea=draw.areas[rows].tolist())
            yield record(f"{i}.{j}","Face",base+draw.facePos+6*j,f"{entry.note} [{i}] · {j}",fields(info))


def data_rows(raw,base,name,source):
    archive=name.rsplit("/",1)[0]
    bank=_bank(source,archive)
    entry=bank.entries[name]
    if entry.title=="BM_EFF_TEX_ID":
        for pos,i,key,local in _texture_names(raw):
            owner,slot=bank.texture(key)
            yield record(i,"BR_IMAGE",base+pos,key,fields(dict(local=local,slot=slot,source=owner.atlas.label,
                         bytes=owner.atlas.slots[slot][1])),owner.atlas.label)
    elif entry.title=="BM_EFF_MODEL":
        yield from _details(bank,entry,base)
    else:
        from donor_cat_effects import inspect
        yield from inspect(raw,base,bank,entry)

"""Ninja Wars FxED packages. Graphics records bind model and DDS indices."""
from collections import defaultdict
import io
import math
import re
import numpy as np
from action_u import directory,words
from classic_world import png,normals
from donor_legacy_model import check,link
from donor_legacy_tmd import _Atlas,_slice,_draws
from donor_structured import fields,record


_GROUP=r"FxED/(?:ch\d\d|com)\.cat/0#"
_STRIDES=(128,64,80,400,272,8)
_SECTIONS=("Node","Instance","Emitter","Particle","Graphics","Curve")


def nested(name):
    return re.fullmatch(_GROUP+r"3(?:@model/(\d{1,4})\.tmd2)?",name)


def supported(name):
    return re.fullmatch(_GROUP+r"[0-3]",name)


def _geometry(raw,w,n,faces):
    """Flat effects use packed UVs or float2. 0xb7 appends one extra word."""
    fmt=w[1]>>16
    layout={0x97:(24,20),0x9f:(32,28),0x197:(28,24),0xb7:(28,20),0x1097:(28,20),0x109f:(36,28)}
    check(fmt in layout,"FxED vertex format")
    stride,p=layout[fmt]
    start=w[23]
    end=w[24] or len(raw)
    check(start>=160 and start+n*stride<=end<=len(raw) and end-(start+n*stride)<16,"FxED vertices")
    xyz=np.ndarray((n,3),"<f4",raw,start,(stride,4)).astype(float)
    if fmt&0x1000:uv=np.ndarray((n,2),"<f4",raw,start+p,(stride,4)).astype(float)
    else:uv=np.ndarray((n,2),"<i2",raw,start+p,(stride,2))/1024.
    norm=np.ndarray((n,3),"u1",raw,start+12,(stride,1))/127.5-1
    bad=np.abs(np.linalg.norm(norm,axis=1)-1)>.05
    if bad.any():norm[bad]=normals(xyz,faces)[bad]
    check(np.isfinite(xyz).all() and np.isfinite(uv).all(),"FxED coordinates")
    return dict(vertices=xyz,uv=uv,normals=norm)


def _graphics(rows,models,textures):
    """Type 4 addresses the model array. Sprite types address the DDS table."""
    usage=defaultdict(list)
    refs={}
    for i,words_ in enumerate(rows):
        model,flag,mode,first,second,tag=map(int,words_.view("<u2")[4:10])
        kind=tag>>8
        slots=tuple(dict.fromkeys(k for k in (first,second) if k!=65535))
        if kind==4:
            check(model<models and slots,"FxED model")
            usage[model].append((i,slots))
        else:
            slots=tuple(dict.fromkeys((model,*slots)))
            model=None
        check(all(j<textures for j in slots),"FxED texture")
        refs[i]=dict(model=model,textures=slots,type=kind,flags=(flag,mode,tag&255))
    return usage,refs


class Bank:
    standalone=False

    def __init__(self,source,archive):
        path=source.path(archive)
        self.archive=archive
        with path.open("rb") as f:
            entries={(k,i):(at,n)for k,i,at,n in directory(f,path.stat().st_size,ninja=True)}
            self.positions=[entries[0,k][0] for k in range(len(entries))]
            raw=_slice(f,*entries[0,0])
            names=_slice(f,*entries[0,1]).decode("cp932")
            self.container=_slice(f,*entries[0,3]) if (0,3) in entries else None
        self.images=_Atlas(path,*entries[0,2],archive+"/0#2")
        self.labels={}
        self.models=[]
        self.textures=["#0"]
        self.lines=[]
        n=0
        for line in names.splitlines(keepends=True):
            text=line.strip()
            if text.endswith(".tmd2"):self.models.append(text)
            elif text.endswith(".dds"):self.textures.append(text)
            elif match:=re.fullmatch(r"(\d+)\t(.+)",text):self.labels[int(match[1])]=match[2]
            if text:self.lines.append((n,text))
            n+=len(line.encode("cp932"))
        self.files=list(directory(io.BytesIO(self.container),len(self.container),ninja=True)) if self.container else []
        check(len(self.models)==len(self.files)<=1024 and len(self.textures)==len(self.images.slots),"FxED names")
        check(all(k==0 and i==j and n>=160 and self.container[p:p+4]==b"tmd0"
                  for j,(k,i,p,n) in enumerate(self.files)),"FxED model bank")
        self._sections(raw)

    def _sections(self,raw):
        h=words(raw,0,24)
        check(raw[:4]==b"fx00" and h[1]==257,"FxED header")
        self.sections=[]
        self.offsets=h[4:16:2]
        for j,(start,count,width) in enumerate(zip(self.offsets,h[18:],_STRIDES)):
            end=self.offsets[j+1] if j<5 else len(raw)
            check(96<=start<=end<=len(raw) and end-start==width*count,"FxED table")
            self.sections.append(np.frombuffer(raw,"<u4",count*(width//4),start).reshape(count,width//4))
        self.usage,self.refs=_graphics(self.sections[4],len(self.models),len(self.textures))

    def read(self,slot):
        check(0<=slot<len(self.files),"FxED model index")
        _,_,p,n=self.files[slot]
        raw=self.container[p:p+n]
        h=words(raw,0,40)
        check(h[10]==160 and not h[36] and not h[38],"FxED dynamic material")
        return raw,h,_draws(raw,h,True,effect=True)

    def model(self,name,index,render,slot):
        from donor_model import pack
        group=range(len(self.files)) if slot is None else [slot]
        objects=[]
        images={}
        sources=[]
        result=[]
        columns=math.ceil(math.sqrt(len(group)))
        for j in group:
            raw,h,(nv,faces,parts,materials)=self.read(j)
            files=list(dict.fromkeys(i for _,slots in self.usage.get(j,()) for i in slots))
            check(files,"FxED model references")
            maps=[link(10,self.archive,name,index,i,"colour" if rank==0 else "reference",self.textures[i])
                  for rank,i in enumerate(files)]
            title=f"{j} · {self.models[j]}"
            captions=[]
            for key,polygons in parts.items():
                label=f"{title} · {materials[key][0]} [{key}]"
                captions.append((label,maps))
                result.append(dict(name=label,triangles=len(polygons),images=[m["path"] for m in maps]))
            if not render:continue
            sources.append(captions)
            value=_geometry(raw,h,nv,faces)
            value["parts"]=parts
            if slot is None:
                # The package is a library, not one scene. Space parts out
                # only in its overview. Individual previews retain native size.
                p=value["vertices"]
                center=(p.min(0)+p.max(0))/2
                scale=max(float(np.ptp(p,axis=0).max()),1.e-6)
                value["vertices"]=(p-center)/scale+[1.25*(j%columns),-1.25*(j//columns),0.]
            image=files[0]
            if image not in images:images[image]=png(self.images.read(image))
            objects.append((title,value,dict.fromkeys(parts,image)))
        if not render:return result
        scene=pack(objects,images)
        for obj,group in zip(scene["meshes"],sources,strict=True):
            for part,(title,maps) in zip(obj["parts"],group,strict=True):
                part.update(sourcePart=title,sourceMaps=maps)
        return scene

    def rows(self,section):
        base=self.positions[section]
        path=self.archive+"/0#"
        if section==3:
            for j,(_,_,p,n) in enumerate(self.files):
                _,_,(nv,faces,_,_)=self.read(j)
                refs=[dict(graphics=i,slots=slots,maps=[self.textures[x] for x in slots])
                      for i,slots in self.usage.get(j,())]
                yield record(j,"CAT_MODEL",base+p,self.models[j],
                             fields(dict(vertices=nv,triangles=len(faces),bytes=n,source=path+"2",uses=refs)))
        elif section==2:
            for j,((p,n),name) in enumerate(zip(self.images.slots,self.textures,strict=True)):
                yield record(j,"DDS",p,name,fields(dict(layer=j,bytes=n)),path+"1")
        elif section==1:
            for j,(p,text) in enumerate(self.lines):
                ident,sep,title=text.partition("\t")
                target=path+"3" if text.endswith(".tmd2") else path+"2" if text.endswith(".dds") else path+"0"
                yield record(ident if sep else j,"FxED",base+p,title if sep else text,text,target)
        else:
            for k,values in enumerate(self.sections):
                pos=base+self.offsets[k]
                if k==5:
                    for j in range(0,len(values),32):
                        yield record(j,"Curve",pos+8*j,f"{j}–{min(j+31,len(values)-1)}",
                                     fields(dict(samples=values[j:j+32].tolist())))
                    continue
                for j,values_ in enumerate(values):
                    ident=int(values_[0])
                    title=self.labels.get(ident,f"{_SECTIONS[k]} #{j}") if k!=1 else f"#{j}"
                    target=None
                    if k==4:
                        refs=self.refs[j]
                        info=dict(id=ident,**refs,maps=[self.textures[t]for t in refs["textures"]])
                        if refs["model"] is not None:
                            info.update(file=self.models[refs["model"]])
                            target=self.models[refs["model"]] if self.standalone else path+"3"
                        else:target=self.images.label if self.standalone else path+"2"
                    elif k==0:
                        pose=values_.view("<f4")
                        check(np.isfinite(pose[1:10]).all() and np.isfinite(pose[16:]).all(),"FxED transform")
                        info=dict(id=ident,position=pose[1:4].tolist(),rotation=pose[4:7].tolist(),
                                  scale=pose[7:10].tolist(),matrix=pose[16:].reshape(4,4).tolist(),
                                  first=int(values_[14]),count=int(values_[11]))
                    else:info=dict(id=ident)
                    info["values"]=values_.tolist()
                    yield record(j,_SECTIONS[k],pos+j*_STRIDES[k],title,fields(info),target)


def bank(source,archive):
    current=getattr(source,"_legacy_fx_bank",None)
    if current is None or current.archive!=archive:
        current=source._legacy_fx_bank=Bank(source,archive)
    return current


class External(Bank):
    """Direct TMD members use the adjacent FBIN and LDS instead of an inner CAT."""
    standalone=True

    def __init__(self,source,stem):
        check(stem in ("FxED/act_sample","FxED/common"),"FxED group")
        self.archive=stem+".cat"
        self.positions=(0,)
        self.labels={}
        path=source.path(self.archive)
        with path.open("rb") as stream:
            self.files=list(directory(stream,path.stat().st_size,ninja=True))
        check(all((kind,i)==(0,j) for j,(kind,i,_,_) in enumerate(self.files)),"FxED models")
        self.models=[self.archive+"/0#"+str(i) for i in range(len(self.files))]
        self.program=stem+".fbin"
        image=stem+".lds"
        path=source.path(image)
        self.images=_Atlas(path,0,path.stat().st_size,image)
        self.textures=[image+"/"+str(i) for i in range(len(self.images.slots))]
        path=source.path(self.program)
        with path.open("rb") as stream:
            raw=_slice(stream,0,path.stat().st_size)
        self._sections(raw)

    def slots(self,model):
        return tuple(dict.fromkeys(i for _,slots in self.usage.get(model,()) for i in slots))

    def data_rows(self,raw,base,name):
        if name==self.program:
            yield from self.rows(0)
            return
        j=self.models.index(name)
        h=words(raw,0,40)
        nv,faces,parts,materials=_draws(raw,h,True,effect=True)
        desc=dict(vertices=nv,triangles=len(faces),graphics=self.usage.get(j,()),
                  textureSlots=self.slots(j),textureFile=self.images.label)
        yield record(j,"TMD2",base,f"{nv} V   ·   {len(faces)} △",fields(desc),self.program)
        for i,batch in parts.items():
            shader,slots=materials[i]
            desc=dict(id=i,shader=shader,triangles=len(batch),staticSlots=slots,dynamicSlots=self.slots(j))
            yield record(i,"TMD_MAT",base+h[14]+20*i,f"#{i}   ·   {shader}",fields(desc),self.images.label)


def external(source,stem):
    current=getattr(source,"_legacy_fx_external",None)
    if current is None or current.archive!=stem+".cat":
        current=source._legacy_fx_external=External(source,stem)
    return current

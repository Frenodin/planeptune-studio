"""Hyperdevotion Noire PCK model previews and source references."""
import io
import struct
from types import SimpleNamespace
import numpy as np
from PIL import Image
from classic_world import battle,normals,png
from donor_legacy_model import check,link,_records
from noire import directory,words
from noire_mdl import tables,member,map_layers
from noire_mesh import entries


def load(source,archive,name,index):
    """Match an ANM to the same-name MDL or to the only model in the pack."""
    raw=source.read(archive)
    animation=None
    if ".anm#" in name.lower():
        items=list(directory(io.BytesIO(raw),len(raw)))
        ordinal=int(name.rsplit("#",1)[1])
        i,file,p,n,compressed=items[ordinal]
        check(i==ordinal and not compressed and file.lower().endswith(".anm"),"ANM index")
        animation=raw[p:p+n]
        choices=[item for item in items if item[1].lower().endswith(".mdl") and not item[-1]]
        if len(choices)>1:
            choices=[item for item in choices if item[1][:-4].casefold()==file[:-4].casefold()]
        check(len(choices)==1,"ANM model")
        pos,model,*_=choices[0]
        name=archive+"/"+model.replace("\\","/").lstrip("/")+f"#{pos}"
        # Pack entries are indexed in directory order.
        index+=pos-ordinal
        check(_records(source)[index][:2]==(archive,name),"ANM model identity")
    _,_,p,n,_=member(raw,archive,name)
    return raw,tables(raw[p:p+n]),name,index,animation


def _textures(t):
    return list(entries(t["Texture"],1024)) if words(t["Texture"],12)[0] else []


def texture(tex,level=0,info=None):
    """MDL keeps the mip count in the low nibble of the format's top byte."""
    fmt,size,w,h=words(tex,76,4)
    codec={1:1,2:3}.get(fmt>>28)
    levels=fmt>>24&15
    check(codec and 0<w<=4096 and 0<h<=4096 and len(tex)==92+size and
          0<=level<levels<=max(w,h).bit_length(),"MDL texture dimensions")
    sizes=[((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)*(8 if codec==1 else 16)
           for i in range(levels)]
    check(sum(sizes)==size,"MDL texture levels")
    start=92+sum(sizes[:level])
    if info is not None:info.update(levels=levels,codec="BC1" if codec==1 else "BC3")
    return Image.frombytes("RGBA",(max(1,w>>level),max(1,h>>level)),
                           tex[start:start+sizes[level]],"bcn",codec)


def image(source,archive,name,index,slot,level,info):
    textures=_textures(load(source,archive,name,index)[1])
    check(0<=slot<len(textures),"MDL texture index")
    return texture(textures[slot],level,info)


def _label(raw):
    return raw[:48].partition(b"\0")[0].decode("cp932","replace")


def _materials(t,archive,name,index):
    textures=_textures(t)
    slots=[]
    for i in range(words(t["Material"],12)[0]):
        pos=16+56*i
        label=_label(t["Material"][pos:pos+48])
        effect,=words(t["Material"],pos+48)
        check(effect<words(t["Effect"],12)[0],"MDL effect")
        at=16+328*effect
        flags,=words(t["Effect"],at)
        rgba=struct.unpack_from("<4f",t["Effect"],at+20)
        refs={}
        for mask,offset in ((2,88),(4,128),(8,168),(32,208),(256,288)):
            if not flags&mask:continue
            k,=words(t["Effect"],at+offset)
            check(k<len(textures),"MDL effect reference")
            title=_label(textures[k]) or f"Texture {k}"
            refs.setdefault(k,link(11,archive,name,index,k,"colour" if mask==2 else "reference",title))
        if flags&2 and "face" in _label(textures[next(iter(refs))]).lower():
            # Additional face cells are unnamed Texture entries of the same model.
            for k,tex in enumerate(textures):
                if not _label(tex):refs.setdefault(k,link(11,archive,name,index,k,"reference",f"Texture {k}"))
        if not flags&2:check(all(0<=v<=1 for v in rgba),"MDL diffuse colour")
        slots.append((label,refs,tuple(round(v*255) for v in rgba) if not flags&2 else None))
    return slots


def _weights(t,objects):
    """Use the original per-draw joint palette, including rigid attachments."""
    meshes=list(entries(t["Mesh"],4096))
    ctl=t["Controll"]
    result=[]
    for j,(_,v,_) in enumerate(objects):
        node,mesh,_,group=words(t["DrawList"],16+116*j,4)
        raw=meshes[mesh]
        flags,n,count=words(raw,0,3)
        check(n==len(v["vertices"]),"MDL joint vertex count")
        if flags in (4,20):
            check(group<words(ctl,12)[0],"MDL joint palette")
            p=16+3812*group
            size=words(ctl,p)[0]
            check(0<size<=56,"MDL palette bounds")
            palette=np.array(words(ctl,p+4,size))
            start=((28+36*n+2*count+3)&~3)+8
            check(start+20*n==len(raw),"MDL weight bounds")
            values=np.frombuffer(raw,[("j","u1",4),("w","<f4",4)],n,start)
            w=values["w"].astype(float)
            check(w.min()>=0 and np.allclose(w.sum(axis=1),1,atol=.0005),"MDL skin weights")
            used=np.where(w>0,values["j"],0)
            check(used.max()<size,"MDL joint")
            joints=palette[used]
            w/=w.sum(axis=1)[:,None]
        else:
            joints=np.full((n,4),node,dtype=np.int32)
            w=np.zeros((n,4))
            w[:,0]=1
        result.append((joints,w))
    return tuple(map(np.concatenate,zip(*result)))


def _markers(t):
    """Separate, labelled inspection geometry for camera and effect hierarchies."""
    node=t["Node"]
    count,=words(node,12)
    check(1<=count<=256 and not words(t["Mesh"],12)[0],"MDL node count")
    camera=words(t["Camera"],12)[0] if "Camera" in t else -1
    world=np.linalg.inv(np.stack([np.frombuffer(node,"<f4",16,152+196*j).reshape(4,4).T
                                  for j in range(count)]).astype(float))
    points=world[:,:3,3]
    scale=max(0.01,np.linalg.norm(np.ptp(points,axis=0))*.018)
    parents={}
    pending=[(0,-1)]
    while pending:
        j,parent=pending.pop()
        if j==-1:continue
        check(0<=j<count and j not in parents,"MDL node hierarchy")
        parents[j]=parent
        child,sibling=struct.unpack_from("<ii",node,72+196*j)
        pending.extend(((child,j),(sibling,parent)))
    check(len(parents)==count and camera<count,"MDL nodes")
    colors={"camera":(242,164,58),"joint":(66,196,211),"link":(118,134,193)}
    images={k:png(Image.new("RGB",(2,2),v)) for k,v in colors.items()}
    coords=[]
    ids=[]
    parts={}
    for j,p in enumerate(points):
        k=len(coords)
        basis=np.vstack((np.eye(3),-np.eye(3)))
        coords.extend(p+(scale*(1.55 if j==camera else 1))*basis)
        ids.extend([j]*6)
        name=_label(node[20+196*j:20+196*j+48]) or str(j)
        faces=np.array([[0,1,2],[1,3,2],[3,4,2],[4,0,2],[1,0,5],[3,1,5],[4,3,5],[0,4,5]])+k
        parts[f"Node {j} · {name}"]=(faces,"camera" if j==camera else "joint")
        parent=parents[j]
        if parent<0:continue
        d=points[parent]-p
        if np.linalg.norm(d)<1.e-7:continue
        axis=np.eye(3)[np.argmin(np.abs(d))]
        across=np.cross(d,axis)
        across*=.24*scale/np.linalg.norm(across)
        k=len(coords)
        coords.extend([p+across,p-across,points[parent]-across,points[parent]+across])
        ids.extend([j,j,parent,parent])
        parts[f"{parent} → {j}"]=(np.array([[0,1,2],[0,2,3]])+k,"link")
    xyz=np.array(coords)
    indices={k:f for k,(f,_) in parts.items()}
    bindings={k:color for k,(_,color) in parts.items()}
    v=dict(vertices=xyz,uv=np.zeros((len(xyz),2)),parts=indices,
           normals=normals(xyz,np.concatenate(list(indices.values()))))
    joints=np.repeat(np.asarray(ids)[:,None],4,axis=1)
    weights=np.zeros_like(joints,dtype=float)
    weights[:,0]=1
    return v,bindings,images,(joints,weights)


def scene(source,archive,name,index,render,*,world=False):
    from donor_model import pack
    raw,t,model,model_id,animation=load(source,archive,name,index)
    if "Material" not in t:
        if not render:return []
        v,bindings,images,skin=_markers(t)
        result=pack([(model,v,bindings)],images)
        result["nodeOnly"]=True
    else:
        mats=_materials(t,archive,model,model_id)
        meshes=list(entries(t["Mesh"],4096))
        draws=[]
        used=set()
        for j in range(words(t["DrawList"],12)[0]):
            node,mesh,material,_=words(t["DrawList"],16+116*j,4)
            used.add(material)
            count=words(meshes[mesh],8)[0]//3
            label,refs,color=mats[material]
            draws.append((label or str(material),count,list(refs.values()),color))
        if not render:
            for i,(label,refs,color) in enumerate(mats):
                if i not in used:draws.append((label or str(i),0,list(refs.values()),color))
            return [dict(name=label,triangles=n,images=[ref["path"] for ref in refs])
                    for label,n,refs,_ in draws]
        local=SimpleNamespace(app=source.app,read=lambda _:raw)
        objects,images,_=battle(local,archive,selection=model)
        layers=map_layers(objects) if archive.lower().startswith("model/map/main/") else None
        skin=_weights(t,objects) if animation else None
        parts={}
        binds={}
        start=0
        for j,(_,part,br) in enumerate(objects):
            slot=f"{j} · "+draws[j][0]
            key=br["main"]
            color=draws[j][3]
            if color is not None:images[key]=png(Image.new("RGBA",(2,2),color))
            parts[slot]=part["parts"]["main"]+start
            binds[slot]=key
            start+=len(part["vertices"])
        if world:return objects,images
        v={k:np.concatenate([obj[1][k]for obj in objects]) for k in ("vertices","normals","uv")}
        v["parts"]=parts
        result=pack([(model,v,binds)],images)
        for j,part in enumerate(result["meshes"][0]["parts"]):
            part["sourceMaps"]=draws[j][2]
            if layers:part["sourcePart"]=layers[j]
    if animation:
        from donor_legacy_anm import attach
        attach(result,animation,t,name.rsplit("/",1)[-1].partition("#")[0],v["vertices"],*skin)
    return result

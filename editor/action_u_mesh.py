"""Neptunia U tmd0, PC 32-byte vertex layout, CAT texture and joint palettes."""
import io
import numpy as np
from action_u import directory, dds, require, words
from rebirth_rig import MAP


def records(data,offset,count,dtype,width):
    size=np.dtype(dtype).itemsize*width
    require(0<count<=1000000 and offset+size*count<=len(data),"tmd0 array")
    return np.frombuffer(data,dtype=dtype,offset=offset,count=count*width).reshape(count,width)


def decode(b):
    require(b[:8]==b"tmd0\0\0\xe7\x08" and words(b,8)[0]&255==32,"tmd0 layout")
    cmd,commands=words(b,48,2)
    pal,palettes,mat,materials,idx,draws,tri,triangles,vertices,start=words(b,64,10)
    bind,n,tree,ns=words(b,132,4)
    require(n==ns and 0<n<256 and start+vertices*32<=bind,"tmd0 skeleton")
    sk=records(b,tree,n,"<u4",6)
    parents=sk[:,4].view("<i4").tolist()
    require(parents[0]==-1 and all(0<=p<i for i,p in enumerate(parents[1:],1)),"parent")
    inv=records(b,bind,n,"<f4",16).reshape(n,4,4).transpose(0,2,1).astype(float)
    require(np.isfinite(inv).all() and np.allclose(inv[:,:3,:3],np.eye(3),atol=.0001),"rest pose")
    rest=np.linalg.inv(inv)
    rest[:,:3,3]*=.01
    raw=records(b,start,vertices,"u1",32)
    xyz=raw[:,:12].copy().view("<f4").astype(float)*.01
    normals=raw[:,20:23]/127.5-1
    uv=raw[:,28:32].copy().view("<i2")/1024.
    uv[:,1]+=1
    weights=raw[:,12:16]/255.
    zero=np.linalg.norm(normals,axis=1)<.01
    normals[zero]=[0,1,0]
    require(np.isfinite(xyz).all() and np.allclose(weights.sum(1),1) and
            np.allclose(np.linalg.norm(normals,axis=1),1,atol=.02),"vertex layout")
    joints=np.zeros((vertices,4),dtype="u1")
    seen=np.zeros(vertices,dtype=bool)
    faces=records(b,tri,triangles,"<u2",3).astype("<i4")
    require(faces.max()<vertices,"triangle index")
    parts={}
    material=palette=None
    used=set()
    for word in records(b,cmd,commands,"<u2",1).ravel().tolist():
        op,slot=divmod(word,4096)
        if op==1:
            material=palette=None
        elif op==2:
            require(slot<materials,"material")
            material=words(b,mat+slot*200+8)[0]
        elif op==4:
            require(slot<palettes,"palette")
            pos=pal+slot*132
            size=words(b,pos)[0]
            require(1<=size<=32,"palette size")
            palette=np.asarray(words(b,pos+4,size))
            require(palette.max()<n,"palette index")
        elif op==3:
            require(slot<draws and slot not in used and material is not None and palette is not None,"draw")
            used.add(slot)
            flag,first=words(b,idx+slot*8,2)
            count=flag & 65535
            require(count and first+count<=triangles,"draw bounds")
            group=faces[first:first+count]
            parts.setdefault(material,[]).append(group)
            ids=np.unique(group)
            active=weights[ids]>0
            refs=np.where(active,raw[ids,16:20],0)
            require(refs.max()<len(palette),"vertex joint")
            batch=np.where(active,palette[refs],0)
            require(np.all((joints[ids]==batch)|~seen[ids,None]),"conflicting vertex palettes")
            joints[ids]=batch
            seen[ids]=True
        else:
            raise ValueError("tmd0 command")
    require(len(used)==draws and seen.all() and sum(len(g) for v in parts.values() for g in v)==triangles,"draws")
    return dict(vertices=xyz,normals=normals,uv=uv,weights=weights,joints=joints,rest=rest,
                parents=parents,ids=sk[:,0].tolist(),parts={k:np.concatenate(g) for k,g in parts.items()})


def joint_labels():
    # Joint IDs are shared across costumes. The number of hair and cloth joints varies.
    keys=(3502629220,3634891543,3042508516,4188039365,2386009624,165002967,
          1923054338,2855474325,173039107,3134038616,1502495602,780760036,3078627934,
          1539898667,751816125,3049692167,1510643484,755869578,3020224048,
          2291156577,1346120182,4032783200,1086496571,2254334609,4049164807,1750076349,
          2216219848,4078953566,1779873252,2245705471,4074606185,1809113043,
          1780428627,1758112273,3016778138,1370314402,2416972336,2462422898,1239375097,2879548353)
    labels=["root","spine_00","spine_01","spine_02","neck","head"]
    for side in ("R","L"):
        labels.extend(side+"_"+j for j in ("shoulder","arm","elbow","hand"))
        labels.extend(f"{side}_{digit}_{j:02}" for digit in ("thumb","index","middle") for j in (1,2,3))
    labels.extend(side+"_"+j for side in ("R","L") for j in ("leg_01","leg_02","foot_01","toe"))
    return dict(zip(keys,labels,strict=True))


def skeleton(ids):
    lookup=joint_labels()
    require(len(ids)==len(set(ids)) and lookup.keys()<=set(ids) and ids[6]==165002967,"CAT joint identifiers")
    return [lookup.get(v,f"U_{v:08x}") for v in ids]


def merge_processor(body,attachment,names,parents,matrices):
    # The processor uses its own palette but is in the body's world space.
    lookup={key:i for i,key in enumerate(body["ids"])}
    require(len(lookup)==len(body["ids"]) and len(set(attachment["ids"]))==len(attachment["ids"]),"bone ids")
    mapping=[]
    shared=0
    for i,(key,parent,rest) in enumerate(zip(attachment["ids"],attachment["parents"],attachment["rest"])):
        p=mapping[parent] if parent>=0 else -1
        if key in lookup:
            j=lookup[key]
            require(p==parents[j] and np.allclose(matrices[j],rest,atol=.0001),"processor bind")
            shared+=1
        else:
            require(p>=0,"processor root")
            j=len(names)
            names.append(f"Pro_{key:08x}")
            parents.append(p)
            matrices.append(rest)
        mapping.append(j)
    require(shared>0 and len(mapping)==len(attachment["ids"]) and len(names)<256,"processor layout")
    attachment["joints"]=np.asarray(mapping,dtype="u1")[attachment["joints"]]
    return dict(shared=shared,added=len(mapping)-shared,mapping=mapping)


def geometry(source,form):
    chunks={}
    info=[]
    layout=[("mesh",0,"body"),("head",0,"face"),("head",1,"hair")]
    if "processor" in form:layout.append(("processor",0,"processor"))
    for field in dict.fromkeys(item[0] for item in layout):
        raw=source.read(form[field])
        for kind,index,at,size in directory(io.BytesIO(raw),len(raw)):
            if kind in (0,1):
                chunks[field,kind,index]=raw[at:at+size]
                info.append(dict(archive=form[field],kind=kind,index=index,offset=at,size=size))
    if source.game==8 and form["modelId"] in ("g08","g09") and ("head",0,1) not in chunks:
        # The transformed reporters have a complete body and a degenerate head placeholder.
        dummy=decode(chunks["head",0,0])
        require(len(dummy["vertices"])==3 and not dummy["vertices"].any(),"CAT empty head")
        layout=[("mesh",0,"body")]
    parts={}
    textures={}
    names=[]
    parents=[]
    matrices=[]
    batch=[]
    offset=0
    for field,index,label in layout:
        data=decode(chunks[field,0,index])
        tex=chunks[field,1,index]
        joint=len(names)
        if not joint:
            names.extend(skeleton(data["ids"]))
        elif field=="processor":
            form["binding"]=merge_processor(batch[0],data,names,parents,matrices)
        else:
            names.extend(f"U_{label}_{v:08x}" for v in data["ids"])
            data["vertices"]+=matrices[6][:3,3]
            data["rest"][:,:3,3]+=matrices[6][:3,3]
        if field!="processor":
            parents.extend((i+joint if i>=0 else (6 if joint else -1)) for i in data["parents"])
            matrices.extend(data["rest"])
            require(len(names)<=256,"CAT joint count")
            data["joints"]+=joint
        batch.append(data)
        for slot,group in data["parts"].items():
            # Face material 1 is the mouth interior in the same expression atlas.
            key=label+str(slot) if label in ("body","processor") else label
            if key not in textures:
                textures[key]=dds(tex,slot if label in ("body","processor") else 0)
            parts.setdefault(key,[]).append(group+offset)
        offset+=len(data["vertices"])
    # SvS has separate ring and little finger chains. Add target-only sockets
    # without changing any source weights or assigning guessed influences.
    extra=sorted(set(MAP)-set(names))
    require(len(extra)==12 and len(names)==len(set(names)),"finger layout")
    for name in extra:
        parent=names.index(name[0]+"_hand" if name.endswith("_01") else name[:-1]+str(int(name[-1])-1))
        names.append(name)
        parents.append(parent)
        matrices.append(matrices[parent].copy())
    view={k:np.concatenate([d[k] for d in batch]) for k in ("vertices","normals","uv","joints","weights")}
    view.update(parts={k:np.concatenate(v) for k,v in parts.items()},rest=np.stack(matrices),bones=names,
                parents=parents,armOnly=True)
    form.update(entries=info,vertices=offset,materials=list(parts),sourceBones=len(names)-len(extra),
                targetOnly=extra,triangles=sum(len(v) for v in view["parts"].values()),
                textures={k:list(v.size) for k,v in textures.items()})
    return view,{k+"_c":v for k,v in textures.items()}


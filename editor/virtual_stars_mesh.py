"""Virtual Stars Win64 · standard costumes and FA001 neutral faces."""
import re
import struct
import numpy as np
from rebirth_rig import convert, MAP
from virtual_stars import SETS, check, texture, path_for


def skeleton(b,offset,count,names,preview=False,world=False):
    parents=[]
    for i,name in enumerate(names):
        p=offset+64*i
        at,parent=struct.unpack_from("<Ih",b,p+4)
        check((parent==-1 if not i else 0<=parent<i) and
              b.startswith(name.encode()+b"\0",52+at),name)
        parents.append(parent)
    check(len(names)==count and len(set(names))==count,"joint names")
    inv=np.frombuffer(b,dtype="<f4",count=count*16,offset=offset+128*count).reshape(count,4,4).astype(float)
    xyz=-np.einsum("ni,nji->nj",inv[:,3,:3],inv[:,:3,:3])
    limit=1024 if preview and world else 64 if preview else 10
    check(np.isfinite(xyz).all() and np.abs(xyz).max()<limit,"bind matrices")
    return parents,xyz


def preview_vertices(raw,stride,layout):
    """Check semantic offsets before unpacking the three observed skin layouts."""
    fields=[(0,3,2,0),(12,3,2,2),(24,3,2,14),(36,3,2,15)]
    if stride>=68:fields.append((48,4,20,3))
    if stride==72:fields.append((52,4,20,4))
    fields.extend([(stride-16,2,2,8),(stride-8,4,7,7),(stride-4,4,4,1)])
    expected=b"".join(struct.pack("<HHBBBB",0,offset,count,kind,usage,0)
                      for offset,count,kind,usage in fields)+struct.pack("<4H",65535,0,0,0)
    check(stride in (64,68,72) and layout.startswith(expected),"vertex layout")
    # Colour channels are unused for geometry preview. Preserve the final UV, joint and weight fields.
    if stride==68:return raw
    filler=np.zeros((len(raw),4),dtype="u1")
    return np.hstack((raw[:,:48],filler,raw[:,-16:]))


def decode(b,face,slots=None,*,preview=False,world=False):
    check(not world or preview,"world preview only")
    check(len(b)>=52,"MDL")
    text,pal,n,_,_,_,shapes,draws,vb,ib,layouts,morph,_=struct.unpack_from("<13I",b)
    nodes=52+text+pal
    first=nodes+192*n
    records=first+384*shapes
    start=records+56*draws
    check(1<=n<=512 and text<=16384 and pal%2==0 and 1<=draws<=64 and draws<=shapes<=(128 if preview else 64) and
          ib%6==0 and 64*draws<=layouts<=80*draws and
          start+vb+ib+layouts+morph==len(b),"MDL sections")
    names=b[52:52+text].rstrip(b"\0").decode("ascii").split("\0")
    parents,bind=skeleton(b,nodes,n,names,preview,world)
    palette=np.frombuffer(b,dtype="<u2",count=pal//2,offset=52+text)
    fmt=np.dtype([("vertices","<f4",3),("normals","<f4",3),("unused","V28"),
                  ("uv","<f4",2),("joints","u1",4),("weights","u1",4)])
    records_data=[struct.unpack_from("<14I",b,records+56*j) for j in range(draws)]
    chunks=[]
    table=b[start+vb+ib:start+vb+ib+layouts]
    for _,_,p,size,stride,_,_,_,offset,*_ in records_data:
        check(stride in (64,68,72) and size and size%stride==0 and p+size<=vb,"stride")
        raw=np.frombuffer(b,dtype="u1",count=size,offset=start+p).reshape(-1,stride)
        chunks.append(preview_vertices(raw,stride,table[8*offset:]))
    data=np.concatenate(chunks).view(fmt).reshape(-1)
    mesh={name:data[name].astype(float) for name in ("vertices","normals","uv","weights")}
    mesh["weights"]/=255
    limit=1024 if world else 64 if preview else 5
    check(all(np.isfinite(x).all() for x in mesh.values()) and np.allclose(mesh["weights"].sum(1),1)
          and np.abs(mesh["vertices"]).max()<limit and np.abs(mesh["uv"]).max()<(16 if preview else 2),"vertices")
    ids=np.zeros_like(data["joints"],dtype="u2")
    parts={}
    vo=io=vertex=0
    materials=("face","face_parts","face_parts","face_parts","face_parts") if face else ("hair","body","body","weapon")
    if slots:materials=slots
    for j in range(draws):
        shape,amount,p,size,stride,q,length,width,_,base,num,mat,_,_=struct.unpack_from("<14I",b,records+56*j)
        check(width in (1,2) and length%(width*6)==0 and p==vo and q==io and p+size<=vb and
              q+length<=ib and 0<num<=32 and base+num<=len(palette) and mat<len(materials) and
              amount>0 and shape+amount<=shapes,"draw")
        local=data["joints"][vertex:vertex+size//stride]
        bones=palette[base:base+num]
        check(local.size and local.max()<num and bones.max()<n,"palette")
        ids[vertex:vertex+size//stride]=bones[local]
        f=np.frombuffer(b,dtype="<u2" if width==1 else "<u4",count=length//(2*width),offset=start+vb+q).reshape(-1,3)
        check(f.size and f.max()<size//stride,"index buffer")
        parts.setdefault(materials[mat],[]).append(f.astype(np.int32)+vertex)
        vertex+=size//stride
        vo+=size
        io+=length
    check((vo,io)==(vb,ib),"draw coverage")
    # The inverse binds of unweighted sockets are identity. Reconstruct their
    # actual frames from the local rotation and translation of every parent.
    from pssg_motion import rotation
    local=np.frombuffer(b,dtype="<f4",count=n*16,offset=nodes).reshape(n,16)
    rest=np.repeat(np.eye(4)[None],n,axis=0)
    pre=np.frombuffer(b,dtype="<f4",count=n*16,offset=nodes+64*n).reshape(n,4,4)
    orient=pre[:,:3,:3].transpose(0,2,1)
    rest[:,:3,:3]=(orient@rotation(local[:,4:8].astype(float)))*local[:,None,11:14]
    rest[:,:3,3]=local[:,8:11]
    for k,parent in enumerate(parents):
        if parent>=0:rest[k]=rest[parent]@rest[k]
    check(np.isfinite(rest).all(),"MDL rest")
    if not preview:
        used=np.unique(ids[mesh["weights"]>0])
        inverse=np.frombuffer(b,"<f4",count=n*16,offset=nodes+128*n).reshape(n,4,4)
        delta=inverse[used].transpose(0,2,1)[:,:3]@rest[used]-np.eye(4)[:3]
        for k in used[np.max(abs(delta),axis=(1,2))>.00025]:
            # C533 exports the two secondary coat pivots with an additional
            # cloth rotation. Keep the actual weighted bind, including roll.
            check(names[k] in ("DPB_Left_Front_coat_002_642_G5","DPB_Right_Front_coat_002_682_G5"),
                  "inverse bind pose")
            transform=np.eye(4)
            transform[:3]=inverse[k].T[:3]
            check(np.allclose(transform[:3,:3].T@transform[:3,:3],np.eye(3),atol=.00025),"cloth pose")
            rest[k]=np.linalg.inv(transform)
    mesh.update(joints=ids,parents=parents,bones=names,bind=bind,rest=rest,
                parts={name:np.concatenate(f) for name,f in parts.items()})
    return mesh


def material_paths(mdc, sskk, path):
    """Match the MDC slot order to this mesh's SSKK colour references."""
    check(len(mdc)>=48 and b"SSKKArchive" in sskk[:48],"material header")
    size,count=struct.unpack_from("<II",mdc)
    check(0<count<=64 and 0<size<=8192 and 48+size<=len(mdc),"material table")
    names=mdc[48:48+size].rstrip(b"\0").split(b"\0")
    check(len(names)==count and all(re.fullmatch(rb"[\w.-]{1,128}",name) for name in names),"material names")
    prefix=b"material:"+path.encode("ascii")+b".dae:"
    if prefix not in sskk:prefix=b"material:original/"+path.encode("ascii")+b".dae:"
    records=sskk.split(prefix)
    check(len(records)>1 and path.endswith(".mdl"),"material source")
    folder=b"MODEL/ATTACH/" if path.startswith("MODEL/ATTACH/") else b"MODEL/CHARA/"
    links={}
    for record in records[1:]:
        name=record[:129].split(b"\0",1)[0]
        if name not in names or name in links:continue
        refs={m for m in re.findall(folder+rb"[\w/]+_c\.dds\x00",record) if not m.endswith(b"_e_c.dds\0")}
        if len(refs)==1:
            links[name]=refs.pop()[:-1].decode("ascii")
    return [links.get(name,"slot/"+name.decode("ascii")) for name in names]


def character_preview(source, archive, member, path, raw):
    from virtual_stars import charhash
    rows=source.table(archive)[1]
    check(2<=member<len(rows) and [r[2] for r in rows[member-2:member+1]]==["bin","mdc","mdl"]
          and len({r[4] for r in rows[member-2:member+1]})==1,"material identity")
    slots=material_paths(source.read(archive,member-1,"mdc"),source.read(archive,member-2,""),path)
    view=decode(raw,False,slots,preview=True)
    images={}
    # A model and its colour maps can reside in distinct directories.
    # Prefer the same archive. Shared faces must also match a full registered path.
    if archive in (1,2,7,9,54):
        for name in view["parts"]:
            if not name.startswith("MODEL/CHARA/"):continue
            key=charhash(archive,name)
            ids=[j for j,row in enumerate(rows) if row[2]=="tex" and row[4]==key]
            owner=archive
            if not ids and archive in (1,2):
                owner=54 if archive==1 else 7
                try:
                    source.register(owner)
                    base=source.table(owner)[1]
                except (FileNotFoundError,ValueError):
                    continue
                ids=[j for j,row in enumerate(base) if row[2]=="tex" and
                     source.labels.get((owner,j))==name and row[4]==charhash(owner,name)]
            if len(ids)==1:
                try:images[name]=texture(source.read(owner,ids[0],"tex"))
                except (ValueError,KeyError):pass
    return view,images


def geometry(source,form):
    from virtual_stars_material import materials,colour
    from virtual_stars_index import namespace,key
    batches,entries,pieces = [],[],[]
    images,parts,maps = {},{},{}
    shift = 0
    body = form.get("archive",54)
    for i,name in ((body,form["mesh"]),(form.get("faceArchive",body),form["face"])):
        source.register(i)
        j = source.find(i,"mdl",key(namespace(i)+name.removesuffix(".mdl")))
        check(j is not None and source.label(i,j)==name,"actor model")
        raw = source.read(i,j,"mdl")
        labels = materials(source,i,j,raw)
        view = decode(raw,False,range(len(labels)))
        if batches:
            actor = batches[0]
            remap = np.zeros(len(view["bones"]),dtype="u2")
            used = np.unique(view["joints"][view["weights"]>0])
            for k in used:
                check(view["bones"][k] in actor["bones"],"face joint")
                remap[k] = actor["bones"].index(view["bones"][k])
            check(np.allclose(view["rest"][used],actor["rest"][remap[used]],atol=.0002),"face bind")
            view["joints"] = remap[view["joints"]]
        for slot,tri in view["parts"].items():
            label,refs = labels[slot]
            check(refs,"material")
            stem = refs[0].get("original",label).rsplit("/",1)[-1].removesuffix("_c.dds")
            part = re.sub(r"[^\w-]","_",stem)
            if part in maps and maps[part] and refs[0]["path"]!=maps[part][0]["path"]:
                part += "_"+str(slot)
            if part not in parts:
                images[part+"_c"] = colour(source,refs)
                maps[part] = []
            for ref in refs:
                if ref["role"]!="constant" and ref not in maps[part]:
                    maps[part].append(ref)
            parts.setdefault(part,[]).append(tri+shift)
        shift += len(view["vertices"])
        batches.append(view)
        entries.append(j)
        pieces.append(source.name(i,j))
    mesh = batches[0]
    for attr in ("vertices","normals","uv","joints","weights"):
        mesh[attr] = np.concatenate([v[attr] for v in batches])
    mesh.update(parts={k:np.concatenate(f) for k,f in parts.items()},sourceMaps=maps)
    if form.get("equipmentParts"):
        from virtual_stars_gear import attach
        for item in form["equipmentParts"]:
            attach(source,mesh,images,item)
    form.update(entries=entries,sourcePieces=pieces,vertices=len(mesh["vertices"]),
                triangles=sum(len(f) for f in mesh["parts"].values()),
                sourceBones=mesh["bones"],materials=list(mesh["parts"]),
                textures={k:list(v.size) for k,v in images.items()})
    return mesh,images


def alias(name):
    if name.startswith("ID_BDBone_"):
        key=name[10:].rsplit("_",1)[0]
        if key=="center":return "root"
        if key.endswith("_Wing"):return "spine_02"
        if "_sub_" in key:key=key.replace("_sub_","_")
        return key if key in MAP else None
    if name.startswith(("BDB_CE_center","BDB_CE_hip")):return "root"
    if name.startswith("BDB_Center_Neutral_"):
        key=name.split("_")[3]
        return f"spine_{int(name.split('_')[4])-1:02}" if key=="spine" else key
    m=re.match(r"BDB_(Left|Right)_(?:TOP|Neutral)_(\w+?)_(\d+)",name)
    if not m:return None
    side,key,index=m.groups()
    if key in ("thumb","index","middle","ring","pinky"):
        # Non-thumb chains start at a metacarpal in C510.
        i=int(index)-(key!="thumb")
        key="hand" if not i else f"{'pinkey' if key=='pinky' else key}_{i:02}"
    elif key=="foot":key="toe" if index=="002" else "foot_01"
    elif key=="leg":key="leg_"+index[-2:]
    else:key={"wristrot":"elbow","armrot":"arm","elbowtrans":"elbow","legrot":"leg_01","legtrans":"leg_02"}.get(key,key)
    return side[0]+"_"+key


def bind(view,target,form):
    names=list(MAP)
    parents=[]
    rest=[]
    for key in names:
        parent,m=target["Character1_"+MAP[key]]
        parents.append(next((i for i,n in enumerate(names) if "Character1_"+MAP[n]==parent),-1))
        t=np.eye(4)
        t[:3,3]=m[:3,3]*[-1,1,1]
        rest.append(t)
    remap=[]
    aliases={}
    for i,name in enumerate(view["bones"]):
        key=alias(name)
        if key:
            check(key in MAP,name)
            aliases[name]=key
        else:
            p=view["parents"][i]
            key=names[remap[p]] if p>=0 else "root"
        remap.append(names.index(key))
    check(set(aliases.values())==set(MAP),sorted(set(MAP)-set(aliases.values())))
    # Keep the original silhouettes. Correct the reach of each hand and its fingers.
    xyz=view["vertices"].copy()
    ids=np.asarray(remap,dtype="u1")[view["joints"]]
    for side in ("L_","R_"):
        joint=names.index(side+"hand")
        i=next(i for i,n in enumerate(view["bones"]) if aliases.get(n)==side+"hand" and "_hand_" in n)
        hand=view["bind"][i]
        check(.35<abs(hand[0])<.7 and hand[1]>1,"wrist")
        arm=[k for k,name in enumerate(names) if name.startswith(side) and name[2:].split("_")[0] not in ("leg","foot","toe")]
        influence=(np.isin(ids,arm)*view["weights"]).sum(1)*np.clip((abs(xyz[:,0])-.12)/(abs(hand[0])-.12),0,1)
        change=rest[joint][:3,3]-hand
        for start,end,bone in view.get("rigidAttachments",()):
            influence[start:end]=float(remap[bone] in arm)
        xyz+=influence[:,None]*change
    # This marker suppresses the extra SvS hair accessories and processor attachments only.
    names.append("VirtualStars")
    parents.append(0)
    rest.append(rest[0])
    rig=dict(view,vertices=xyz,joints=ids,bones=names,parents=parents,rest=np.stack(rest),armOnly=True)
    if "rigidAttachments" in view:
        rig["rigidAttachments"]=[(a,b,remap[k]) for a,b,k in view["rigidAttachments"]]
    spec,data,info=convert(rig,target)
    info.update(sourceToTarget={k:MAP[v] for k,v in aliases.items()})
    return spec,data,info

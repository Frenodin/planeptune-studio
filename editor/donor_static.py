"""Static ISM2 renderer inputs shared by equipment and environment imports."""
from struct import unpack_from
import re
import numpy as np
from rebirth_ism import require


def _layout(data,ps3):
    order='>' if ps3 else '<'
    def ints(off,n=1):
        require(0<=off<=len(data)-4*n and 0<=n<=65536,"offset")
        return unpack_from(order+f"{n}I",data,off)
    def children(off):
        tag,width,n=ints(off,3)
        require(12<=width<=128 and width%4==0,"node")
        return ints(off+width,n)
    require(data[:4]==b"ISM2" and ints(16)[0]==len(data),"static signature")
    count=ints(20)[0]
    require(1<=count<=64,"sections")
    sections=dict(zip(*[iter(ints(32,2*count))]*2))
    return ints,children,sections


def node_rows(data):
    """Read map fragments and the empty PAC/CPK scene records without meshes."""
    require(len(data)<=4096,"map fragment size")
    ints,children,sections=_layout(data,int.from_bytes(data[16:20],"big")==len(data))
    if len(data)==100 and sections=={33:48,3:80}:
        require(ints(20)[0]==2 and ints(48,2)==(33,12) and
                ints(80,5)==(3,20,0,0,0),"empty scene layout")
        offsets=children(48)
        require(offsets in ((64,),(68,69)) and data[offsets[0]]==0,"empty scene names")
        fields="nodes=0, meshes=0"
        if len(offsets)>1:
            end=data.find(b"\0",69,80)
            require(end>=69,"empty scene label")
            label=data[69:end].decode("cp932")
            if label:fields+=", "+label
        return [dict(key="0",kind="empty",text="ISM2",fields=fields,offset=80)]
    require(ints(20)[0]==5 and sections.keys()=={3,33,46,97,98},"map fragment layout")
    for tag,p in sections.items():
        require(ints(p,2)==(tag,20 if tag==3 else 12),"map section")
        children(p)
    names=[]
    for p in children(sections[33]):
        z=data.find(b"\0",p,p+1024)
        require(z>=p,"map name")
        names.append(data[p:z].decode("cp932"))
    def name(index):
        require(index<len(names) and names[index],"map name index")
        return names[index]
    scene=name(ints(sections[3]+16)[0])
    rows=[]
    for section,tag,width,kind in ((3,4,64,"node"),(97,13,28,"material")):
        nodes=children(sections[section])
        require(0<len(nodes)<=64 and len(set(nodes))==len(nodes),"map node count")
        for node in nodes:
            require(ints(node,2)==(tag,width),"map node")
            for ref in children(node):
                require(ints(ref)[0] in ((91,76,77) if tag==4 else (108,)),"map link")
                children(ref)
            label=name(ints(node+12)[0])
            fields=scene if tag==4 else name(ints(node+20)[0])
            rows.append(dict(key=str(len(rows)),kind=kind,text=label,fields=fields,offset=node))
    return rows


def _diffuse(data,order,ints,children,section,names,images,effects):
    """Look up the diffuse channel of each material's own effect.

    An ISM2 effect can encode a constant RGB(A) instead of a texture, or
    multiple samplers in one channel. Other channels include normal maps.
    """
    colours={}
    samplers={}
    for node in children(section):
        if ints(node)[0]!=99:continue
        slots=effects.get(ints(node+12)[0],())
        if not slots:continue
        for channel in children(node):
            if ints(channel)[0]!=101:continue
            for param in children(channel):
                tag,kind,count,_=ints(param,4)
                if tag&65535!=3:continue
                if kind&65535==1 and count in (3,4):
                    ints(param+16,count)
                    rgba=unpack_from(order+f"{count}f",data,param+16)
                    if all(0<=v<=1 for v in rgba):
                        for slot in slots:colours[slot]=tuple(round(v*255) for v in rgba)
                if kind&65535!=2 or not (4<=count<=64 and count%4==0):continue
                leaves=[]
                for key in ints(param+16,count)[::4]:
                    if key>=len(names):continue
                    leaf=images.get(names[key].removesuffix("-sampler"))
                    if leaf and "/" not in leaf and "\\" not in leaf:leaves.append(leaf)
                if leaves:
                    for slot in slots:samplers[slot]=leaves
    return colours,samplers


def _mirrored_patch(xyz,normals,uv,groups,bad):
    """Repair only a unique reflected UV twin with a matched one-ring.

    All comparisons use the unmodified buffers. Never propagate a repair
    through adjacent missing positions. Ambiguous UV islands are skipped.
    """
    flip=np.array([-1.,1.,1.])
    repairs=[]
    def neighbours(faces,i):
        return np.unique(faces[(faces==i).any(axis=1)])
    for i in np.flatnonzero(bad):
        twins=np.flatnonzero(~bad & (uv==uv[i]).all(axis=1))
        if len(twins)!=1:continue
        j=twins[0]
        finite=np.isfinite(xyz[i]).all()
        if finite and np.max(np.abs(xyz[i]-xyz[j]*flip))>1.e-6:continue
        for _,faces in groups:
            left=neighbours(faces,i)
            if not (4<=len(left)<=256):continue
            right=neighbours(faces,j)
            if not (4<=len(right)<=256):continue
            matched=[]
            for a in left:
                if a==i or not np.isfinite(xyz[a]).all():continue
                same=(uv[right]==uv[a]).all(axis=1)
                if (same & (np.abs(xyz[right]-xyz[a]*flip)<=1.e-6).all(axis=1)).any():
                    matched.append(tuple(xyz[a]))
            if len(set(matched))<(3 if finite else 4):continue
            repairs.append((i,j,finite))
            break
    for i,j,finite in repairs:
        if not finite:xyz[i]=xyz[j]*flip
        if not np.isfinite(normals[i]).all():normals[i]=normals[j]*flip
        bad[i]=False
    return len(repairs)


def rigid(data,*,ps3=False,collision=False,bind_pose=False,equipment=False,preview=False,vii=False):
    order='>' if ps3 else '<'
    ints,children,sections=_layout(data,ps3)
    if equipment and 50 in sections:
        # A Re;Birth prop may have its own rig. Validate that rig, then use
        # its rest geometry. The character clip drives the grip, not the prop rig.
        from rebirth_ism import parse
        require(not ps3 and not collision,"equipment layout")
        return parse(data,equipment=True,vii=vii)
    # A standalone mesh can use its group name directly, with no scene bindings.
    preview=preview and bind_pose and not (ps3 or collision or equipment)
    standalone=preview and ints(20)[0]==4 and sections.keys()=={11,33,97,98}
    require((standalone or {3,11,33}<=sections.keys()) and (bind_pose or 50 not in sections),"static layout")
    if standalone:
        for tag,p in sections.items():
            require(ints(p,2)==(tag,12) and children(p),"standalone section")
    names=[]
    for p in children(sections[33]):
        z=data.find(b"\0",p,p+1024)
        require(z>=p,"name")
        names.append(data[p:z].decode("cp932","replace"))
    materials={}
    for node in (() if standalone else children(sections[3])):
        for ref in children(node):
            if ints(ref)[0] in (76,77):
                for link in children(ref):
                    key,material=ints(link+12,2)
                    materials[key]=names[material].lower().removesuffix("_c")
    # Link the material surface to its source image, including anonymous Maya materials.
    maps={}
    surfaces={}
    colours,samplers={},{}
    if 46 in sections and 97 in sections:
        images={}
        effects={}
        for node in children(sections[46]):
            tag,key,_,_,file=ints(node,5)
            if tag==45 and key<len(names) and file<len(names):
                images[names[key]]=names[file].lower()
        for node in children(sections[97]):
            if ints(node)[0]!=13:continue
            material=names[ints(node+12)[0]].lower().removesuffix("_c")
            effects.setdefault(ints(node+20)[0],[]).append(material)
            for params in children(node):
                if ints(params)[0]!=108:continue
                for field in children(params):
                    if ints(field)[0]!=106:continue
                    name=names[ints(field+12)[0]].removesuffix("-surface")
                    path=images.get(name,"")
                    if path and "/" not in path and "\\" not in path:
                        surfaces.setdefault(material,[]).append(path)
                    if re.search(r"_c(?:_[0-9]+)?\.dds$",path) and "/" not in path and "\\" not in path:
                        maps.setdefault(material,path[:-4]+".tid")
        if 98 in sections and not collision:
            colours,samplers=_diffuse(data,order,ints,children,sections[98],names,images,effects)
    arrays=[]
    batches={}
    start=0
    skipped=0
    recovered=0
    total=0
    for obj in children(sections[11]):
        streams=children(obj)
        geom=streams[0]
        tag,_,_,_,n,stride=ints(geom,6)
        total+=n
        # A VII map section stores 644,178 vertices in one stream. The
        # aggregate cap still bounds the actual allocation across all objects.
        require(tag==89 and 1<=n and total<=2000000 and 24<=stride<=128,"static mesh")
        attrs={ints(p)[0]:ints(p,6) for p in children(geom)}
        def field(index,dtype,size):
            _,width,fmt,step,offset,base=attrs[index]
            require(width>=size and (fmt&65535)==(12 if dtype=="<f4" else 18) and
                    step==stride and offset+size*np.dtype(dtype).itemsize<=stride and
                    base+n*stride<=len(data),"vertex layout")
            return np.ndarray((n,size),dtype=order+dtype[1:],buffer=data,offset=base+offset,
                              strides=(stride,np.dtype(dtype).itemsize)).astype(float)
        xyz=field(0,"<f4",3)
        normals=field(2,"<f2",3)
        if collision:uv=np.zeros((n,2))
        elif ps3:
            require(ints(streams[1])[0]==89 and ints(streams[1]+16)[0]==n,"PS3 UV stream")
            field_uv=children(streams[1])[0]
            key,size,fmt,step,offset,base=ints(field_uv,6)
            require((key,size,fmt,offset)==(8,2,18,0) and step in (0,4) and base+4*n<=len(data),"PS3 UV")
            uv=np.frombuffer(data,">f2",2*n,base).reshape(n,2).astype(float)
        else:uv=np.column_stack([field(i,"<f2",4)[:,3] for i in (2,14)]) if 14 in attrs else np.zeros((n,2))
        groups=[]
        for group in streams[1:]:
            if ints(group)[0]!=70:continue
            key=ints(group+12)[0]
            idx=children(group)[0]
            tag,width,amount,fmt=ints(idx,4)
            require(tag==69 and width==20 and fmt in (5,7,65541,65543) and 0<amount<=3000000 and amount%3==0,"triangles")
            faces=np.frombuffer(data,order+("u4" if fmt in (7,65543) else "u2"),amount,idx+width).reshape(-1,3)
            require(faces.max()<n,"vertex")
            groups.append((key,faces))
        remap=None
        if preview and 50 in sections and (np.isnan(xyz).any() or np.isnan(normals).any()):
            # Some character files contain a few NaN triples. Only the read-only
            # viewer may omit their triangles. Never substitute invented positions.
            for v in (xyz,normals):
                require((np.isfinite(v).all(axis=1)|np.isnan(v).all(axis=1)).all(),"coordinates")
            bad=np.isnan(xyz[:,0])|np.isnan(normals[:,0])
            require(0<bad.sum()<=min(32,n//100) and np.isfinite(uv).all()
                    and np.nanmax(abs(xyz))<100000,"coordinates")
            recovered+=_mirrored_patch(xyz,normals,uv,groups,bad)
            if bad.any():
                remap=np.cumsum(~bad,dtype=np.int32)-1
                remap[bad]=-1
                xyz,normals,uv=(v[~bad] for v in (xyz,normals,uv))
        require(all(np.isfinite(v).all() for v in (xyz,normals,uv)) and abs(xyz).max()<100000,"coordinates")
        arrays.append((xyz,normals,uv))
        for key,faces in groups:
            if remap is not None:
                faces=remap[faces]
                valid=(faces>=0).all(axis=1)
                skipped+=int((~valid).sum())
                require(valid.any(),"no valid triangles")
                faces=faces[valid]
            require(key in materials or key<len(names),"material index")
            label=materials[key] if key in materials else names[key].lower()
            batches.setdefault(label,[]).append(faces.astype("<i4")+start)
        start+=len(xyz)
    require(bool(batches),"no faces")
    result=dict(zip(("vertices","normals","uv"),map(np.concatenate,zip(*arrays)) ),
                parts={name:np.concatenate(f) for name,f in batches.items()},names=names,maps=maps,surfaces=surfaces)
    if skipped:result["skippedTriangles"]=skipped
    if recovered:result["recoveredVertices"]=recovered
    if colours:result["diffuseColours"]=colours
    if samplers:result["diffuseSamplers"]=samplers
    return result


def attach(view,images,part,textures,kind,socket=None,*,rigid_part=False,driver=None):
    # The source provides local-space coordinates at the head and the hand.
    socket=socket or ("head" if kind=="accessory" else "R_hand")
    if socket not in view["bones"]:
        socket={"R_hand":"hand_R","L_hand":"hand_L","L_elbow":"L_arm_02","R_elbow":"R_arm_02"}.get(socket,socket)
    bone=view["bones"].index(socket)
    matrix=view["rest"][bone]
    if driver is not None:
        # A grip stored in world space fixes the placement. Its matching
        # hand supplies motion on the destination rig.
        bone=view["bones"].index(driver)
    points=part["vertices"]@matrix[:3,:3].T+matrix[:3,3]
    normals=part["normals"]@matrix[:3,:3].T
    count=len(points)
    base=len(view["vertices"])
    if "rest" in part or rigid_part:
        view.setdefault("rigidAttachments",[]).append((base,base+count,bone))
    ids=np.zeros((count,4),dtype=view["joints"].dtype)
    weights=np.zeros((count,4))
    ids[:,0]=bone
    weights[:,0]=1
    for k,data in (("vertices",points),("normals",normals),("uv",part["uv"]),("joints",ids),("weights",weights)):
        view[k]=np.concatenate([view[k],data])
    for i,(name,faces) in enumerate(part["parts"].items()):
        label=f"donor_{kind}_{i}"
        tex=textures.get(name+"_c")
        if tex is None and len(textures)==1:tex=next(iter(textures.values()))
        require(tex is not None,kind+" · "+name)
        images[label+"_c"]=tex
        view["parts"][label]=faces+base


def equip(source,profile,form,view,images,*,preview=False):
    from megadimension import tid,colors
    from rebirth_tid import texture
    def load(path):
        entry=source.choose(path,form.get("meshArchive"))
        data=source.read(entry)
        profile["sources"].append(source.provenance(entry,data))
        return data
    for kind,item in form["attachments"].items():
        prefix=item["textureRoot"]
        if source.game==4:
            palette=load(prefix)
            textures={k.lower():v for k,v in colors(palette).items()}
        else:
            decode=tid if source.game==5 else texture
            textures={k[len(prefix):-4]:decode(load(k)) for k in source.entries
                      if k.startswith(prefix) and k.endswith("_c.tid")}
            if preview:
                for key,img in textures.items():img.info["sourceTid"]=prefix+key+".tid"
        for j,entry in enumerate(item.get("parts",[item])):
            part=rigid(load(entry["mesh"]),bind_pose=preview,
                       equipment=not preview and kind in ("weapon","accessory"),vii=source.game==4)
            if source.game==4 and not textures:
                # VII uses acce_c1.dds for a handful of accessories. Require
                # a matching member in the selected palette's own CL3.
                from donor_ism_materials import _members
                paths=_members(palette)
                for slot in part["parts"]:
                    leaves=part.get("surfaces",{}).get(slot,[])
                    require(len(leaves)==1 and re.fullmatch(r"[a-z0-9_]+_c[0-9]+\.dds",leaves[0]),
                            "VII accessory reference")
                    name=leaves[0][:-4]+".tid"
                    require(name in paths,"VII accessory palette")
                    textures[slot+"_c"]=tid(bytes(paths[name]))
            socket=entry.get("socket")
            attach(view,images,part,textures,kind if not j else kind+"_"+str(j),socket,
                   rigid_part=len(item.get("parts",[]))>1)

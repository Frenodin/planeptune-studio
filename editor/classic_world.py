"""Static location readers for tmd0, MDL and PSSG, independent of character rigs."""
import io
import re
from donor_world import Image,np,check
from action_u import directory,dds,words


def png(image,*,limit=1024):
    image.thumbnail((limit,limit),Image.Resampling.LANCZOS)
    buf=io.BytesIO()
    image.save(buf,"PNG")
    return buf.getvalue()


def cell(s,path):
    return [],{},dict(app=s.app,source=path,missing=[],skipped=[])


def normals(p,faces):
    a,b,c=p[faces].transpose(1,0,2)
    result=np.zeros_like(p)
    v=np.cross(b-a,c-a)
    for column in faces.T:np.add.at(result,column,v)
    return result/np.maximum(np.linalg.norm(result,axis=1,keepdims=True),1e-10)


def cat(s,path):
    objects,images,meta=cell(s,path)
    b=s.read(path)
    entries={(k,i):b[p:p+n] for k,i,p,n in directory(io.BytesIO(b),len(b))}
    for (kind,i),raw in entries.items():
        if kind!=0:continue
        check(raw[:4]==b"tmd0" and len(raw)>=172,"tmd0")
        cmd,count=words(raw,48,2)
        mat,materials,idx,draws,tri,triangles,vertices,start=words(raw,72,8)
        check(0<vertices<=65536 and 0<triangles<=2000000 and start+vertices*20<=len(raw)
              and 0<count<65536 and 0<draws<=4096,"CAT geometry")
        pts=np.frombuffer(raw,"<u2",3*triangles,tri).reshape(-1,3)
        check(pts.max()<vertices,"CAT index")
        data=np.frombuffer(raw,"u1",vertices*20,start).reshape(-1,20)
        p=data[:,:12].copy().view("<f4").astype(float)*.01
        uv=data[:,16:].copy().view("<i2")/1024.
        uv[:,1]+=1
        parts={}
        textures={}
        current=None
        for word in np.frombuffer(raw,"<u2",count,cmd).tolist():
            op,slot=divmod(word,4096)
            if op==2:
                check(slot<materials,"CAT material")
                current=words(raw,mat+200*slot+8)[0]
            elif op==3:
                check(slot<draws and slot not in parts and current is not None,"CAT draw")
                num,first=words(raw,idx+slot*8,2)
                num&=65535
                check(num and first+num<=triangles,"CAT draw range")
                parts[slot]=pts[first:first+num]
                label=path+f"/texture#{i}/{current}"
                if label not in images:images[label]=png(dds(entries[1,i],current))
                textures[slot]=label
        check(len(parts)==draws,"CAT parts")
        objects.append((path+f"/{i}",dict(vertices=p,normals=normals(p,pts),uv=uv,parts=parts),textures))
    return objects,images,meta


def battle(s,path,selection=None):
    from noire_mesh import entries
    from noire_mdl import tables,color_index,member
    from noire import directory as pck
    objects,images,meta=cell(s,path)
    b=s.read(path)
    _,name,start,n,packed=member(b,path,selection) if selection is not None else next(pck(io.BytesIO(b),len(b)))
    check(not packed and name.endswith(".mdl"),"MDL")
    t=tables(b[start:start+n])
    check("Material" in t,"MDL · nodes only")
    meshes=list(entries(t["Mesh"],4096))
    textures=list(entries(t["Texture"],1024)) if words(t["Texture"],12)[0] else []
    draws=words(t["DrawList"],12)[0]
    check(0<draws<=4096 and 16+116*draws==len(t["DrawList"]),"DrawList")
    for j in range(draws):
        node,index,material,group=words(t["DrawList"],16+116*j,4)
        check(material<words(t["Material"],12)[0] and node<words(t["Node"],12)[0],"MDL material")
        tid=color_index(t,material)
        label=f"{path}/texture#{tid}" if tid is not None else f"{path}/material#{material}"
        if tid is None and label not in images:
            images[label]=None
            meta["missing"].append(label)
        elif label not in images:
            tex=textures[tid]
            fmt,size,w,h=words(tex,76,4)
            check(fmt>>28 in (1,2) and 0<w<=4096 and 0<h<=4096 and len(tex)==92+size,"MDL texture")
            codec=1 if fmt>>28==1 else 3
            length=w*h//(2 if codec==1 else 1)
            check(size>=length,"MDL size")
            images[label]=png(Image.frombytes("RGBA",(w,h),tex[92:92+length],"bcn",codec))
        check(index<len(meshes),"MDL mesh index")
        m=meshes[index]
        flags,n,c=words(m,0,3)
        check(flags in (0,1,4,8,9,16,17,18,20,24,25,49) and 0<n<=65536 and 0<c<=2000000 and c%3==0,"MDL mesh")
        end=(28+36*n+2*c+3)&~3
        # Extra streams follow the indices, so the first vertex buffer keeps its 36-byte stride.
        extra=8+20*n if flags&4 else 8+32*n if flags&8 or flags==18 else 0
        check(end+extra==len(m),"MDL mesh size")
        vertices=np.frombuffer(m,"<f4",9*n,20).reshape(-1,9)
        faces=np.frombuffer(m,"<u2",c,28+36*n).reshape(-1,3)
        check(faces.max()<n,"MDL triangles")
        p=vertices[:,:3].astype(float)
        matrix=np.frombuffer(t["Node"],"<f4",16,152+node*196).reshape(4,4).T
        check(np.allclose(matrix[3],[0,0,0,1]),"MDL transform")
        transform=np.linalg.inv(matrix)
        if flags not in (4,20):p=p@transform[:3,:3].T+transform[:3,3]
        view=dict(vertices=p,normals=normals(p,faces),uv=vertices[:,7:9],parts={"main":faces},mdlFlags=flags)
        objects.append((path+f"/{j}",view,{"main":label}))
    return objects,images,meta


def ps_texture(node):
    from ps3_mesh import texture
    _,a,_,kids=node
    w,h,fmt=a["width"],a["height"],a["texelFormat"]
    if fmt not in ("dxt1","dxt5","dxt3"):return texture(node)
    raw=kids[0][3][0][2]
    n=w*h//(2 if fmt=="dxt1" else 1)
    check(0<w<=4096 and 0<h<=4096 and len(raw)>=n,"PSSG texture")
    return Image.frombytes("RGBA",(w,h),raw[:n],"bcn",{"dxt1":1,"dxt3":2,"dxt5":3}[fmt])


def pssg(s,prefix,files,texture,collision=False,archive="object",*,preview=False):
    from ps3_mesh import tree
    objects,images,meta=cell(s,prefix)
    for key in files:
        a=tree(s.read(archive,key))
        sources={v[1]["id"]:v for v in a["RENDERDATASOURCE"]}
        blocks={v[1]["id"]:v for v in a["DATABLOCK"]}
        fallback={v[1]["id"]:v for v in a["TEXTURE"]}
        shaders={v[1]["id"]:next((r[1]["texture"][1:] for r in v[3] if "texture" in r[1]),None) for v in a["SHADERINSTANCE"]}
        def visit(node,parent):
            tag,info,_,kids=node
            matrix=parent
            for child in kids:
                if child[0]=="TRANSFORM":matrix=parent@np.frombuffer(child[2],">f4").reshape(4,4).T
            if tag=="RENDERSTREAMINSTANCE":
                if collision and info["shader"]=="#collision_exit":return
                label=shaders[info["shader"][1:]]
                if label not in images:
                    if label in texture or label in fallback:
                        node=texture.get(label) or fallback[label]
                        if preview and (not node[3] or not node[3][0][3]):
                            images[label]=None
                            meta["missing"].append(label)
                        else:images[label]=png(ps_texture(node))
                    else:images[label]=None;meta["missing"].append(label)
                indices,*streams=sources[info["indices"][1:]][3]
                values={}
                for stream in streams:
                    _,block,_,(desc,raw)=blocks[stream[1]["dataBlock"][1:]]
                    field=desc[1]
                    kind=field["renderType"]
                    if kind not in ("Vertex","Normal","ST") or kind in values:continue
                    fmt,width={"half2":(">f2",2),"float3":(">f4",3),"float2":(">f4",2)}[field["dataType"]]
                    values[kind]=np.frombuffer(raw[2],fmt).reshape(block["elementCount"],width).astype(float)
                p=values["Vertex"]
                p=p@matrix[:3,:3].T+matrix[:3,3]
                attr=indices[1]
                f=np.frombuffer(indices[3][0][2],{"uchar":"u1","ushort":">u2","uint":">u4"}[attr["format"]])
                check(attr["primitive"]=="triangles" and len(f)==attr["count"] and f.max()<len(p),"PSSG indices")
                f=f.reshape(-1,3)
                if preview and "ST" not in values:
                    values["ST"]=np.zeros((len(p),2))
                    label=None
                    images[label]=None
                view=dict(vertices=p,normals=normals(p,f),uv=np.zeros((len(p),2)) if collision else values["ST"],parts={"main":f})
                objects.append((key+"/"+info["id"],view,{"main":label}))
                return
            for child in kids:visit(child,matrix)
        for node in a["ROOTNODE"]:visit(node,np.eye(4))
    return objects,images,meta


def ninja(s,path):
    from ninja_mesh import draw_groups
    objects,images,meta=cell(s,path)
    b=s.read(path)
    w=words(b,0,52)
    n=w[39]
    check(b[:4]==b"tmd0" and w[2]==0x2050000 and w[10]==160 and
          0<n<=2000000 and 0<w[35]<=3000000 and w[23]<w[24]<=len(b),"static TMD2")
    stride=(w[24]-w[23])//n&~3
    extra_uv=w[1]>>16 in (0x11b7,0x19b7)
    check((stride==40 if extra_uv else stride in (36,44,52)) and w[24]-w[23]-stride*n<16,"TMD2 vertex layout")
    raw=np.frombuffer(b,"u1",n*stride,w[23]).reshape(n,stride)
    pos=raw[:,:12].copy().view("<f4").astype(float)
    uv=raw[:,24:32] if extra_uv else raw[:,28:36] if w[1]&0x80000 else raw[:,20:28]
    uv=uv.copy().view("<f4").astype(float)
    parts=draw_groups(b,w,n)
    from ninja_textures import read_images
    decoded=read_images(s,path,parts)
    names={}
    for i in parts:
        name=path+"#"+str(i)
        images[name]=decoded.get(i)
        names[i]=name
    objects.append((path,dict(vertices=pos,normals=raw[:,12:15]/127.5-1,uv=uv,parts=parts),names))
    return objects,images,meta


def cells(s,asset):
    if s.game==10:
        match=re.fullmatch(r"mdl/tmd/bg(\d+)_(\d+)\.tmd2",asset)
        check(match,"TMD2 selection")
        code,selected=match.groups()
        files={}
        for path in sorted((s.root/"mdl/tmd").glob(f"bg{code}_*.tmd2")):
            found=re.fullmatch(fr"bg{code}_(\d+)\.tmd2",path.name)
            if found:files[found[1]]="mdl/tmd/"+path.name
        return code,selected,((i,ninja(s,p)) for i,p in files.items())
    if s.game==14:
        from ps3_mesh import tree
        m=re.fullmatch(r"3D/Dungeon/(\d{4})/(\d{4})/(?:Model\d+|Collision)\.PSSG(?:#\d+)?",asset)
        check(m,"PSSG selection")
        code,selected=m.groups()
        prefix=f"3D/Dungeon/{code}/"
        paths=sorted(k for k in s.table("object") if k.startswith(prefix))
        tex=next(k for k in paths if re.fullmatch("Tex[0-9]+.PSSG",k[len(prefix):]))
        textures={v[1]["id"]:v for v in tree(s.read("object",tex))["TEXTURE"]}
        groups={}
        for path in paths:
            match=re.fullmatch(r"(\d{4})/Model\d+\.PSSG",path[len(prefix):])
            if match:groups.setdefault(match[1],[]).append(path)
        def collect_ps3(i,files):
            from world_collision import collider
            objects,images,meta=pssg(s,prefix+i,files,textures)
            ref=prefix+i+"/Collision.PSSG"
            if ref in paths:
                try:
                    solids=pssg(s,prefix+i,[ref],{},True)[0]
                    meta["_colliders"]={"ground":[collider(v["vertices"],v["parts"]["main"]) for _,v,_ in solids]}
                except (ValueError,KeyError,IndexError) as error:meta["collisionErrors"]=[[ref,str(error)]]
            return objects,images,meta
        return code,selected,((i,collect_ps3(i,files)) for i,files in groups.items())
    if s.game==11:
        m=re.fullmatch(r"(Model/Map/Battle/btmap(\d+)\.pck)/[^/]+\.mdl#0",asset)
        check(m,"MDL selection")
        return m[2],"001",[("001",battle(s,m[1]))]
    m=re.fullmatch(r"bg/bg(\d+)_(\d+)\.cat/data#\d+",asset)
    check(m,"CAT selection")
    code,selected=m.groups()
    sections={}
    for path in sorted((s.root/"bg").glob(f"bg{code}_*.cat")):
        found=re.fullmatch(fr"bg{code}_(\d+)\.cat",path.name)
        if found:sections[found[1]]="bg/"+path.name
    return code,selected,((i,cat(s,p)) for i,p in sections.items())

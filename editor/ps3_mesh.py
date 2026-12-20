"""PS3 PSSG and big-endian ISM2 · geometry, skin and color maps for Neptune."""
from collections import defaultdict
import struct
import numpy as np
from PIL import Image
from ps3_disc import check,be,tid,TEX,ORIGINAL
from rebirth_ism import parse
from rebirth_rig import convert, MAP

LEAVES=set("""MODIFIERNETWORKINSTANCEUNIQUEMODIFIERINPUT DATABLOCKDATA INDEXSOURCEDATA SHADERINPUT
TRANSFORM BOUNDINGBOX INVERSEBINDMATRIX KEYS ANIMATIONCHANNELDATABLOCK TEXTUREIMAGEBLOCKDATA
SHADERPROGRAMCODEBLOCK CONSTANTCHANNEL RENDERINTERFACEBOUND BINARYDATA""".split())


def tree(b,*,locations=None):
    check(b[:4]==b"PSSG" and be(b,4)+8==len(b),"PSSG")
    q=8
    def number():
        nonlocal q
        v=be(b,q)
        q+=4
        return v
    def string():
        nonlocal q
        n=number()
        check(0<n<=512 and q+n<=len(b),"PSSG tag")
        q+=n
        return b[q-n:q].decode("ascii")
    attrs={}
    nodes={}
    count,types=number(),number()
    check(count<=4096 and 0<types<=256,"PSSG schema")
    for _ in range(types):
        i=number()
        nodes[i]=string()
        n=number()
        check(n<=count,"attributes")
        for _ in range(n):
            key=number()
            attrs[key]=string()
    results=defaultdict(list)
    budget=200000
    def read(pos,end,depth):
        nonlocal budget
        budget-=1
        check(depth<96 and budget>=0 and pos+12<=end,"node")
        code,length,width=struct.unpack_from(">III",b,pos)
        tag=nodes[code]
        stop=pos+8+length
        pos+=12
        until=pos+width
        check(until<=stop<=end,"PSSG bounds")
        values={}
        value_at=None
        while pos<until:
            check(pos+8<=until,"attribute")
            k,n=struct.unpack_from(">II",b,pos)
            pos+=8
            check(pos+n<=until and n<=65536,"attribute size")
            raw=b[pos:pos+n]
            if locations is not None and attrs[k]=="value":value_at=pos
            if n==4:value=int.from_bytes(raw,"big")
            elif n>4 and be(raw,0)==n-4:value=raw[4:].decode("ascii","replace")
            else:value=raw
            values[attrs[k]]=value
            pos+=n
        data=b""
        children=[]
        if tag in LEAVES:data=b[pos:stop]
        else:
            while pos<stop:
                item,pos=read(pos,stop,depth+1)
                children.append(item)
        node=(tag,values,data,children)
        if locations is not None:
            if tag=="ANIMATIONCHANNELDATABLOCK":locations[id(node)]=pos+12
            elif tag=="CONSTANTCHANNEL" and value_at is not None:locations[id(node)]=value_at
        results[tag].append(node)
        return node,stop
    root,end=read(q,len(b),0)
    check(root[0]=="PSSGDATABASE" and end==len(b),"PSSG root")
    return results


def texture(node):
    _,a,_,kids=node
    w,h,fmt=a["width"],a["height"],a["texelFormat"]
    check(0<w<=4096 and 0<h<=4096 and w%4==h%4==0 and len(kids)==1,"texture")
    raw=kids[0][3][0][2]
    check(len(raw)==kids[0][1]["size"],"image block")
    if fmt in ("u8x4","ui8x4"):
        check(len(raw)==w*h*4,"BGRA")
        return Image.frombytes("RGBA",(w,h),raw,"raw","BGRA")
    check(fmt in ("dxt1","dxt5") and len(raw)==w*h//(2 if fmt=="dxt1" else 1),fmt)
    return Image.frombytes("RGBA",(w,h),raw,"bcn",1 if fmt=="dxt1" else 3)


def atlas(b,cells=None):
    block,=[v for v in tree(b)["TEXTURE"] if v[1]["id"]=="TEX3"]
    pic=texture(block).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    check(pic.size==(512,256),"battle atlas")
    # The slanted portraits overlap in X. Clip each cell along its diagonal.
    y,x=np.ogrid[:64,:88]
    result={}
    for slot,(row,k) in (cells or {"normal":(0,0),"hdd":(0,1)}).items():
        a=np.array(pic.crop((64*k,64*row,64*k+88,64*row+64)))
        a[:,:,3][(x+y*.5<32)|(x+y*.5>=96)]=0
        result[slot]=Image.fromarray(a)
    return result


def pssg(model,tex,*,preview=False):
    a=tree(model)
    textures={v[1]["id"]:v for v in tree(tex)["TEXTURE"]}
    shaders={v[1]["id"]:v[3][0][1]["texture"][1:] for v in a["SHADERINSTANCE"]}
    blocks={v[1]["id"]:v for v in a["DATABLOCK"]}
    sources={v[1]["id"]:v for v in a["RENDERDATASOURCE"]}
    skeleton,=a["SKELETON"]
    skin,=a["SKINNODE"]
    bones=[v[1]["joint"][1:] for v in a["SKINJOINT"]]
    check(0<len(bones)==len(set(bones))==skin[1]["jointCount"]==skeleton[1]["matrixCount"]<=256
          and skin[1]["skeleton"]=="#"+skeleton[1]["id"],"skin")
    rest=np.linalg.inv(np.stack([np.frombuffer(v[2],">f4").reshape(4,4).T
                                 for v in skeleton[3] if v[0]=="INVERSEBINDMATRIX"]).astype(float))
    check(len(rest)==len(bones) and np.allclose(np.linalg.det(rest),1,atol=.002),"bind matrices")
    parents={v[1]["id"]:p[1]["id"] for p in a["JOINTNODE"] for v in p[3] if v[0]=="JOINTNODE"}
    # Some PSSG joints are unweighted. Preserve their hierarchy without shifting skin indices.
    for child in bones:
        p=parents.get(child)
        if p is not None and p not in bones:
            check(len(bones)<256,"joint limit")
            rest=np.concatenate([rest,rest[bones.index(child)][None]])
            bones.append(p)
    links=[bones.index(parents[n]) if n in parents else -1 for n in bones]
    if not preview:
        check(links.count(-1)==1 and "root" in bones and links[bones.index("root")]==-1,"root")
    bones=["head" if n in ("head1","head2") else n for n in bones]
    images={}
    parts={}
    arrays=[]
    base=0
    for _,desc,_,_ in a["MODIFIERNETWORKINSTANCE"]:
        name=shaders[desc["shader"][1:]]
        if not preview:
            check(name not in parts and name in ("f_eye","f_mouse","f_body01","f_body02","logo_c"),name)
            images[name+"_c"]=texture(textures[name])
        else:
            # Static preview needs geometry and texture IDs, not a playable rig.
            from classic_world import ps_texture
            texture_id=name
            if name in parts:name=name+"_"+str(len(parts))
            node=textures.get(texture_id)
            if node and node[3] and node[3][0][3]:
                images[name+"_c"]=ps_texture(node)
        indices,*streams=sources[desc["indices"][1:]][3]
        data={}
        for stream in streams:
            _,info,_,(desc,raw)=blocks[stream[1]["dataBlock"][1:]]
            field=desc[1]
            kind=field["renderType"]
            fmt,width={"half2":(">f2",2),"float3":(">f4",3),"float4":(">f4",4),"uchar4":("u1",4)}[field["dataType"]]
            n=info["elementCount"]
            check(0<n<=65536 and field["offset"]==0 and field["stride"]==width*np.dtype(fmt).itemsize
                  and len(raw[2])==info["size"]==n*field["stride"],kind)
            data[kind]=np.frombuffer(raw[2],fmt).reshape(n,width)
        xyz,norm,uv,joints,weights=[data[k] for k in ("SkinnableVertex","SkinnableNormal","ST","SkinIndices","SkinWeights")]
        check(all(len(x)==len(xyz) for x in data.values()) and np.isfinite(xyz).all() and np.isfinite(uv).all()
              and np.isfinite(norm).all() and joints.max()<skin[1]["jointCount"] and weights.min()>=0 and
              np.allclose(weights.sum(1),1,atol=.001),"streams")
        attr=indices[1]
        f=np.frombuffer(indices[3][0][2],{"uchar":"u1","ushort":">u2"}[attr["format"]])
        check(attr["primitive"]=="triangles" and 0<len(f)==attr["count"] and len(f)%3==0 and f.max()<len(xyz),"indices")
        parts[name]=f.reshape(-1,3).astype("<i4")+base
        arrays.append((xyz,norm,uv,joints,weights))
        base+=len(xyz)
    mesh=dict(zip(("vertices","normals","uv","joints","weights"),map(np.concatenate,zip(*arrays))))
    if preview:
        return dict(vertices=mesh["vertices"],normals=mesh["normals"],uv=mesh["uv"],parts=parts),images
    mesh.update(parts=parts,bones=bones,parents=links,rest=rest)
    return mesh,images


def mk2_name(name):
    return name.replace("_pinky_","_pinkey_").replace("_elbow_01","_elbow").replace("_foot_02","_toe")


def geometry(source,form):
    before=set(source.sources)
    if source.game==14:
        tex=form["tex"] if "tex" in form else TEX[ORIGINAL.index(form["mesh"])]
        mesh,images=pssg(source.read("obj_chara",form["mesh"]),source.read("obj_chara",tex))
    else:
        mesh=parse(source.read("game",form["mesh"]),ps3=source.game)
        images={}
        prefix=form["mesh"].rsplit("/",1)[0]+f"/TEXTURE/{form.get('textureSet',1):03}/"
        for name,faces in mesh["parts"].items():
            file={"book":"Book_Tex","item_model":"item_c"}.get(name,name+"_c")
            if prefix+file+".tid" not in source.table("game"):file=name
            images[name+"_c"]=tid(source.read("game",prefix+file+".tid"))
            # Victory normal uses the next U tile for hair and face.
            uv=mesh["uv"]
            ids=np.unique(faces)
            if uv[ids,0].min()>=1:uv[ids,0]-=1
    mesh["vertices"]=mesh["vertices"].astype(float)
    mesh["uv"]=mesh["uv"].astype(float)
    if source.game!=16:
        if source.game==15:
            mesh["mk2Bones"]=mesh["bones"]
        mesh["bones"]=[mk2_name(n) for n in mesh["bones"]]
        # mk2 uses two unit systems. Candidate meshes (001..016, 091..094)
        # already have metre-scale coordinates. Apply the same unit to bind poses.
        height=float(np.ptp(mesh["vertices"][:,1]))
        factor=(100 if source.game==15 and height<.1 else 1)*.71
        if source.game==15:check(.5<height*factor<4,"mk2 units")
        mesh["motionScale"]=factor
        mesh["vertices"]*=factor
        mesh["rest"][:,:3,3]*=factor
    check(len(set(mesh["bones"]))==len(mesh["bones"]),"PS3 remap")
    form.update(entries=[source.sources[k]["index"] for k in source.sources if k not in before],
                vertices=len(mesh["vertices"]),triangles=sum(len(f) for f in mesh["parts"].values()),
                sourceBones=mesh["bones"],materials=list(mesh["parts"]),textures={k:list(v.size) for k,v in images.items()})
    if "signedWeightVertices" in mesh:
        form["signedWeightVertices"]=mesh["signedWeightVertices"]
    return mesh,images


def bind(view,target,form):
    view["armOnly"]=True
    return convert(view,target)

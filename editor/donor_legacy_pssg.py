"""PS3 PSSG: follow render-stream and shader references in the original CPK."""
import re
import numpy as np
from PIL import Image
from classic_world import normals,png
from donor_legacy_model import check,link
from ps3_mesh import tree


def alternate(path):
    return path.lower() in ("3d/unit/0024/model", "3d/unit/0410/model.pssg.gz")


def payload(source, arc, path):
    raw=source.read(arc,path)
    if path.lower().endswith(".pssg.gz"):
        from zlib import decompressobj
        decoder=decompressobj(31)
        raw=decoder.decompress(raw,(96<<20)+1)
        check(decoder.eof and not decoder.unused_data and len(raw)<=96<<20,"Gzip PSSG length")
    check(raw[:4]==b"PSSG","PSSG signature")
    return raw


def _asset(source,archive,name):
    arc,=(k for k,p in source.archives.items() if p.name==archive)
    key=name.rsplit("#",1)[0]
    check(key.lower().endswith(".pssg") or alternate(key),"PSSG path")
    return arc,key,tree(payload(source,arc,key))


def image(source,archive,name,index,slot,level,info):
    from donor_legacy_image import pssg
    nodes=_asset(source,archive,name)[2]["TEXTURE"]
    check(0<=slot<len(nodes),"PSSG texture index")
    return pssg(nodes[slot],level,info)


def _paths(table,key):
    """Look in the local set and the shared stage library, never the game cwd."""
    lookup={p.lower():p for p in table}
    base=key.lower()
    folder=base.rsplit("/",1)[0]+"/"
    roots=[folder]
    if "/weapon/" in base:
        model=re.search(r"/model(\d+)\.pssg$",base)
        if model:roots.insert(0,folder+f"{int(model[1]):04}_b/")
        # A weapon pair can use both 0001_B and 0001_D.
        pair=re.search(r"/w_(\d{4}_d)/model02\.pssg$",base)
        if pair:roots.insert(1,folder+pair[1]+"/")
    zone=re.match(r"3d/dungeon/\d{4}/",base)
    if zone:
        # Model001-003 are byte-identical vertex and index streams in the
        # 0401 / 0402 rooms. Model01-03 use the local library in each zone.
        if re.fullmatch(r"3d/dungeon/0401/\d{4}/model00[123]\.pssg",base):
            roots.append("3d/dungeon/0402/")
        if base.endswith("/newmodel01.pssg"):
            roots.append("3d/dungeon/0600/")  # flo_c and sco_c are unique here
        roots.append(zone[0])
        if zone[0]=="3d/dungeon/0300/":
            roots.append(zone[0]+"0002/")  # older rooms still use floor2, floor3
    for root in dict.fromkeys(roots):
        for leaf in ("tex.pssg","tex001.pssg"):
            path=lookup.get(root+leaf)
            if path and path!=key:yield path


def _textures(source,arc,key,model,cache=None):
    table=source.table(arc)
    archive=source.archives[arc].name
    def read(path,group):
        row,index,*_=table[path]
        for j,node in enumerate(group):
            ident=node[1]["id"]
            if not any(k[0]=="TEXTUREIMAGEBLOCK" and k[3] for k in node[3]):continue
            ref=link(14,archive,path+"#"+str(row),index,j,original=ident)
            yield ident.lower(),(ref,node)
    # 16x16 placeholders in a mesh frequently have full versions in Tex*.PSSG.
    result={}
    for path in _paths(table,key):
        key_tex=("library",arc,path)
        if cache is not None and key_tex in cache:library=cache[key_tex]
        else:
            library=tree(source.read(arc,path))["TEXTURE"]
            if cache is not None:cache[key_tex]=library
        for ident,item in read(path,library):
            result.setdefault(ident,item)
    for ident,item in read(key,model["TEXTURE"]):
        if (re.search(r"_[cbs]1$",ident) and ident[:-1] in result and item[1][1]["width"]==16):
            # Collada duplicate suffix shared by the colour and bump inputs.
            result.setdefault(ident,result[ident[:-1]])
        result.setdefault(ident,item)
    return result


def _walk(node,matrix):
    tag,info,_,kids=node
    for child in kids:
        if child[0]=="TRANSFORM":
            check(len(child[2])==64,"PSSG transform")
            matrix=matrix@np.frombuffer(child[2],">f4").reshape(4,4).T
    if tag in ("RENDERSTREAMINSTANCE","MODIFIERNETWORKINSTANCE"):
        yield tag,info,matrix
    else:
        for child in kids:yield from _walk(child,matrix)


def _indices(item):
    check(item[0]=="RENDERINDEXSOURCE","PSSG indices")
    attr=item[1]
    dtype={"uchar":"u1","ushort":">u2","uint":">u4"}[attr["format"]]
    buf,=(n[2] for n in item[3] if n[0]=="INDEXSOURCEDATA")
    values=np.frombuffer(buf,dtype)
    check(attr["primitive"]=="triangles" and 0<len(values)==attr["count"]<=9000000
          and len(values)%3==0,"PSSG triangle count")
    return values.reshape(-1,3)


def _geometry(blocks,source,matrix,skinned):
    """Static instances carry the scene transform, skins already use bind space."""
    index,*streams=source[3]
    values={}
    types={"Vertex":"positions","SkinnableVertex":"positions","ST":"uv"}
    for stream in streams:
        block=blocks[stream[1]["dataBlock"][1:]]
        attr=block[1]
        fields=[c[1] for c in block[3] if c[0]=="DATABLOCKSTREAM"]
        raw,=(c[2] for c in block[3] if c[0]=="DATABLOCKDATA")
        field=fields[stream[1].get("subStream",0)]
        target=types.get(field["renderType"])
        if not target or target in values:continue
        dtype,width={"float3":(">f4",3),"half2":(">f2",2),"float2":(">f4",2)}[field["dataType"]]
        step,base,n=field["stride"],field["offset"],attr["elementCount"]
        check(0<n<=2_000_000 and 0<=base and base+width*np.dtype(dtype).itemsize<=step and
              len(raw)==attr["size"]==n*step,"PSSG stream")
        values[target]=np.ndarray((n,width),dtype,raw,base,(step,np.dtype(dtype).itemsize)).astype(float)
    check("positions" in values,"PSSG indices only")
    p=values["positions"]
    if not skinned:p=p@matrix[:3,:3].T+matrix[:3,3]
    f=_indices(index)
    check(f.max()<len(p),"PSSG vertex index")
    uv=values.get("uv")
    if uv is None:uv=np.zeros((len(p),2))
    return dict(vertices=p,normals=normals(p,f),uv=uv,parts={"main":f})


def _colour(shader):
    # Collision draws are real geometry with no texture sampler. Their labels
    # retain the source shader ID even where the original misspells collision.
    for marker,rgb in (("exit",(126,179,255)),("roof",(190,133,222)),("item",(220,186,98)),
                       ("wall",(238,155,66))):
        if marker in shader.lower():return rgb
    return (60,201,170)


def _constants(model):
    """Untextured Lambert materials may store diffuse on the group only."""
    groups={n[1]["id"]:n for n in model["SHADERGROUP"]}
    for _,meta,_,local in model["SHADERINSTANCE"]:
        group=groups.get(meta.get("shaderGroup","").removeprefix("#"))
        if not group:continue
        definitions=[v[1].get("name") for v in group[3] if v[0]=="SHADERINPUTDEFINITION"]
        if "diffuse" not in definitions:continue
        target=definitions.index("diffuse")
        for tag,attr,data,_ in local+group[3]:
            if (tag=="SHADERINPUT" and attr.get("parameterID")==target and attr.get("type")=="constant"
                and attr.get("format") in ("float3","float4") and len(data) in (12,16)):
                raw=np.frombuffer(data,">f4",3)
                if np.isfinite(raw).all():
                    yield meta["id"],tuple(int(x) for x in np.rint(raw.clip(0,1)*255))
                break


def scene(source,archive,name,index,render,*,asset=None,world=False,cache=None):
    from donor_legacy_image import pssg
    from donor_model import pack
    arc,key,model=asset if asset is not None else _asset(source,archive,name)
    shaders={n[1]["id"]:[v[1]["texture"].removeprefix("#") for v in n[3] if "texture"in v[1]]
             for n in model["SHADERINSTANCE"]}
    blocks={n[1]["id"]:n for n in model["DATABLOCK"]}
    streams={n[1]["id"]:n for n in model["RENDERDATASOURCE"]}
    check(blocks and streams,"PSSG indices only")
    collision=key.lower().endswith("/collision.pssg")
    colours=dict(_constants(model))
    textures={} if collision else _textures(source,arc,key,model,cache)
    objects,images,slots,references=[],{},[],[]
    for root in model["ROOTNODE"]:
        for tag,desc,matrix in _walk(root,np.eye(4)):
            stream=streams[desc["indices"].removeprefix("#")]
            shader=desc["shader"].removeprefix("#")
            names=shaders.get(shader,[])
            if not names and not collision and "lambert" not in shader.lower():
                # A non-parameterised Phong weapon ships a single colour map.
                local=[n[1]["id"] for n in model["TEXTURE"] if n[1]["id"].lower().endswith("_c")]
                if len(local)==1:names=local
            refs=[]
            for tex in dict.fromkeys(names):
                entry=textures.get(tex.lower())
                if entry:
                    ref=dict(entry[0],role="reference" if refs else "colour",sampler=tex)
                    if entry[1][1]["width"]<=16 and entry[1][1]["height"]<=16:
                        ref["embeddedPreview"]=True
                    refs.append(ref)
            count=len(_indices(stream[3][0]))
            slots.append(dict(name=shader,triangles=count,images=[ref["path"] for ref in refs]))
            if not render:continue
            label=shader
            if refs:
                label=refs[0]["path"]
                if label not in images:
                    refkey=("png",arc,label)
                    if cache is not None and refkey in cache:images[label]=cache[refkey]
                    else:
                        images[label]=png(pssg(textures[refs[0]["original"].lower()][1]))
                        if cache is not None:cache[refkey]=images[label]
            elif not names and shader in colours and not collision:
                if label not in images:images[label]=png(Image.new("RGB",(2,2),colours[shader]))
            elif collision:
                if label not in images:images[label]=png(Image.new("RGB",(2,2),_colour(shader)))
            view=_geometry(blocks,stream,matrix,tag=="MODIFIERNETWORKINSTANCE")
            objects.append((desc["id"],view,{"main":label}))
            references.append((shader,refs))
    if not render:return slots
    if world:return objects,images
    result=pack(objects,images)
    for mesh,(shader,refs) in zip(result["meshes"],references):
        mesh["parts"][0].update(sourcePart=shader,sourceMaps=refs)
    return result


def data_rows(source,archive,name,index):
    """Expose the actual shader, texture and stream links, including index-only files."""
    arc,path,model=_asset(source,archive,name)
    serial=0
    def row(kind,title,fields):
        nonlocal serial
        serial+=1
        return dict(key=str(serial-1),kind=kind,text=str(title),fields=str(fields),offset=0)
    yield row("PSSG",path," · ".join(f"{k} × {len(v)}" for k,v in model.items() if v))
    for j,node in enumerate(model["TEXTURE"]):
        a=node[1]
        n=sum(len(d[2]) for c in node[3] for d in c[3] if d[0]=="TEXTUREIMAGEBLOCKDATA")
        yield row("TEXTURE",a["id"],f"{a['width']} × {a['height']} · {a['texelFormat']} · {n} B · {name}@texture/{j}.dds")
    colours=dict(_constants(model))
    for node in model["SHADERINSTANCE"]:
        inputs=[f"{n[1].get('parameterID','')}  {n[1]['texture']}" for n in node[3] if "texture" in n[1]]
        if node[1]["id"] in colours:inputs.append(f"diffuse RGB {colours[node[1]['id']]}")
        yield row("SHADERINSTANCE",node[1]["id"],"\n".join(inputs) or node[1].get("shaderGroup",""))
    for node in model["DATABLOCK"]:
        a=node[1]
        tags=[f"{v[1]['renderType']} · {v[1]['dataType']} · {v[1]['stride']} B"
              for v in node[3] if v[0]=="DATABLOCKSTREAM"]
        yield row("DATABLOCK",a["id"],f"{a['elementCount']} × "+" / ".join(tags))
    for node in model["RENDERDATASOURCE"]:
        indices,*channels=node[3]
        f=_indices(indices)
        labels=" · ".join(v[1]["dataBlock"] for v in channels)
        yield row("RENDERDATASOURCE",node[1]["id"],f"{len(f)} △ · {len(channels)} streams · {labels}")
        if not channels:
            for start in range(0,len(f),32):
                data="\n".join("  ".join(map(str,line)) for line in f[start:start+32])
                yield row("INDEXSOURCEDATA",start,data)
    for typ in ("RENDERSTREAMINSTANCE","MODIFIERNETWORKINSTANCE"):
        for node in model[typ]:
            a=node[1]
            yield row(typ,a["id"],f"{a['indices']}  {a['shader']}")

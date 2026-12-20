"""Import static map sections as standalone, self-contained glTF 2.0 binary scenes."""
from pathlib import Path
import io
import json
import re
import struct
import sys
import hashlib
from rebirth import Install
from donor_static import rigid
from rebirth_tid import texture,Image,np
from megadimension import tid


def check(ok,key):
    if not ok:raise ValueError("GLB · "+key)


def console_texture(data):
    check(len(data)>=128 and data[:3]==b"TID","TID")
    w,h=struct.unpack_from(">II",data,68)
    check(0<w<=4096 and 0<h<=4096 and struct.unpack_from(">II",data,88)==(len(data)-128,128),"TID bounds")
    code={b"1TXD":1,b"3TXD":2,b"5TXD":3}.get(data[100:104])
    if not code:
        from ps3_disc import tid as ps3_image
        return ps3_image(data)
    n=((w+3)//4)*((h+3)//4)*(8 if code==1 else 16)
    check(n<=len(data)-128,"TID block size")
    return Image.frombytes("RGBA",(w,h),data[128:128+n],"bcn",code)


class DiscMap:
    def __init__(self,source):
        self.game,self.app=source.game,source.app
        self.arc="GAME2" if source.game==17 else "game"
        self.entries={k.lower():k for k in source.table(self.arc) if k.startswith("MODEL/DUNGEON/MAP/")}
        self.source=source
    def load(self,name):
        return self.source.read(self.arc,self.entries[name])


def _section_files(source, targets):
    """Keep the original section order even when a damaged member needs isolation."""
    if isinstance(source,DiscMap):
        sizes=[source.source.table(source.arc)[source.entries[k]][-1] for k in targets]
    else:
        rows=[next((r for r in source.entries[k] if not r.dlc),source.entries[k][0]) for k in targets]
        sizes=[r.size for r in rows]
    pos=0
    while pos<len(targets):
        end=pos+1
        total=sizes[pos]
        while end<len(targets) and total+sizes[end]<=32<<20:
            total+=sizes[end]
            end+=1
        batch=None
        if end>pos+1:
            try:
                if isinstance(source,DiscMap):
                    keys=[source.entries[k] for k in targets[pos:end]]
                    batch=list(source.source.read_many(source.arc,keys))
                else:
                    batch=list(source.read_many(rows[pos:end]))
            except (OSError,ValueError):
                # Retry individually to attribute the error to the correct section.
                pass
        for i in range(pos,end):
            yield targets[i],None if batch is None else batch[i-pos][1]
        pos=end


def collect(source,path,collision=False):
    match=re.fullmatch(r"(model/(?:dungeon/)?map/\d{4}/)(\d{3}/)(?:model\d+|col_ground|col_camera)\.ism2",path.lower())
    check(match,"map path")
    prefix=match[1]+match[2]
    targets=sorted(k for k in source.entries if k.startswith(prefix+"model") and k.endswith(".ism2"))
    check(0<len(targets)<=128,"section count")
    textures="model/map/texture/" if source.game==4 else "model/dungeon/map/texture/" if source.game in (15,16) else match[1]+"texture/"
    def load(path):
        if isinstance(source,DiscMap):return source.load(path)
        rows=source.entries[path]
        entry=next((r for r in rows if not r.dlc),rows[0])
        return source.read(entry)
    skipped=[]
    images={}
    missing=[]
    objects=[]
    vertices=0
    for target,data in _section_files(source,targets):
        try:v=rigid(load(target) if data is None else data,ps3=source.game in (15,16))
        except (ValueError,KeyError,IndexError,struct.error) as error:
            skipped.append([target,str(error)])
            continue
        vertices+=len(v["vertices"])
        check(vertices<=2000000,"vertex limit")
        candidates=[k.lower()[:-4]+".tid" for k in v.pop("names") if "/" not in k and k.lower().endswith("_c.dds")]
        index={}
        for name,faces in v["parts"].items():
            stem=name.removeprefix("mat_")
            suffix=v["maps"].get(name,stem+"_c.tid")
            if suffix not in candidates:
                base=stem.rstrip("_0123456789")
                choices=[k for k in candidates if k.startswith(base) and len(base)>=4]
                if choices:suffix=choices[0]
                elif len(candidates)==1:suffix=candidates[0]
            key=textures+suffix
            if key not in images:
                check(len(images)<256,"material limit")
                try:
                    if key not in source.entries:raise ValueError("TID")
                    payload=load(key)
                    try:im=console_texture(payload) if isinstance(source,DiscMap) else (tid if source.game in (4,5) else texture)(payload)
                    except ValueError:im=(texture if source.game in (4,5) else tid)(payload)
                    im.thumbnail((1024,1024),Image.Resampling.LANCZOS)
                    buf=io.BytesIO()
                    im.save(buf,"PNG")
                    images[key]=buf.getvalue()
                except (KeyError,ValueError,struct.error):
                    images[key]=None
                    missing.append(key)
            index[name]=key
        objects.append((target,v,index))
    check(objects,"no geometry")
    meta=dict(source=prefix,app=source.app,skipped=skipped,missing=missing)
    if collision:
        from world_collision import ism_layers
        meta["_colliders"],meta["collisionErrors"]=ism_layers(source,prefix,load)
    return objects,images,meta


def overview(objects):
    """Keep the original map intact. An opaque sky sphere hides the orbit view."""
    sky = re.compile(r"(?:^|[_. /-])sky(?:box|dome|map)?(?:\d|[_. /-]|$)", re.I)
    visible = [obj for obj in objects if not obj[2] or
               not all(sky.search(key) or sky.search(Path(value).name) for key,value in obj[2].items())]
    return visible or objects


def encode(objects,images,extras):
    doc=dict(asset=dict(version="2.0",generator="Planeptune Studio"),scene=0,scenes=[dict(nodes=[])],
             nodes=[],meshes=[],accessors=[],bufferViews=[],materials=[],images=[],textures=[],extras=extras)
    stream=bytearray()
    def view(data):
        i=len(doc["bufferViews"])
        doc["bufferViews"].append(dict(buffer=0,byteOffset=len(stream),byteLength=len(data)))
        stream.extend(data)
        stream.extend(bytes(-len(stream)%4))
        check(len(stream)<256<<20,"scene size")
        return i
    def add(a,t,dim):
        i=len(doc["accessors"])
        a=np.asarray(a,dtype="<u4" if t==5125 else "<f4").reshape(-1,dim)
        doc["accessors"].append(dict(bufferView=view(a.tobytes()),componentType=t,
            count=len(a),type={1:"SCALAR",2:"VEC2",3:"VEC3",4:"VEC4"}[dim],min=a.min(0).tolist(),max=a.max(0).tolist()))
        return i
    slots={}
    for path,b in images.items():
        slots[path]=len(doc["materials"])
        pbr=dict(metallicFactor=0,roughnessFactor=1)
        if b:
            j=len(doc["images"])
            doc["images"].append(dict(bufferView=view(b),mimeType="image/png"))
            doc["textures"].append(dict(source=j))
            pbr["baseColorTexture"]=dict(index=j)
        else:pbr["baseColorFactor"]=[.42,.5,.57,1]
        doc["materials"].append(dict(name=path,pbrMetallicRoughness=pbr,doubleSided=True,alphaMode="MASK",alphaCutoff=.25))
    for name,obj,materials in objects:
        i=len(doc["nodes"])
        doc["scenes"][0]["nodes"].append(i)
        doc["nodes"].append(dict(mesh=i,name=Path(name).stem))
        n=obj["normals"].copy()
        lengths=np.linalg.norm(n,axis=1)
        n[lengths<.001]=[0,1,0]
        n/=np.linalg.norm(n,axis=1)[:,None]
        attrs=dict(POSITION=add(obj["vertices"],5126,3),NORMAL=add(n,5126,3),TEXCOORD_0=add(obj["uv"],5126,2))
        primitives=[dict(attributes=attrs,indices=add(f,5125,1),material=slots[materials[k]]) for k,f in obj["parts"].items()]
        doc["meshes"].append(dict(name=name,primitives=primitives))
        if "instances" in obj:
            doc["meshes"][-1]["extras"]=dict(instances=add(obj["instances"],5126,4))
    if not doc["images"]:del doc["images"],doc["textures"]
    doc["buffers"]=[dict(byteLength=len(stream))]
    header=json.dumps(doc,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode()
    header+=b" "*(-len(header)%4)
    return struct.pack("<4sIII4s",b"glTF",2,28+len(header)+len(stream),len(header),b"JSON")+header+struct.pack("<I4s",len(stream),b"BIN\0")+stream


def open_scene(data,external=None):
    import base64
    check(28<=len(data)<=260<<20 and struct.unpack_from("<4sII",data)==(b"glTF",2,len(data)),"header")
    length,tag=struct.unpack_from("<I4s",data,12)
    start=28+length
    check(tag==b"JSON" and 0<length<=4<<20 and start<len(data) and
          struct.unpack_from("<I4s",data,start-8)==(len(data)-start,b"BIN\0"),"chunks")
    d=json.loads(data[20:start-8])
    check(d["asset"]==dict(version="2.0",generator="Planeptune Studio"),"Planeptune Studio")
    budget=128<<20
    def block(i):
        nonlocal budget
        check(type(i) is int and 0<=i<len(d["bufferViews"]),"bufferView")
        v=d["bufferViews"][i]
        offset=v["byteOffset"]+start
        n=v["byteLength"]
        budget-=n
        check(budget>=0 and start<=offset and 0<n<=len(data)-offset,"buffer")
        return data[offset:offset+n]
    def array(i,dim):
        check(type(i) is int and 0<=i<len(d["accessors"]),"accessor index")
        a=d["accessors"][i]
        b=block(a["bufferView"])
        check(a["componentType"]==(5125 if dim==1 else 5126) and len(b)==a["count"]*4*dim,"accessor")
        if dim>1:check(np.isfinite(np.frombuffer(b,"<f4")).all(),"invalid vector")
        return base64.b64encode(b).decode(),a["count"]
    textures={}
    for i,m in enumerate(d["materials"]):
        tex=m["pbrMetallicRoughness"].get("baseColorTexture")
        if tex or (external and m["name"] in external):
            if tex:png=block(d["images"][tex["index"]]["bufferView"])
            else:
                png=external[m["name"]]
                budget-=len(png)
                check(budget>=0,"texture budget")
            with Image.open(io.BytesIO(png)) as image:
                check(image.format=="PNG" and max(image.size)<=1024,"texture")
                image.verify()
        else:
            buf=io.BytesIO()
            Image.new("RGB",(4,4),(148,168,182)).save(buf,"PNG")
            png=buf.getvalue()
        textures[str(i)]=base64.b64encode(png).decode()
    meshes=[]
    check(d["meshes"] and d["scene"]==0 and d["scenes"]==[dict(nodes=list(range(len(d["meshes"]))))] and
          len(d["nodes"])==len(d["meshes"]) and all(v["mesh"]==i for i,v in enumerate(d["nodes"])),"scene graph")
    copies=0
    for mesh in d["meshes"]:
        p=mesh["primitives"]
        attrs=p[0]["attributes"]
        xyz,n=array(attrs["POSITION"],3)
        normal,m=array(attrs["NORMAL"],3)
        uv,t=array(attrs["TEXCOORD_0"],2)
        check(n==m==t,"vertex count")
        parts=[]
        for primitive in p:
            b,num=array(primitive["indices"],1)
            key=str(primitive["material"])
            check(num%3==0 and key in textures and primitive["attributes"]==attrs and
                  np.frombuffer(base64.b64decode(b),"<u4").max()<n,"index")
            parts.append(dict(texture=key,indices=b))
        meshes.append(dict(positions=xyz,normals=normal,uv=uv,parts=parts))
        if "instances" in mesh.get("extras",{}):
            payload,count=array(mesh["extras"]["instances"],4)
            copies+=count//4
            check(0<count and count%4==0 and copies<=200000,"instances")
            meshes[-1]["instances"]=payload
    return dict(textures=textures,meshes=meshes)


def save(source,path,folder):
    objects,images,meta=collect(source,path)
    data=encode(objects,images,meta)
    scene=open_scene(data)
    check(len(scene["meshes"])==len(objects),"round trip")
    dest=Path(folder)
    dest.mkdir(parents=True,exist_ok=True)
    label=meta["source"].rstrip("/").replace("/","-")
    target=dest/(source.app+"-"+label+"-"+hashlib.sha256(data).hexdigest()[:16]+".glb")
    if target.exists():check(target.read_bytes()==data,"checksum")
    else:
        from editor import atomic
        atomic(target,data)
    return dict(path=str(target),objects=len(objects),materials=len(images),missing=len(meta["missing"]),
                skipped=len(meta["skipped"]),size=len(data),triangles=sum(len(f) for _,v,_ in objects for f in v["parts"].values()))


if __name__=="__main__":
    root,cli,asset,folder=sys.argv[1:]
    print(json.dumps(save(Install(cli,root),asset,folder)))

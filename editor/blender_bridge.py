"""Model exchange. Blender does format conversion, Studio validates and caches snapshots."""
import base64,hashlib,io,json,os,struct,subprocess,sys,tempfile
from pathlib import Path
from donor_world import Image,np,encode,open_scene,check
from stand import MOD

FORMATS={".glb",".gltf",".fbx",".blend"}

def executable():
    path=os.environ.get("PLANEPTUNE_BLENDER")
    candidates=[Path(path)] if path else [MOD/"Инструменты/Blender/blender-4.5.3-windows-x64/blender.exe",
        *sorted((Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Blender Foundation").glob("Blender */blender.exe"),reverse=True)]
    for p in candidates:
        if p.is_absolute() and p.name.lower()=="blender.exe" and p.is_file():return p
    raise FileNotFoundError("PLANEPTUNE_BLENDER → blender.exe")

def blender(source,mode,folder):
    source=Path(source).resolve(strict=True)
    check(source.suffix.lower() in FORMATS and source.is_file() and source.stat().st_size<=512<<20,"input")
    env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","BLENDER_"))}
    run=subprocess.run([executable(),"--background","--factory-startup","--disable-autoexec","--python-exit-code","1",
        "--python",Path(__file__).with_name("blender_job.py"),"--",source,mode,folder],env=env,cwd=folder,
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240,creationflags=subprocess.CREATE_NO_WINDOW)
    if run.returncode:
        lines=run.stdout.decode("utf8","replace").splitlines()
        if mode=="hero":
            from editor_text import tr
            for line in reversed(lines):
                if "ValueError: " not in line:continue
                reason=line.split("ValueError: ",1)[1]
                for en,ru in (
                    ("expected one Armature modifier with vertex groups","нужен один модификатор Armature с группами вершин"),
                    ("Use one shared armature","привяжите все части к одному скелету"),
                    ("Material slot is empty","заполните пустой слот материала"),
                    ("use Principled BSDF","подключите Principled BSDF к выходу материала"),
                    ("missing Base Color image or unsupported nodes","привяжите текстуру напрямую к Base Color"),
                    ("missing UV","нет UV-развёртки"),
                    ("No visible mesh","в сцене нет видимой модели"),
                    ("bake UV mapping first","запеките преобразование UV"),
                    ("Empty mesh or > 127 materials","нет вершин или больше 127 материалов"),
                    ("Expected 1–512 bones","поддерживается от 1 до 512 костей")):
                    reason=reason.replace(en,tr(ru,en))
                raise ValueError("Blender · "+reason[:500])
        raise ValueError("Blender · "+" ".join(lines[-8:])[-700:])
    return json.loads((folder/"report.json").read_bytes())

def png(raw,color=None):
    if raw is None:
        pixel=[int(round(max(0,min(1,float(x)))**(1/2.2)*255)) for x in color[:3]]+[int(max(0,min(1,color[3]))*255)]
        image=Image.new("RGBA",(4,4),tuple(pixel))
    else:
        with Image.open(io.BytesIO(raw)) as im:
            check(max(im.size)<=16384,"image size")
            im.thumbnail((1024,1024))
            image=im.convert("RGBA")
    b=io.BytesIO()
    image.save(b,"PNG")
    return b.getvalue()

def snapshot(folder,meta):
    images={}
    mats={}
    for i,c in enumerate(meta["colors"]):
        raw=png((folder/f"{i}.png").read_bytes() if c is None else None,c)
        key=hashlib.sha256(raw).hexdigest()+".png"
        images[key]=raw
        mats[i]=key
    meshes=[]
    for i,n in enumerate(meta["counts"]):
        v=np.fromfile(folder/f"{i}.mesh","<f4").reshape(n*3,8)
        m=np.fromfile(folder/f"{i}.mat","<i4").reshape(n)
        check(np.isfinite(v).all(),"vertices")
        indices=np.arange(n*3,dtype="<u4").reshape(n,3)
        parts={int(k):indices[m==k] for k in np.unique(m)}
        meshes.append((f"Mesh_{i}",dict(vertices=v[:,:3],normals=v[:,3:6],uv=v[:,6:8],parts=parts),mats))
    return encode(meshes,images,{})

def from_preview(scene):
    images={k:png(base64.b64decode(v)) for k,v in scene["textures"].items() if v}
    images["plain"]=png(None,[.6,.6,.6,1])
    objects=[]
    for i,mesh in enumerate(scene["meshes"]):
        check(not mesh.get("instances"),"select one object")
        def data(k,n):return np.frombuffer(base64.b64decode(mesh[k]),"<f4").reshape(-1,n)
        vertices=data("positions",3)
        parts={j:np.frombuffer(base64.b64decode(part["indices"]),"<u4").reshape(-1,3) for j,part in enumerate(mesh["parts"])}
        mats={j:p["texture"] if p.get("texture") in images else "plain" for j,p in enumerate(mesh["parts"])}
        if mesh.get("normals"):normals=data("normals",3)
        else:
            normals=np.zeros_like(vertices)
            for faces in parts.values():
                a,b,c=vertices[faces].transpose(1,0,2)
                n=np.cross(b-a,c-a)
                for col in faces.T:np.add.at(normals,col,n)
        obj=dict(vertices=vertices,normals=normals,uv=data("uv",2),parts=parts)
        objects.append((f"Part_{i}",obj,mats))
    return encode(objects,images,{})

def embed(blob):
    size=struct.unpack_from("<I",blob,12)[0]
    doc=json.loads(blob[20:20+size])
    b=doc["buffers"][0]
    b["uri"]="data:application/octet-stream;base64,"+base64.b64encode(blob[28+size:28+size+b["byteLength"]]).decode()
    return json.dumps(doc,separators=(",",":")).encode()

def convert(src,dest):
    dest=Path(dest).resolve()
    mode=dest.suffix.lower()
    check(mode in FORMATS,"format")
    check(not dest.exists(),"choose a new file")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder=Path(tmp)
        if isinstance(src,dict):
            data=from_preview(src)
            open_scene(data)
            if src.get("animation") and src.get("clip"):
                from blender_rig import attach
                data=attach(data,src,folder)
            src=folder/"preview.glb"
            src.write_bytes(data)
        meta=blender(src,"glb" if mode==".gltf" else mode[1:],folder)
        path=folder/("model"+mode)
        if mode==".gltf":path.write_bytes(embed((folder/"model.glb").read_bytes()))
        meta.update(name=dest.name,size=path.stat().st_size)
        check(meta["size"]>0,"empty output")
        path.rename(dest)
        return meta

def store(src,library):
    library=Path(library).resolve()
    library.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=library) as tmp:
        folder=Path(tmp)
        meta=blender(src,"snapshot",folder)
        payload=snapshot(folder,meta)
        check(len(payload)<=128<<20 and open_scene(payload)["meshes"],"snapshot")
        sha=hashlib.sha256(payload).hexdigest()
        record=dict(name="Blender · "+Path(src).stem[:100],sha=sha,cell="Blender",index=0,
                    triangles=meta["triangles"],size=len(payload),bones=meta["bones"],actions=meta["actions"])
        dest=library/(sha+".glb")
        if dest.exists():check(dest.read_bytes()==payload,"library checksum")
        else:
            (folder/"item").write_bytes(payload)
            (folder/"item").rename(dest)
        if not dest.with_suffix(".json").exists():
            (folder/"item").write_text(json.dumps(record,ensure_ascii=False),encoding="utf8")
            (folder/"item").rename(dest.with_suffix(".json"))
        return record

if __name__=="__main__":
    action,src,dest=sys.argv[1:]
    if action=="import":result=store(src,dest)
    elif action=="convert":result=convert(src,dest)
    elif action in ("preview","rig"):result=convert(json.loads(Path(src).read_text("utf-8-sig")),dest)
    else:raise ValueError(action)
    print(json.dumps(result))

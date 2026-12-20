"""A location is a set of independently positioned cells, with one texture pool."""
from pathlib import Path
import tempfile
import hashlib
import json
import re
import sys
import zipfile
import world_collision
import world_logic
import world_terrain

from donor_world import check,collect,encode,open_scene,DiscMap,np



def location(source,asset):
    if source.game==20:
        from super_rpg import cells
        return cells(source,asset)
    if source.game==21:
        from viir_world import cells
        return cells(source,asset)
    if source.game==13:
        from donor_ue_world import cells
        return cells(source,asset)
    if source.game==12:
        from virtual_world import cells
        return cells(source,asset)
    if source.game in (8,9,10):
        from donor_legacy_world import cells
        return cells(source,asset)
    if source.game in (11,14):
        from classic_world import cells
        return cells(source,asset)
    if source.game in (6,7,18,19):
        from unity_world import cells
        return cells(source,asset)
    match=re.fullmatch(r"(model/(?:dungeon/)?map/(\d{4})/)(\d{3})/(?:model\d+|col_ground|col_camera)\.ism2(?:#\d+)?",asset.lower())
    check(match,"map path")
    if source.game in (15,16,17):source=DiscMap(source)
    prefix,code,selected=match.groups()
    check(asset.split("#")[0].lower() in source.entries,"map selection")
    sections={}
    for path in sorted(source.entries):
        if path.startswith(prefix) and re.fullmatch(r"\d{3}/model\d+\.ism2",path[len(prefix):]):
            sections.setdefault(path[len(prefix):][:3],path)
    check(0<len(sections)<=128 and selected in sections,"map sections")
    return code,selected,((key,collect(source,path,collision=True)) for key,path in sections.items())


def put(z,path,data,compress=False):
    item=zipfile.ZipInfo(path)
    z.writestr(item,data,compress_type=zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED,compresslevel=3 if compress else None)


def bounds(v):
    xyz=v["vertices"]
    lo,hi=xyz.min(0),xyz.max(0)
    if "instances" not in v:return lo,hi
    mats=np.asarray(v["instances"]).reshape(-1,4,4)
    center=mats[:,:3,:3]@((hi+lo)/2)+mats[:,:3,3]
    extent=np.abs(mats[:,:3,:3])@((hi-lo)/2)
    return (center-extent).min(0),(center+extent).max(0)


def write_world(folder,game,app,code,selected,sections):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    check(re.fullmatch(r"[a-zA-Z0-9_-]+(?:[.][a-zA-Z0-9_-]+)*",str(app)) and re.fullmatch("[0-9]{1,6}",code),"world ID")
    manifest=dict(format=1,game=game,app=app,map=code,cells=[])
    pool=set()
    reused=0
    ids=set()
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path=Path(tmp)/"world"
        with zipfile.ZipFile(path,"w") as z:
            for key,(objects,images,meta) in sections:
                check(objects and re.fullmatch(r"\d{1,6}",key) and key not in ids and len(ids)<128,"cell")
                ids.add(key)
                meta=meta.copy()
                world_logic.write(z,put,key,meta)
                world_collision.write(z,put,key,objects,meta)
                refs={}
                for name,png in images.items():
                    if png is None:continue
                    sha=hashlib.sha256(png).hexdigest()
                    refs[name]=sha
                    if sha not in pool:
                        put(z,"images/"+sha+".png",png)
                        pool.add(sha)
                    else:reused+=len(png)
                raw=encode(objects,dict.fromkeys(images),meta)
                check(len(raw)+sum(len(b) for b in images.values() if b is not None)<=128<<20,"cell resources")
                verified=open_scene(raw,{k:v for k,v in images.items() if v is not None})
                check(len(verified["meshes"])==len(objects),"geometry")
                del verified
                digest=hashlib.sha256(raw).hexdigest()
                put(z,"cells/"+key+".glb",raw,True)
                boxes=[bounds(v) for _,v,_ in objects]
                lo=np.min([b[0] for b in boxes],axis=0)
                hi=np.max([b[1] for b in boxes],axis=0)
                manifest["cells"].append(dict(id=key,sha=digest,textures=refs,bounds=[lo.tolist(),hi.tolist()],
                    triangles=sum(len(f)*len(v.get("instances",[1])) for _,v,_ in objects for f in v["parts"].values()),
                    objects=sum(len(v.get("instances",[1])) for _,v,_ in objects),**meta))
        manifest.update(uniqueTextures=len(pool),reusedBytes=reused)
        with zipfile.ZipFile(path,"a") as z:
            put(z,"world.json",json.dumps(manifest,ensure_ascii=False,allow_nan=False,sort_keys=True).encode())
        result=describe(path)
        check(selected in result["cells"],"selected cell")
        with path.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
        dest=folder/f"{app}-map-{code}-{digest[:16]}.svsworld"
        if dest.exists():
            with dest.open("rb") as f:check(hashlib.file_digest(f,"sha256").hexdigest()==digest,"existing world changed")
        else:path.replace(dest)
        return dict(result,path=str(dest),selected=selected)


def manifest(z):
    entries=z.infolist()
    check(2<=len(entries)<=32769 and len(set(z.namelist()))==len(entries),"directory")
    check(z.getinfo("world.json").file_size<=8<<20,"world.json")
    doc=json.loads(z.read("world.json"))
    cells=doc["cells"]
    check(doc["format"]==1 and 0<len(cells)<=128 and len({c["id"] for c in cells})==len(cells),"cells")
    for c in cells:
        check(re.fullmatch(r"\d{1,6}",c["id"]) and len(c["textures"])<=512,"cell ID")
        check(z.getinfo("cells/"+c["id"]+".glb").file_size<=130<<20,"cell size")
    return doc


def describe(path):
    with zipfile.ZipFile(path) as z:doc=manifest(z)
    rows=doc["cells"]
    layers=[{k:v["mode"]+" "+str(v["triangles"]) for k,v in c.get("collision",{}).items()} for c in rows]
    import world_nav
    nav=[]
    for c in rows:
        try:
            file=world_nav.filename(path,c["id"])
            if not file.is_file():nav.append(None)
            else:nav.append(world_nav.load(file,c["id"],world_terrain.digest(c,world_terrain.load(path,c)))[0])
        except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile):
            nav.append({"side":"invalid"})
    return dict(logic=[dict(c["logic"],logicCount=c["logic"]["total"]) if "logic" in c else None for c in rows],nav=nav,ground=[r.get("ground","") for r in layers],camera=[r.get("camera","") for r in layers],
                titlesRu=[str(c.get("titleRu") or c["id"])[:160] for c in rows],
                titlesEn=[str(c.get("titleEn") or c["id"])[:160] for c in rows],
                cells=[c["id"] for c in rows],size=path.stat().st_size,triangles=sum(c["triangles"] for c in rows),
                skipped=sum(len(c["skipped"]) for c in rows),missing=sum(len(c["missing"]) for c in rows),
                reused=doc["reusedBytes"],objects=sum(c["objects"] for c in rows))


def read_cell(path,key,strokes=None):
    path=Path(path)
    key,_,layer=key.partition(":")
    with zipfile.ZipFile(path) as z:
        doc=manifest(z)
        row,=[r for r in doc["cells"] if r["id"]==key]
        if strokes is None:strokes=world_terrain.load(path,row)
        if layer=="nav":
            import world_nav
            return world_nav.preview(path,row)
        if layer:return world_collision.visual(world_terrain.collision(world_collision.read(z,row,layer),strokes),layer)
        budget=128<<20
        def read(name,digest):
            nonlocal budget
            budget-=z.getinfo(name).file_size
            check(budget>=0 and re.fullmatch("[a-f0-9]{64}",digest),"cell resources")
            data=z.read(name)
            check(hashlib.sha256(data).hexdigest()==digest,"SHA-256 "+name)
            return data
        glb=read("cells/"+key+".glb",row["sha"])
        images={k:read("images/"+sha+".png",sha) for k,sha in row["textures"].items()}
        result=world_terrain.scene(open_scene(glb,images),strokes)
        if row.get("interior") and "ceiling.png" in images:
            # The material slot is defined by the GLB, not sorted JSON keys.
            result["roofTexture"]=str(row["interior"]["roofSlot"])
        return result


def save(source,asset,folder):
    code,chosen,sections=location(source,asset)
    if source.game in (6,7,18,19):sections=world_logic.attach(source,code,sections)
    return write_world(folder,source.game,source.app,code,chosen,sections)


def room_shell(width,depth,plan,height,door):
    """Metre-grid footprint. Walls face the accessible floor. Winding of the roof is downward."""
    from classic_world import normals
    occupied=np.zeros((depth,width),bool)
    arch=np.zeros_like(occupied)
    def partition(mask):
        mask[:,mask.shape[1]//2]=True
        offset=(len(mask)-door)//2
        mask[offset:offset+door,mask.shape[1]//2]=False
    if plan=="pair":
        partition(occupied)
        arch[:,width//2]=~occupied[:,width//2]
    elif plan=="suite":
        # A central hall with one room on either side.
        for x in (width//3,width-1-width//3):
            occupied[:,x]=True
            start=(depth-door)//2
            occupied[start:start+door,x]=False
            arch[start:start+door,x]=True
    wall=[]
    def edge(a,b,y=0):
        ax,az=a[0]-width/2,a[1]-depth/2
        bx,bz=b[0]-width/2,b[1]-depth/2
        wall.extend([(ax,y,az),(bx,y,bz),(ax,height,az),(bx,height,bz)])
    mask=np.pad(occupied,1,constant_values=True)
    for dx,dz,a,b in [(0,-1,(0,0),(1,0)),(1,0,(1,0),(1,1)),(0,1,(1,1),(0,1)),(-1,0,(0,1),(0,0))]:
        for z,x in np.argwhere(~occupied & mask[1+dz:1+dz+depth,1+dx:1+dx+width]):
            edge((x+a[0],z+a[1]),(x+b[0],z+b[1]))
    def material(points,key):
        v=np.asarray(points,"<f4")
        f=(np.arange(0,len(v),4,dtype="<u4")[:,None]+[0,1,2,2,1,3]).astype("<u4").reshape(-1,3)
        uv=np.tile([[0,1],[1,1],[0,0],[1,0]],(len(v)//4,1)).astype("<f4")
        return key,dict(vertices=v,normals=normals(v,f),uv=uv,parts={key:f}),{key:key+".png"}
    roof=[(-width/2,height,-depth/2),(width/2,height,-depth/2),(-width/2,height,depth/2),(width/2,height,depth/2)]
    lintel=min(height-.25,2.4)
    for z,x in np.argwhere(arch):
        edge((x,z),(x,z+1),lintel)
        edge((x+1,z+1),(x+1,z),lintel)
        roof.extend([(x-width/2+u,lintel,z-depth/2+v) for u,v in ((0,0),(1,0),(0,1),(1,1))])
    return ~occupied.ravel(),[material(wall,"wall"),material(roof,"ceiling")]


def create(folder,code,width,depth,style,plan="open",height=4,door=2):
    """Start an independent editable, metre-spaced level. Never alias another project's layers."""
    import io
    import uuid
    from donor_world import Image
    check(re.fullmatch("[1-9][0-9]{0,5}",code),"map ID 1–999999")
    check(8<=width<=256 and 8<=depth<=256 and style in ("grid","grass","sand","tiles"),"map settings")
    check(plan in ("open","hall","pair","suite") and 3<=height<=12 and 1<=door<=min(6,depth-2),"interior settings")
    z,x=np.mgrid[0:depth+1,0:width+1].astype("<f4")
    xyz=np.column_stack(((x-width/2).ravel(),np.zeros(x.size,dtype="<f4"),(z-depth/2).ravel()))
    uv=np.column_stack((x.ravel(),z.ravel()))
    i=np.arange(x.size,dtype="<u4").reshape(x.shape)[:-1,:-1].ravel()
    j=i+width+1
    faces=np.vstack((np.column_stack((i,j,i+1)),np.column_stack((j,j+1,i+1))))
    if plan!="open":
        valid,shell=room_shell(width,depth,plan,height,door)
        faces=faces[np.tile(valid,2)]
    normals=np.zeros_like(xyz)
    normals[:,1]=1
    mesh=dict(vertices=xyz,uv=uv,normals=normals,parts={"surface":faces})
    color=dict(grid=[92,116,149],grass=[122,161,78],sand=[224,195,142],tiles=[188,181,173])[style]
    rng=np.random.default_rng(42)
    pixels=np.clip(color+rng.normal(0,{"grid":1,"tiles":3,"grass":15,"sand":7}[style],(128,128,1)),0,255).astype("u1")
    if style in ("grid","tiles"):
        pixels[:2,:]=pixels[:,:2]=[177,214,238] if style=="grid" else [112,106,98]
    png=io.BytesIO()
    Image.fromarray(pixels).save(png,format="PNG")
    key=style+".png"
    meta=dict(app="studio",source="studio/"+uuid.uuid4().hex,missing=[],skipped=[],width=width,depth=depth,style=style)
    # The surface texture "grass.png" is terrain, not a decorative grass mesh.
    meta["_colliders"]={"ground":[world_collision.collider(xyz,faces)]}
    models=[("Terrain",mesh,{"surface":key})]
    textures={key:png.getvalue()}
    if plan!="open":
        meta["interior"]=dict(plan=plan,height=height,door=door,roofSlot=2)
        for obj,tint in zip(shell,([189,204,224],[231,226,217])):
            name,geo,_=obj
            models.append(obj)
            meta["_colliders"]["ground"].append(world_collision.collider(geo["vertices"],geo["parts"][name]))
            tile=np.clip(tint+rng.normal(0,2,(128,128,1)),0,255).astype("u1")
            if name=="wall":
                tile[-18:]=[73,81,120]
                tile[-19:-18]=[242,202,128]
                tile[:5]=[104,117,146]
                tile[:,0]=[164,171,193]
            png=io.BytesIO()
            Image.fromarray(tile).save(png,format="PNG")
            textures[name+".png"]=png.getvalue()
    return write_world(folder,0,"studio",code,"001",[("001",(models,textures,meta))])


if __name__=="__main__":
    if sys.argv[1]=="--mechanisms":
        _,_,path,key,layout,source=sys.argv
        print(json.dumps(world_logic.inspect_mechanisms(path,key,int(layout),int(source)),ensure_ascii=False))
        sys.exit(0)
    if sys.argv[1]=="--new":
        _,folder,code,width,depth,style,*params=sys.argv[1:]
        check(len(params) in (0,3),"interior settings")
        result=create(folder,code,int(width),int(depth),style,*([params[0],int(params[1]),int(params[2])] if params else []))
    elif len(sys.argv)==2:
        result=describe(Path(sys.argv[1]))
    else:
        root,cli,game,asset,folder=sys.argv[1:]
        from rebirth_build import open_donor
        source=open_donor(dict(game=int(game),folder=root),Path(cli).parent)
        result=save(source,asset,folder)
    if len(sys.argv)!=2:
        from workspace import checkpoint_world
        checkpoint_world(result["path"])
    print(json.dumps(result))

"""Compile one world section into bounded, static Unity batches. Never package source archives."""
import base64
import hashlib
import io
import json
import math
from pathlib import Path
import struct
import sys
import zipfile

from stand import export_folder,PROJECTS
from editor import package,cli
from world_project import manifest,read_cell,check,np
from world_terrain import collision,load,array,file
from world_review import objects
import world_collision
import world_logic
import world_library
from catalog import sha


def layers(path,key):
    with zipfile.ZipFile(path) as z:
        doc=manifest(z)
        row,=[r for r in doc["cells"] if r["id"]==key]
        ops=load(path,row)
        if "ground" not in row.get("collision",{}) and doc.get("app")=="studio" and row.get("style")=="grass":
            # Compatibility with previously saved Studio grass maps.
            surface,=read_cell(path,key,[])["meshes"]
            faces=np.concatenate([array(p["indices"],3,"<u4") for p in surface["parts"]])
            ground=collision([world_collision.collider(array(surface["positions"],3),faces)],ops)
        else:ground=collision(world_collision.read(z,row,"ground"),ops)
        layouts=world_logic.read(z,row)
    data=path.with_suffix("."+key+".svsobjects.json")
    if data.exists():
        objects(data,sha(path),key)
        placed=json.loads(data.read_bytes())["entries"]
    else:placed=layouts[0]["entries"] if layouts else []
    return read_cell(path,key,ops),ground,placed


def geometry(scene,ground,placed,path,prop_ranges=None):
    textures={}
    chunks=io.BytesIO()
    batches=triangles=solids=0
    best=float("inf")
    spawn=None
    def add(vertices,faces,poses,material,uv=None):
        nonlocal batches,triangles,solids,spawn,best
        for offset in range(0,len(faces),21000):
            ids,f=np.unique(faces[offset:offset+21000].reshape(-1),return_inverse=True)
            f=f.astype("<i4").reshape(-1,3)
            for m in poses:
                batches+=1
                triangles+=len(f)
                check(batches<=16384 and triangles<=4000000 and chunks.tell()<=192<<20,"world runtime budget")
                v=np.asarray(vertices[ids]@m[:3,:3].T+m[:3,3],"<f4")
                check(np.isfinite(v).all() and np.abs(v).max()<100000,"position")
                chunks.write(struct.pack("<iii",material,len(v),len(f)*3))
                chunks.write(v.tobytes())
                if uv is not None:
                    chunks.write(np.asarray(uv[ids],"<f4").tobytes())
                else:
                    solids+=len(f)
                    a,b,c=v[f].transpose(1,0,2)
                    normal=np.cross(b-a,c-a)
                    valid=np.where(normal[:,1]>.7*np.linalg.norm(normal,axis=1))[0]
                    if len(valid):
                        points=((a+b+c)/3)[valid]
                        score=np.sum(points**2,axis=1)
                        j=int(score.argmin())
                        if score[j]<best:best=float(score[j]);spawn=points[j]
                chunks.write(f.tobytes())
    def render(scene,parent):
        for obj in scene["meshes"]:
            v=array(obj["positions"],3)
            uv=array(obj["uv"],2)
            mats=array(obj["instances"],16).reshape(-1,4,4) if "instances" in obj else np.eye(4)[None]
            for part in obj["parts"]:
                png=base64.b64decode(scene["textures"][part["texture"]])
                idx=textures.setdefault(png,len(textures))
                add(v,array(part["indices"],3,"<u4"),parent@mats,idx,uv)
    render(scene,np.eye(4))
    skipped=[]
    for p in placed:
        if p["kind"]!="prop":
            skipped.append(p["kind"])
            continue
        a=math.radians(p["yaw"])
        c,s=math.cos(a)*p["scale"],math.sin(a)*p["scale"]
        t=np.array([[c,0,s,p["x"]],[0,p["scale"],0,p["y"]],[-s,0,c,p["z"]],[0,0,0,1]])
        start=batches
        render(world_library.preview(path.parent/"Objects",p["prop"]),t)
        if prop_ranges is not None:prop_ranges[p["id"]]=[start,batches-start]
    for v,f,m in ground:add(v,f,m,-1)
    check(spawn is not None and 0<len(textures)<=512 and solids>0 and triangles>solids,"no walkable surface")
    out=io.BytesIO()
    out.write(struct.pack("<4s3fii",b"SVW1",*spawn,len(textures),batches))
    for png in textures:
        out.write(struct.pack("<i",len(png)))
        out.write(png)
    out.write(chunks.getbuffer())
    check(out.tell()<=224<<20,"world size")
    return out.getvalue(),dict(triangles=triangles-solids,collision=solids,size=out.tell(),batches=batches,
                                spawn=spawn.tolist(),excluded=len(skipped),excludedKinds=sorted(set(skipped)))


def navigation(path,key,placed,actors,ground):
    import world_nav as nav,world_terrain
    if not any(a["movement"] for a in actors):return b""
    saved=nav.filename(path,key)
    weights=None
    if saved.is_file():
        with zipfile.ZipFile(path) as z:
            row,=[r for r in manifest(z)["cells"] if r["id"]==key]
            meta,t,links=nav.load(saved,key,world_terrain.digest(row,load(path,row)))
            height,radius=meta.get("height",1.8),meta["radius"]
            if meta.get("paint",{}).get("areas"):weights=nav.weights_for(t,meta["paint"])
    else:
        height,radius=1.8,.32
        t,links=nav.build(ground,45,.35,radius,height=height)
    blocks=[o for o in placed if o.get("blocksPath")]
    data=io.BytesIO()
    data.write(struct.pack("<4i",1 if weights is None else 2,len(t),len(links),len(blocks)))
    data.write(t.astype("<f4",copy=False).tobytes())
    data.write(links.astype("<u4",copy=False).tobytes())
    if weights is not None:data.write(weights.tobytes())
    for o in blocks:
        idx=np.flatnonzero(nav.obstacle_mask(t,[o],height,radius,{o["id"]})).astype("<u4")
        data.write(struct.pack("<32sI",o["id"].encode("ascii"),len(idx)))
        data.write(idx.tobytes())
        check(data.tell()<=64<<20,"Navigation · 64 MiB")
    return data.getvalue()


def compile_section(path,key,game):
    path=Path(path).resolve(strict=True)
    check(path.suffix.lower()==".svsworld","world")
    def revision():
        return [sha(p) if p.is_file() else "" for p in (path,file(path,key),path.with_suffix("."+key+".svsobjects.json"),path.with_suffix("."+key+".svsnav"))]
    before=revision()
    scene,ground,placed=layers(path,key)
    from world_links import resolve
    routes=resolve(game,placed,ground)
    from world_actors import compile_actors
    actors,actor_data=compile_actors(game,placed,ground)
    nav_data=navigation(path,key,placed,actors,ground)
    included={v["id"] for v in actors}
    from world_events import compile_events
    ranges={}
    payload,result=geometry(scene,ground,[v for v in placed if v["kind"]=="prop"],path,ranges)
    route_ids={v["id"]:i for i,v in enumerate(v for v in placed if v.get("pass"))}
    events,event_data=compile_events(game,placed,ranges,route_ids)
    result["events"]=len(events)
    included.update(ranges,route_ids,events)
    skipped=[v["kind"] for v in placed if v["id"] not in included]
    result.update(excluded=len(skipped),excludedKinds=sorted(set(skipped)))
    result["enemies"]=sum(v["kind"]=="enemy" for v in actors)
    result["npcs"]=len(actors)-result["enemies"]
    result["unbound"]=sum(v["kind"] in ("npc","enemy") and not v["record"] for v in placed)
    links=struct.pack("<i",len(routes))+b"".join(struct.pack("<II6f",v["map"],v["point"],*v["source"],*v["arrival"]) for v in routes)
    result["portals"]=len(routes)
    check(before==revision(),"world changed")
    parts={"routes.svr":links,"section.svw":payload}
    if events:parts["events.json"]=event_data
    if actors:parts["actors.json"]=actor_data
    if nav_data:parts["nav.bin"]=nav_data
    return result,routes,parts


def build(path,key,bin_dir,game=None):
    return build_set([(path,key)],bin_dir,game)


def build_set(sources,bin_dir,game=None):
    check(1<=len(sources)<=32,"1–32 worlds")
    seen=set()
    exits=set()
    files={}
    size=0
    reports=[]
    for i,(path,key) in enumerate(sources):
        path=Path(path).resolve(strict=True)
        check((path,key) not in seen and key.isascii() and key.isdigit() and len(key)<=6,"Duplicate or invalid section")
        seen.add((path,key))
        report,routes,parts=compile_section(path,key,game)
        for link in routes:
            anchor=(link["map"],link["point"])
            check(anchor not in exits,"F6 · duplicate map / point "+str(anchor))
            exits.add(anchor)
        size+=sum(map(len,parts.values()))
        check(size<=480<<20,"480 MiB")
        folder="StudioWorld/"+("w%02d/"%i if len(sources)>1 else "")
        files.update({folder+k:v for k,v in parts.items()})
        reports.append(report)
    if len(reports)>1:files["StudioWorld/worlds.txt"]=str(len(reports)).encode("ascii")
    files["StudioWorld/StudioWorld.dll"]=(bin_dir/"Editor/StudioWorld.dll").read_bytes()
    stamp=hashlib.sha256()
    for name,payload in sorted(files.items()):
        stamp.update(name.encode("ascii")+b"\x00"+hashlib.sha256(payload).digest())
    target=export_folder(PROJECTS/"Worlds","Worlds")/stamp.hexdigest()[:16]
    target.mkdir(parents=True,exist_ok=True)
    archive=package(target,"local.svs.studio.world","1.5.2",[],files)
    cli(bin_dir,"verify",archive)
    result=reports[0].copy()
    if len(reports)>1:
        for name,val in list(result.items()):
            if type(val) is int:result[name]=sum(r[name] for r in reports)
        result["excludedKinds"]=sorted({k for r in reports for k in r["excludedKinds"]})
        result["sections"]=reports
    return dict(result,worlds=len(reports),path=str(archive))


if __name__=="__main__":
    if sys.argv[1]=="--preview-nav":
        path,key=Path(sys.argv[2]),sys.argv[3]
        blockers=json.load(sys.stdin)
        check(isinstance(blockers,list) and len(blockers)<=4096,"Obstacles")
        ground=[] if path.with_suffix("."+key+".svsnav").is_file() else layers(path,key)[1]
        sys.stdout.buffer.write(navigation(path,key,blockers,[dict(movement=1)],ground))
        sys.exit(0)
    if sys.argv[1]=="--set":
        selection=json.loads(Path(sys.argv[2]).read_text("utf-8-sig"))
        check(selection["format"]==1,"World set")
        result=build_set([(o["path"],o["cell"]) for o in selection["worlds"]],Path(sys.argv[3]),sys.argv[4])
    else:
        result=build(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),sys.argv[4] if len(sys.argv)>4 else None)
    print(json.dumps(result))

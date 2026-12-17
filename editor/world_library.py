"""Reusable individual static meshes from Studio maps. No links back to a game installation."""
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import zipfile

from world_project import manifest, read_cell, encode, open_scene, np, check


def catalog(path):
    rows=[]
    with zipfile.ZipFile(path) as z:
        doc=manifest(z)
        for c in doc["cells"]:
            key=c["id"]
            with z.open("cells/"+key+".glb") as f:
                magic,version,size,length,tag=struct.unpack("<4sIII4s",f.read(20))
                check(magic==b"glTF" and version==2 and length<=4<<20 and tag==b"JSON","GLB")
                data=json.loads(f.read(length))
            for i,mesh in enumerate(data["meshes"]):
                name=str(mesh.get("name",""))[:120]
                triangles=sum(data["accessors"][p["indices"]]["count"]//3 for p in mesh["primitives"])
                check(len(rows)<50000,"library list size")
                rows.append(dict(cell=key,index=i,name=f'{doc["app"]} · {doc["map"]}/{key} · {name} #{i}',triangles=triangles))
    return rows


def extract(path,key,index,folder):
    rows=catalog(path)
    row=next(r for r in rows if r["cell"]==key and r["index"]==index)
    scene=read_cell(path,key,[])
    mesh=scene["meshes"][index]
    def array(payload,n,typ="<f4"):
        return np.frombuffer(base64.b64decode(payload),typ).reshape(-1,n).copy()
    xyz=array(mesh["positions"],3)
    normals=array(mesh["normals"],3)
    if "instances" in mesh:
        # Keep the first authored dimensions, discarding placement and rotation.
        matrix=array(mesh["instances"],4)[:4,:3]
        scale=np.linalg.norm(matrix[:3],axis=0)
        if np.all(scale>1e-6):
            xyz*=scale
            normals/=scale
    lo=xyz.min(axis=0)
    center=lo*.5+xyz.max(axis=0)*.5
    center[1]=lo[1]
    xyz-=center
    parts={}
    mats={}
    images={}
    for i,part in enumerate(mesh["parts"]):
        tex=part["texture"]
        data=base64.b64decode(scene["textures"][tex])
        label=hashlib.sha256(data).hexdigest()+".png"
        images[label]=data
        mats[i]=label
        parts[i]=array(part["indices"],3,"<u4")
    obj=dict(vertices=xyz,uv=array(mesh["uv"],2),normals=normals,parts=parts)
    payload=encode([("Object",obj,mats)],images,{})
    check(len(payload)<=128<<20 and len(open_scene(payload)["meshes"])==1,"object size")
    sha=hashlib.sha256(payload).hexdigest()
    folder=Path(folder)
    folder.mkdir(exist_ok=True,parents=True)
    dest=folder/(sha+".glb")
    row.update(sha=sha,size=len(payload))
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        pending=Path(tmp)/"data"
        if dest.exists():
            check(dest.stat().st_size==len(payload) and dest.read_bytes()==payload,"library checksum")
        else:
            pending.write_bytes(payload)
            pending.replace(dest)
        meta=dest.with_suffix(".json")
        if not meta.is_file():
            pending.write_text(json.dumps(row,ensure_ascii=False),"utf8")
            pending.replace(meta)
    return row


def preview(folder,sha):
    check(re.fullmatch("[a-f0-9]{64}",sha),"object key")
    path=Path(folder)/(sha+".glb")
    check(path.stat().st_size<=128<<20,"object size")
    payload=path.read_bytes()
    check(hashlib.sha256(payload).hexdigest()==sha,"library checksum")
    return open_scene(payload)


if __name__=="__main__":
    if sys.argv[1]=="--game":
        result=preview(sys.argv[2],sys.argv[4])
    elif len(sys.argv)==2:
        result=catalog(sys.argv[1])
    else:
        path,key,index,folder=sys.argv[1:]
        result=extract(path,key,int(index),folder)
    print(json.dumps(result))

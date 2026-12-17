"""Deterministic UnityFS writer for Planeptune's skinned, script-free Win64 prefabs.

The tiny seed is a single white triangle compiled with the Studio shader.
Every skinned vertex, bone, texture and material is generated from the local import.
"""
import copy
import hashlib
import json
from pathlib import Path
import numpy as np
from stand import TOOLS
import sys
sys.path.insert(0,str(TOOLS))
import UnityPy
import etcpak
from PIL import Image

TEMPLATE=Path(__file__).parent/"Rebirth/studio_template.bundle"


def check(ok,why):
    if not ok:raise ValueError("UnityFS · "+why)


def pointer(pid):
    return {"m_FileID":0,"m_PathID":pid}


def vec(x):
    return dict(zip("xyzw",map(float,x)))


def quaternion(m):
    # Choose the largest component to keep precision near a half turn.
    x,y,z=m.diagonal()
    a=np.array([[1+x-y-z,m[0,1]+m[1,0],m[0,2]+m[2,0],m[2,1]-m[1,2]],
                [0,1-x+y-z,m[1,2]+m[2,1],m[0,2]-m[2,0]],
                [0,0,1-x-y+z,m[1,0]-m[0,1]],[0,0,0,1+x+y+z]])
    q=(a+np.triu(a,1).T)[a.diagonal().argmax()]
    check(np.allclose(m.T@m,np.eye(3),atol=.003) and np.linalg.det(m)>0,"rotation")
    return vec(q/np.linalg.norm(q))


def bounds(p):
    a,b=p.min(0),p.max(0)
    return dict(m_Center=vec((a+b)*.5),m_Extent=vec((b-a)*.5))


def texture(tree,path):
    with Image.open(path) as src:
        im=src.convert("RGBA").transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    im.thumbnail((2048,2048),Image.Resampling.LANCZOS)
    w,h=im.size
    alpha=im.getextrema()[3][0]!=255
    encode=etcpak.compress_bc3 if alpha else etcpak.compress_bc1
    data=bytearray()
    levels=0
    while True:
        x,y=im.size
        block=im
        if x%4 or y%4:
            block=Image.fromarray(np.pad(np.asarray(im),((0,-y%4),(0,-x%4),(0,0)),mode="edge"))
        data.extend(encode(block.tobytes(),*block.size))
        levels+=1
        if x==y==1:break
        im=im.resize((max(1,x//2),max(1,y//2)),Image.Resampling.LANCZOS)
    tree.update(m_Name=path.stem,m_Width=w,m_Height=h,m_MipCount=levels,m_CompleteImageSize=len(data),
                m_TextureFormat=12 if alpha else 10,m_StreamData=dict(path="",offset=0,size=0))
    tree["image data"]=bytes(data)


def mesh(tree,spec,data,world):
    n=spec["vertexCount"]
    width=spec.get("jointBytes",1)
    check(width in (1,2),"joint width")
    stride=48+4*width
    check(0<n<=250000 and len(data)==stride*n+4*sum(p["count"] for p in spec["parts"]),"size")
    p=np.frombuffer(data,"<f4",3*n).reshape(n,3)
    normals=np.frombuffer(data,"<f4",3*n,12*n).reshape(n,3)
    j=np.frombuffer(data,"u1" if width==1 else "<u2",4*n,32*n).reshape(n,4)
    w=np.frombuffer(data,"<f4",4*n,(32+4*width)*n).reshape(n,4)
    uv=np.frombuffer(data,"<f4",2*n,24*n)
    check(np.isfinite(uv).all() and np.isfinite(normals).all(),"UV / normal")
    error=float(abs(w.sum(axis=1)-1).max())
    check(j.max()<len(world) and w.min()>=0 and error<.0005 and np.isfinite(p).all(),"skin")
    def align(buf):
        return buf+bytes(-len(buf)%16)
    skin=np.empty((n,8),dtype="<f4")
    skin[:,:4]=w
    skin.view("<u4")[:,4:]=j
    buf=align(np.column_stack([p,normals]).tobytes())+align(data[24*n:32*n])+skin.tobytes()
    tree["m_VertexData"].update(m_VertexCount=n,m_DataSize=buf)
    indices=np.frombuffer(data,"<i4",offset=stride*n)
    check(indices.min()>=0 and indices.max()<n,"vertex index")
    indices=indices.astype("<u4" if n>65535 else "<u2")
    sub=[]
    start=0
    for part in spec["parts"]:
        count=part["count"]
        check(count>0 and count%3==0,"triangles")
        ids=indices[start:start+count]
        lo,hi=int(ids.min()),int(ids.max())
        sub.append(dict(firstByte=start*indices.itemsize,indexCount=count,topology=0,baseVertex=0,
                        firstVertex=lo,vertexCount=hi+1-lo,localAABB=bounds(p[ids])))
        start+=count
    inv=np.linalg.inv(world)
    poses=[{f"e{r}{c}":float(m[r,c]) for r in range(4) for c in range(4)} for m in inv]
    boxes=[]
    for i,m in enumerate(inv):
        sel=p[((j==i)&(w>0)).any(1)]
        local=sel@m[:3,:3].T+m[:3,3] if len(sel) else np.zeros((1,3))
        boxes.append(dict(m_Min=vec(local.min(0)),m_Max=vec(local.max(0))))
    tree.update(m_BindPose=poses,m_BonesAABB=boxes,m_Name=spec["key"],m_SubMeshes=sub,
                m_IndexFormat=int(n>65535),m_IndexBuffer=indices.tobytes(),m_LocalAABB=bounds(p))
    return dict(vertices=n,indices=len(indices),maxWeightError=error,
                bindError=float(abs(world@inv-np.eye(4)).max()))


def compile_form(folder,spec):
    key=spec["key"]
    env=UnityPy.load(TEMPLATE.read_bytes())
    bundle=env.file
    af=next(iter(bundle.files.values()))
    bundle.files={"CAB-"+hashlib.sha256(key.encode()).hexdigest()[:32]:af}
    seeds={}
    for obj in af.objects.values():
        name=obj.type.name
        if name=="Shader":continue
        row=obj.read_typetree()
        if name=="Transform" and not row["m_Father"]["m_PathID"]:name="RootTransform"
        if name=="GameObject" and len(row["m_Component"])>1:name="Root"
        seeds[name]=(obj,row)
    af.objects={k:r for k,r in af.objects.items() if r.type.name=="Shader"}
    def emit(kind,pid,**changes):
        original,base=seeds[kind]
        obj=copy.copy(original)
        obj.path_id=pid
        check(pid not in af.objects,"duplicate ID")
        obj.save_typetree(dict(base,**changes))
        af.objects[pid]=obj

    bones=spec["bones"]
    count=spec["boneCount"]
    check(0<count<=len(bones)<=512 and 0<len(spec["parts"])<128,"layout")
    names=[b["name"] for b in bones]
    check(names.count("Character1_Hips")==1,"root")
    local=np.array([b["local"] for b in bones]).reshape(-1,4,4)
    check(np.isfinite(local).all(),"local transform")
    world=np.empty_like(local)
    children=[[] for _ in range(len(bones)+1)]
    for i,b in enumerate(bones):
        parent=b["parent"]
        check(-1<=parent<len(bones),"parent")
        children[parent].append(pointer(2000+i))
        m=local[i]
        seen={i}
        while parent!=-1:
            check(0<=parent<len(bones) and parent not in seen,"cycle")
            seen.add(parent)
            m=local[parent]@m
            parent=bones[parent]["parent"]
        world[i]=m
    def components(*ids):return [{"component":pointer(i)} for i in ids]
    emit("Root",2,m_Name=key,m_Component=components(3,4))
    emit("RootTransform",3,m_GameObject=pointer(2),m_Children=children[-1])
    for i,b in enumerate(bones):
        parent=b["parent"]
        emit("GameObject",1000+i,m_Name=names[i],m_Component=components(2000+i))
        emit("Transform",2000+i,m_GameObject=pointer(1000+i),m_Father=pointer(3 if parent<0 else 2000+parent),
             m_Children=children[i],m_LocalPosition=vec(local[i,:3,3]),m_LocalRotation=quaternion(local[i,:3,:3]))
    mt=seeds["Mesh"][1]
    result=mesh(mt,spec,(folder/(key+".bin")).read_bytes(),world[:count])
    emit("Mesh",5)
    materials=[]
    for i,part in enumerate(spec["parts"]):
        label=part["name"]
        tex=seeds["Texture2D"][1]
        texture(tex,folder/f"{key}-{label}.png")
        emit("Texture2D",3000+i)
        properties=seeds["Material"][1]["m_SavedProperties"]
        properties["m_TexEnvs"][0][1]["m_Texture"]=pointer(3000+i)
        emit("Material",4000+i,m_Name=key+"-"+label)
        materials.append(pointer(4000+i))
    emit("SkinnedMeshRenderer",4,m_GameObject=pointer(2),m_Mesh=pointer(5),m_Materials=materials,
         m_Bones=[pointer(2000+i) for i in range(count)],m_RootBone=pointer(2000+names.index("Character1_Hips")))
    preload=[pointer(i) for i in sorted(af.objects)]
    container=[("assets/"+key+".prefab",dict(preloadIndex=0,preloadSize=len(preload),asset=pointer(2)))]
    emit("AssetBundle",1,m_Name=key+".bundle",m_AssetBundleName=key+".bundle",m_Container=container,m_PreloadTable=preload)
    output=folder/"Output"
    output.mkdir(exist_ok=True)
    data=bundle.save(packer="lz4")
    (output/(key+".bundle")).write_bytes(data)
    result.update(builder="Studio UnityFS 1",bones=count,materials=len(materials),
                  joints=sum(n.startswith("Character1_") for n in names))
    return result


def build(folder):
    for path in sorted(folder.glob("*.form.json")):
        spec=json.loads(path.read_bytes())
        report=compile_form(folder,spec)
        (folder/(spec["key"]+".qa.json")).write_text(json.dumps(report),"utf8")

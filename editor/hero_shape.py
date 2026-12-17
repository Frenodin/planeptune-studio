"""Per-form appearance deltas. Only bake derived UnityFS data when exporting or previewing."""
import hashlib
import json
import re
import numpy as np
from editor_text import tr

RANGES=dict(face=(90,110),hair=(90,115),eyes=(80,120),spacing=(90,110),
            waist=(85,115),legs=(85,115),shoulders=(90,110))


def validate(data):
    if data is None:return {}
    if type(data)!=dict or set(data)-RANGES.keys():raise ValueError("Sculpt")
    for k,v in data.items():
        low,high=RANGES[k]
        if type(v)!=int or not low<=v<=high:raise ValueError(k+" %")
    return {k:v for k,v in data.items() if v!=100}


def floats(mesh,slot):
    vd=mesh.m_VertexData
    c=vd.m_Channels[slot]
    if c.dimension!=3 or c.stream!=0 or c.format!=0 or getattr(mesh.m_StreamData,"path",""):
        raise ValueError(tr("Нужны встроенные координаты float32.","Embedded float32 positions required."))
    sizes=[4,2,1,1,2,2,1,1,2,2,4,4]
    stride=max(a.offset+sizes[a.format]*a.dimension for a in vd.m_Channels if a.stream==0 and a.dimension)
    return np.ndarray((vd.m_VertexCount,3),"<f4",vd.m_DataSize,c.offset,(stride,4))


def bounds(box,xyz):
    low=xyz.min(0)
    high=xyz.max(0)
    box.m_Center.x,box.m_Center.y,box.m_Center.z=map(float,(high+low)*.5)
    box.m_Extent.x,box.m_Extent.y,box.m_Extent.z=map(float,(high-low)*.5)


def sculpt(skin,params,seen):
    from model_preview import MeshHandler
    mesh=skin.m_Mesh.read()
    h=MeshHandler(mesh)
    h.process()
    if not h.m_Vertices or not h.m_BoneIndices:return
    names=[b.read().m_GameObject.read().m_Name.lower() for b in skin.m_Bones]
    weights=np.asarray(h.m_BoneWeights)
    indices=np.asarray(h.m_BoneIndices)
    if np.any(indices<0) or np.any(indices>=len(names)):raise ValueError("Bone index")
    def influence(regex):
        mask=np.array([bool(re.search(regex,n)) for n in names])
        return (weights*mask[indices]).sum(1).clip(0,1)
    def ratio(key):
        return params.get(key,100)*.01-1
    v=mesh.m_VertexData
    v.m_DataSize=bytearray(v.m_DataSize)
    xyz=floats(mesh,0)
    if not np.allclose(xyz,h.m_Vertices,atol=1e-5):raise ValueError("Mesh layout")
    faces=list(h.get_triangles())
    scale=np.ones_like(xyz)
    face=np.zeros(len(xyz),bool)
    hair=face.copy()
    for ptr,tri in zip(skin.m_Materials,faces):
        if not ptr.path_id:continue
        label=ptr.read().m_Name.lower()
        if "hair" in label:hair[np.unique(tri)]=True
        elif any(k in label for k in ("face","eye","lip","brow")):face[np.unique(tri)]=True
    if face.any():
        seen.add("face")
        scale[face,0]+=ratio("face")
    xyz[:,0]*=scale[:,0]
    if hair.any():
        seen.add("hair")
        top=xyz[hair,1].max()
        xyz[hair,1]+=(xyz[hair,1]-top)*ratio("hair")
        scale[hair,1]+=ratio("hair")
    eyes=influence("eye(?!brow)")>.4
    for side in (-1,1):
        chosen=eyes & (xyz[:,0]*side>0)
        if chosen.sum()<3:continue
        seen.update(("eyes","spacing"))
        eye=xyz[chosen].mean(0)
        xyz[chosen]+=(xyz[chosen]-eye)*ratio("eyes")
        xyz[chosen,0]+=eye[0]*ratio("spacing")
        scale[chosen]*=1+ratio("eyes")
    for key,pattern,dims in (("waist","_spine1?$",(0,2)),("shoulders","_spine2$|shoulder$",(0,)),("legs","leg$",(2,))):
        w=influence(pattern)
        if w.max()<=.05:continue
        seen.add(key)
        for ax in dims:
            xyz[:,ax]*=1+ratio(key)*w
            scale[:,ax]*=1+ratio(key)*w
    if v.m_Channels[1].dimension:
        normals=floats(mesh,1)
        normals/=scale
        normals/=np.maximum(1e-9,np.linalg.norm(normals,axis=1,keepdims=True))
    bounds(mesh.m_LocalAABB,xyz)
    for sub,tri in zip(mesh.m_SubMeshes,faces):
        if len(tri):bounds(sub.localAABB,xyz[np.unique(tri)])
    v.m_DataSize=bytes(v.m_DataSize)
    mesh.save()
    return mesh


def colors(data):
    if data is None:return {}
    if type(data)!=dict or len(data)>128:raise ValueError("Colors")
    for k,v in data.items():
        if not (isinstance(k,str) and re.fullmatch("-?[0-9]{1,20}",k) and
                isinstance(v,str) and re.fullmatch("[0-9a-fA-F]{6}",v)):
            raise ValueError("RGB")
    return {k:v.upper() for k,v in data.items()}


def textures(skin):
    for ref in skin.m_Materials:
        if not ref.path_id:continue
        material=ref.read()
        props=dict(material.m_SavedProperties.m_TexEnvs)
        for key in ("_MainTex","_BaseMap","_BaseColorMap"):
            if key not in props:continue
            ref=props[key].m_Texture
            if ref.path_id and not ref.file_id:
                yield str(ref.path_id),material.m_Name,ref
                break


def recolor(texture,rgb):
    """Transform DXT endpoints in place across the entire mip chain, preserving alpha."""
    target=np.array([int(rgb[i:i+2],16)/255 for i in (0,2,4)])
    fmt=texture.m_TextureFormat
    data=bytearray(texture.image_data)
    if not data or len(data)!=texture.m_CompleteImageSize:raise ValueError("Texture data")
    if fmt in (10,12):
        blocks=np.frombuffer(data,"<u4").reshape(-1,2 if fmt==10 else 4)
        endpoints=blocks[:,-2]
        order=endpoints&65535 > endpoints>>16
        converted=np.zeros_like(endpoints)
        for shift in (0,16):
            p=(endpoints>>shift)&65535
            lum=.299*((p>>11)/31)+.587*(((p>>5)&63)/63)+.114*((p&31)/31)
            r,g,b=[np.rint(lum*component*cap).astype("<u4") for component,cap in zip(target,[31,63,31])]
            converted|=((r<<11)|(g<<5)|b)<<shift
        if fmt==10:
            # DXT1 encodes transparency through endpoint ordering. Keep the original mode.
            a=converted&65535
            b=converted>>16
            swap=(a>b)!=order
            equal=(a==b)&order
            hi=np.maximum(a,b)
            lo=np.minimum(a,b)
            hi[equal & (hi<65535)]+=1
            lo[equal & (lo==65535)]-=1
            converted=np.where(order,hi,lo)|(np.where(order,lo,hi)<<16)
            indices=blocks[:,-1]
            indices[swap & order]^=0x55555555
            mask=swap & ~order
            indices[mask]^=(~(indices[mask]>>1))&0x55555555
        endpoints[:]=converted
    elif fmt in (3,4):
        pixels=np.frombuffer(data,"u1").reshape(-1,3 if fmt==3 else 4)
        for i in range(0,len(pixels),65536):
            part=pixels[i:i+65536,:3]
            part[:]=np.rint((part@[.299,.587,.114])[:,None]*target)
    else:raise ValueError(tr("Формат текстуры не поддержан · ","Unsupported texture format · ")+str(fmt))
    texture.image_data=bytes(data)
    texture.save()


def bake(data,rig,palette=False,skeleton=False):
    import hero_skeleton
    painted=hero_skeleton.paint(rig.get('painted'))
    joints=hero_skeleton.validate(rig.get('joints'))
    skins=[]
    import model_preview
    import UnityPy
    params=validate(rig.get("shape"))
    dyes=colors(rig.get("colors"))
    if not params and not dyes and not palette and not joints and not painted and not skeleton:return data
    slots={}
    env=UnityPy.load(data)
    root=env.container[rig["address"]].read()
    pending=[root]
    meshes=set()
    seen=set()
    visited=set()
    while pending:
        obj=pending.pop()
        for ref in obj.m_Component:
            kind=ref.component.type.name
            if kind=="Transform":
                if ref.component.path_id in visited:raise ValueError("Cycle")
                visited.add(ref.component.path_id)
                pending.extend(t.read().m_GameObject.read() for t in ref.component.read().m_Children)
            if kind=="SkinnedMeshRenderer":
                skin=ref.component.read()
                for key,label,ref in textures(skin):
                    slots[key]=(label,ref)
                if skin.m_Mesh.path_id in meshes:continue
                meshes.add(skin.m_Mesh.path_id)
                skins.append((skin,sculpt(skin,params,seen) if params and not skeleton and not palette else None))
    if palette:return {key:label for key,(label,_) in slots.items()}
    if joints or painted or skeleton:
        if len(skins)!=1:raise ValueError(tr("Для правки скелета нужна единая сетка.","Skeleton editing requires one skinned mesh."))
        info=hero_skeleton.apply(skins[0][0],joints,skeleton,skins[0][1],painted)
        if skeleton:return info
    for key,color in dyes.items():
        if key not in slots:raise ValueError("Texture ID "+key)
        recolor(slots[key][1].read(),color)
    unavailable=set(params)-seen
    if unavailable:raise ValueError(tr("Нет разметки модели для ","Model lacks regions for ")+", ".join(sorted(unavailable)))
    seed=hashlib.sha256(data+json.dumps([rig["address"],params,dyes,joints]+([painted] if painted else []),sort_keys=True).encode()).hexdigest()[:32]
    bundle=next(o.read() for o in env.objects if o.type.name=="AssetBundle")
    bundle.m_AssetBundleName=bundle.m_Name="studio_"+seed+".bundle"
    bundle.save()
    old=next((k for k in env.file.files if re.fullmatch("CAB-[a-fA-F0-9]{32}",k)),None)
    if not old:raise ValueError("Unity CAB")
    new="CAB-"+seed
    # Renaming a streamed resource would also require rewriting every StreamingInfo path.
    if len(env.file.files)!=1:
        raise ValueError(tr("Для правки нужен автономный пакет без внешних потоков.","Sculpt requires a single inline asset file."))
    env.file.files={new:env.file.files[old]}
    return env.file.save(packer="lz4")

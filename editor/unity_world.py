"""Read Unity map cells and retain static mesh instances, high LOD and real placement."""
import io
import re
from collections import defaultdict
from pathlib import Path
from donor_world import np,Image,check


def maps(source):
    groups=defaultdict(dict)
    for k in (source.ids if source.game!=18 else source.files):
        if source.game in (6,7):
            m=re.search(r"/HIGH/Model/Map/(\d{4})/(\d{3})/Division/FinalizeScene\.unity$",k)
            if not m:continue
            def rank(name):
                patch=re.search(r"/Patch/(\d+)/",name)
                return (int(patch[1]) if patch else 0,"/MULTI/" in name,"/Localized/" not in name)
            if m[2] in groups[m[1]] and rank(groups[m[1]][m[2]])>rank(k):continue
        elif source.game==18:
            m=re.search(r"/low_map_(\d{4})_(\d{3})_finalizescene_scenes_all\.bundle$",k)
            if not m:continue
        else:
            m=re.search(r"/map_(\d{4})_(\d{3})__qual_low_scenes_all\.bundle$",k)
            if not m:continue
        groups[m[1]][m[2]]=k
    return groups


def cells(source,asset):
    groups=maps(source)
    m=re.search(r"/Map/(\d{4})/(\d{3})/Division/FinalizeScene\.unity$|/map_(\d{4})_(\d{3})__qual_low_scenes_all\.bundle(?:#\d+)?$",asset)
    if source.game==18:m=re.search(r"/low_map_(\d{4})_(\d{3})_finalizescene_scenes_all\.bundle(?:#\d+)?$",asset)
    check(m,"Unity map")
    code,chosen=(m[1],m[2]) if m[1] else (m[3],m[4])
    check(chosen in groups[code],"Unity map ID")
    refs=groups[code].copy()
    if source.game in (6,7):
        check(asset in source.ids and "/HIGH/" in asset,"Addressables")
        refs[chosen]=asset
    if source.game==18 and not source.loose:
        return code,chosen,switch_cells(source,code,refs)
    return code,chosen,((i,collect(source,code,i,key)) for i,key in sorted(refs.items()))


def switch_cells(source,code,refs):
    import bisect
    import UnityPy
    with source.stream() as f:
        for i,k in sorted(refs.items(),key=lambda x:source.files[x[1]][0]):
            pos,n=source.files[k]
            check(0<n<=384<<20,"Switch map size")
            end=pos+n
            buf=bytearray()
            while pos<end:
                stop=min(end,source.keys[bisect.bisect_left(source.keys,min(pos+(16<<20),end))])
                buf.extend(source.read(f,pos,stop-pos))
                pos=stop
            env=UnityPy.load(bytes(buf))
            del buf
            yield i,collect(source,code,i,k,env)
            del env


def load(source,code,cell,key):
    if source.game in (6,7):return source.open(key)
    import UnityPy
    if source.game==18:
        path=(source.path/key).resolve(strict=True)
        check(path.is_relative_to(source.path) and path.stat().st_size<=384<<20,"RomFS scene")
        return UnityPy.load(str(path))
    deps=[p for k,p in source.files.items() if k==key or
          re.search(fr"/map_({code}_{cell}|{code}_deps|shared_deps)__qual_(high|low)_assets_all.bundle$",k)]
    return UnityPy.load(*map(str,deps))


def picture(ref):
    img=ref.deref().read().image.convert("RGBA")
    img.thumbnail((1024,1024),Image.Resampling.LANCZOS)
    buf=io.BytesIO()
    img.save(buf,"PNG")
    return buf.getvalue()


def surface(ref,images,missing):
    obj=ref.deref().read()
    props={k:v for k,v in obj.m_SavedProperties.m_TexEnvs if v.m_Texture.path_id}
    for key in ("_BaseColorMap","_MainTex","_BaseMap","Texture2D_5488F152","_BaseColorMap_1","_Albedo","_EmissiveColorMap","_EmissionMap"):
        if key not in props:continue
        p=props[key]
        tex=p.m_Texture
        name=obj.m_Name+"#"+str(tex.path_id)
        if name not in images:
            try:images[name]=picture(tex)
            except Exception as e:
                missing.append([name,str(e)[:160]])
                images[name]=None
        return name,(p.m_Scale.x,p.m_Scale.y,p.m_Offset.x,p.m_Offset.y)
    # Materials that have no colour texture can still carry a constant colour.
    color=next((v for k,v in obj.m_SavedProperties.m_Colors if k in ("_BaseColor","_Color","_EmissiveColor","_EmissionColor")),None)
    name=obj.m_Name+"#flat"+str(ref.path_id)
    if name not in images:
        if color is not None:
            rgba=tuple(int(255*min(1,max(0,c))) for c in (color.r,color.g,color.b,1))
            dst=io.BytesIO()
            Image.new("RGBA",(4,4),rgba).save(dst,"PNG")
            images[name]=dst.getvalue()
        else:
            images[name]=None
            missing.append([name,"No colour property"])
    return name,(1,1,0,0)


def collect(source,code,cell,key,env=None):
    if env is None:env=load(source,code,cell,key)
    names={f.name for f in env.assets}
    scenes=[f for f in env.assets if f.name+".sharedAssets" in names]
    check(scenes,"Unity scenes")
    images,missing,skipped,objects={},[],[],{}
    stats=dict(inactive=0,renderers=0,lowerLOD=0,_colliders={"ground":[]},collisionErrors=[])
    for scene in sorted(scenes,key=lambda f:f.name):
        scan(scene,objects,images,skipped,missing,stats)
    check(objects,"Unity scene "+key+" "+str(skipped[:1]))
    return list(objects.values()),images,dict(source=key,app=source.app,skipped=skipped,missing=missing,
            scenes=len(scenes),**stats)


def scan(scene,objects,images,skipped,missing,stats):
    from map_detail import matrices
    from UnityPy.helpers.MeshHelper import MeshHandler
    types=defaultdict(list)
    for obj in scene.objects.values():types[obj.type.name].append(obj)
    blocked=set()
    for entry in types["LODGroup"]:
        group=entry.read()
        levels=[{r.renderer.path_id for r in l.renderers if r.renderer.path_id} for l in group.m_LODs]
        levels=[x for x in levels if x]
        if levels:blocked.update(set().union(*levels[1:])-levels[0])
    active={}
    for entry in types["GameObject"]:
        # The game enables the Map container on scene entry.
        active[entry.path_id]=bool(entry.get_raw_data()[-1]) or entry.peek_name()=="Map"
    links={}
    nodes={}
    poses=[]
    for entry in types["Transform"]:
        t=entry.read()
        q,p,s=t.m_LocalRotation,t.m_LocalPosition,t.m_LocalScale
        links[entry.path_id]=(t.m_Father.path_id,len(poses),active[t.m_GameObject.path_id])
        nodes[t.m_GameObject.path_id]=entry.path_id
        poses.append((q.x,q.y,q.z,q.w,p.x,p.y,p.z,s.x,s.y,s.z))
    local=matrices(np.asarray(poses,dtype=np.float32))
    world={0:(np.eye(4,dtype=np.float32),True)}
    def resolve(n,depth=0):
        if n not in world:
            check(depth<128,"Transform hierarchy")
            parent,i,enabled=links[n]
            transform,on=resolve(parent,depth+1)
            world[n]=transform@local[i],on and enabled
        return world[n]
    filters={}
    for e in types["MeshFilter"]:
        v=e.read()
        filters[v.m_GameObject.path_id]=v.m_Mesh
    cache={}
    matcache={}
    off=0
    for entry in types["MeshRenderer"]:
        if entry.path_id in blocked:continue
        try:
            r=entry.read()
            item=r.m_GameObject.path_id
            pose,on=resolve(nodes[item])
            if not r.m_Enabled or not on:
                off+=1
                continue
            mesh=filters.get(item)
            if not mesh or not mesh.path_id:continue
            batch=r.m_StaticBatchInfo
            count=batch.subMeshCount
            first=batch.firstSubMesh if count else 0
            if count:pose=resolve(r.m_StaticBatchRoot.path_id)[0]
            key_id=(mesh.file_id,mesh.path_id)
            signature=(scene.name,key_id,first,count,tuple((ref.file_id,ref.path_id) for ref in r.m_Materials))
            if signature not in objects:
                if key_id not in cache:
                    raw=mesh.deref().read()
                    h=MeshHandler(raw)
                    h.process()
                    p=np.asarray(h.m_Vertices,dtype="<f4")[:,:3]
                    uv=np.asarray(h.m_UV0,dtype="<f4")[:,:2] if h.m_UV0 else np.zeros((len(p),2))
                    normal=np.asarray(h.m_Normals,dtype="<f4")[:,:3] if h.m_Normals else np.zeros_like(p)
                    tris=[np.asarray(z,dtype="<i4").reshape(-1,3) for z in h.get_triangles()]
                    cache[key_id]=(raw.m_Name,p,normal,uv,tris)
                name,p,normals,uv,tris=cache[key_id]
                parts={}
                materials={}
                uv=uv.copy()
                for j,faces in enumerate(tris[first:first+count if count else None]):
                    if not len(faces):continue
                    ref=r.m_Materials[min(j,len(r.m_Materials)-1)]
                    ident=(ref.file_id,ref.path_id)
                    if ident not in matcache:matcache[ident]=surface(ref,images,missing)
                    label,(sx,sy,dx,dy)=matcache[ident]
                    if (sx,sy,dx,dy)!=(1,1,0,0):
                        idx=np.unique(faces)
                        uv[idx]=uv[idx]*(sx,sy)+(dx,dy)
                    parts[str(j)]=faces
                    materials[str(j)]=label
                check(parts and len(p)==len(normals)==len(uv),"Unity geometry")
                if count:
                    used,inverse=np.unique(np.concatenate(list(parts.values())).reshape(-1),return_inverse=True)
                    start=0
                    for part,faces in parts.items():
                        parts[part]=inverse[start:start+faces.size].reshape(-1,3)
                        start+=faces.size
                    p,normals,uv=p[used],normals[used],uv[used]
                objects[signature]=(name,dict(vertices=p,normals=normals,uv=uv,parts=parts,instances=[]),materials)
            objects[signature][1]["instances"].append(pose)
        except Exception as e:
            skipped.append([entry.path_id,str(e)[:150]])
    from world_collision import collider
    groups=defaultdict(list)
    for entry in types["MeshCollider"]+types["BoxCollider"]:
        try:
            r=entry.read()
            if r.m_IsTrigger or not r.m_Enabled:continue
            pose,on=resolve(nodes[r.m_GameObject.path_id])
            if not on:continue
            if entry.type.name=="BoxCollider":
                t=np.eye(4)
                for i,axis in enumerate("xyz"):
                    t[i,i]=getattr(r.m_Size,axis)
                    t[i,3]=getattr(r.m_Center,axis)
                groups[None].append(pose@t)
            elif r.m_Mesh.path_id:
                groups[(r.m_Mesh.file_id,r.m_Mesh.path_id)].append((r.m_Mesh,pose))
        except Exception as e:stats["collisionErrors"].append([entry.path_id,str(e)[:120]])
    for ref,items in groups.items():
        try:
            if ref is None:
                v=np.array([[x,y,z] for x in (-.5,.5) for y in (-.5,.5) for z in (-.5,.5)])
                f=np.array([[0,1,3],[0,3,2],[4,6,7],[4,7,5],[0,4,5],[0,5,1],
                            [2,3,7],[2,7,6],[0,2,6],[0,6,4],[1,5,7],[1,7,3]])
                poses=items
            else:
                h=MeshHandler(items[0][0].deref().read())
                h.process()
                v=np.asarray(h.m_Vertices)[:,:3]
                f=np.concatenate([np.asarray(a,dtype="<u4").reshape(-1,3) for a in h.get_triangles()])
                poses=[pose for _,pose in items]
            stats["_colliders"]["ground"].append(collider(v,f,poses))
        except Exception as e:stats["collisionErrors"].append([ref,str(e)[:120]])
    stats["renderers"]+=len(types["MeshRenderer"])
    stats["inactive"]+=off
    stats["lowerLOD"]+=len(blocked)

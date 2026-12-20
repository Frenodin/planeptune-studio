"""Collect Unity map instances, scene subgraphs and separate physical collision layers."""
import io
from collections import defaultdict
from donor_world import np,Image,check
from unity_world_sources import cells,load,maps,switch_cells
from unity_world_geometry import render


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
        cab=tex.assetsfile.externals[tex.file_id-1].name if tex.file_id else tex.assetsfile.name
        name=obj.m_Name+"#"+cab+"#"+str(tex.path_id)
        if name not in images:
            try:images[name]=picture(tex)
            except Exception as e:
                missing.append([name,str(e)[:160]])
                images[name]=None
        return name,(p.m_Scale.x,p.m_Scale.y,p.m_Offset.x,p.m_Offset.y)
    # Materials that have no colour texture can still carry a constant colour.
    color=next((v for k,v in obj.m_SavedProperties.m_Colors if k in ("_BaseColor","_Color","_WaterColor","_EmissiveColor","_EmissionColor")),None)
    name=obj.m_Name+"#"+ref.deref().assets_file.name+"#flat"+str(ref.path_id)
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


def collect(source,code,cell,key,env=None,*,allow_empty=False,include_inactive=False):
    if env is None:env=load(source,code,cell,key)
    names={f.name for f in env.assets}
    scenes=getattr(env,"map_scenes",None) or [f for f in env.assets if f.name+".sharedAssets" in names]
    check(scenes,"Unity scenes")
    images,missing,skipped,objects={},[],[],{}
    stats=dict(inactive=0,renderers=0,lowerLOD=0,skinned=0,particles=0,otherParticles=0,
               emptyRenderers=0,recoveredMaterials=0,culling=0,
               _colliders={"ground":[],"camera":[]},collisionErrors=[])
    for scene in sorted(scenes,key=lambda f:f.name):
        scan(scene,objects,images,skipped,missing,stats,include_inactive)
    if hasattr(env,"map_subscenes"):
        stats.update(subscenes=env.map_subscenes,unresolvedSubscenes=env.unresolved_guids,
                     dependencies=sorted({path for f in scenes for path in f.environment.map_files}))
    check(objects or allow_empty,"Unity scene "+key+" "+str(skipped[:1]))
    check(sum(len(obj["instances"]) for _,obj,_ in objects.values())+len(skipped)+stats["otherParticles"]+
          stats["emptyRenderers"]+stats["inactive"]+stats["lowerLOD"]==stats["renderers"],
          "Unity renderer count")
    if code and cell:
        from unity_world_sources import _scene
        _,_,quality=_scene(source.game,key)
        label=f"{code} / {cell} · {quality.upper()}"
        stats.update(titleRu=label,titleEn=label,sectionKind="area",area=cell)
    return list(objects.values()),images,dict(source=key,app=source.app,skipped=skipped,missing=missing,
            scenes=len(scenes),**stats)


def scan(scene,objects,images,skipped,missing,stats,include_inactive=False):
    from map_detail import matrices
    from UnityPy.helpers.MeshHelper import MeshHandler
    types=defaultdict(list)
    for obj in scene.objects.values():types[obj.type.name].append(obj)
    blocked=set()
    for entry in types["LODGroup"]:
        group=entry.read()
        if not group.m_Enabled:continue
        levels=[{r.renderer.path_id for r in l.renderers if r.renderer.path_id} for l in group.m_LODs]
        levels=[x for x in levels if x]
        if levels:blocked.update(set().union(*levels[1:])-levels[0])
    active={}
    for entry in types["GameObject"]:
        # The game enables the Map container on scene entry.
        active[entry.path_id]=include_inactive or bool(entry.get_raw_data()[-1]) or entry.peek_name()=="Map"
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
    render(scene,types,nodes,resolve,blocked,objects,images,skipped,missing,stats)
    from world_collision import collider
    groups=defaultdict(list)
    for entry in types["MeshCollider"]+types["BoxCollider"]:
        try:
            r=entry.read()
            if r.m_IsTrigger or not r.m_Enabled:continue
            pose,on=resolve(nodes[r.m_GameObject.path_id])
            if not on:continue
            label=r.m_GameObject.deref().peek_name().lower()
            if label.startswith("col_cullingarea"):
                stats["culling"]+=1
                continue
            kind="camera" if label.startswith("col_camera") else "ground"
            if entry.type.name=="BoxCollider":
                t=np.eye(4)
                for i,axis in enumerate("xyz"):
                    t[i,i]=getattr(r.m_Size,axis)
                    t[i,3]=getattr(r.m_Center,axis)
                groups[kind,None].append(pose@t)
            elif r.m_Mesh.path_id:
                groups[kind,(r.m_Mesh.file_id,r.m_Mesh.path_id)].append((r.m_Mesh,pose))
        except Exception as e:stats["collisionErrors"].append([entry.path_id,str(e)[:120]])
    for (kind,ref),items in groups.items():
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
            stats["_colliders"][kind].append(collider(v,f,poses))
        except Exception as e:stats["collisionErrors"].append([ref,str(e)[:120]])

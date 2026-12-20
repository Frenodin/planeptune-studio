"""Unity map renderer geometry in the scene's native coordinate system."""
from collections import defaultdict
import re
from types import SimpleNamespace

from donor_world import np,check
from donor_unity_prefab_material import split_uv


def skin_world(vertices,normals,reader,renderer,mesh,resolve):
    """Bake the authored scene pose using each mesh's own bind matrices."""
    from donor_unity_skin import _weights
    bones = renderer.m_Bones
    check(0<len(bones)==len(mesh.m_BindPose)<=65535, "Map bone count")
    transforms = []
    for bone,source in zip(bones,mesh.m_BindPose):
        check(not bone.file_id and bone.path_id, "Map bone pointer")
        bind = np.array([[getattr(source,f"e{i}{j}") for j in range(4)] for i in range(4)])
        transforms.append(resolve(bone.path_id)[0]@bind)
    matrices = np.asarray(transforms)
    check(np.isfinite(matrices).all() and np.allclose(matrices[:,3],[0,0,0,1]), "Map skin transform")
    joints,_,weights = _weights(reader,list(range(len(bones))),len(vertices))
    positions = np.empty_like(vertices)
    directions = np.empty_like(normals)
    for start in range(0,len(vertices),16384):
        part = slice(start,start+16384)
        bones = sum(weights[part,i,None,None]*matrices[joints[part,i]] for i in range(4))
        positions[part] = np.einsum("nij,nj->ni",bones[:,:3,:3],vertices[part])+bones[:,:3,3]
        directions[part] = np.einsum("nij,nj->ni",bones[:,:3,:3],normals[part])
    return positions,directions


def geometry(pointer):
    from UnityPy.helpers.MeshHelper import MeshHandler
    from classic_world import normals
    mesh = pointer.deref().read()
    reader = MeshHandler(mesh)
    reader.process()
    p = np.asarray(reader.m_Vertices,dtype="<f4")[:,:3]
    uv = np.asarray(reader.m_UV0,dtype="<f4")[:,:2] if reader.m_UV0 else np.zeros((len(p),2))
    n = np.asarray(reader.m_Normals,dtype="<f4")[:,:3] if reader.m_Normals else None
    faces = [np.asarray(z,dtype="<i4").reshape(-1,3) for z in reader.get_triangles()]
    check(0<len(p)==len(uv)<=2000000 and faces and sum(map(len,faces))<=3000000 and
          all(not len(f) or 0<=f.min() and f.max()<len(p) for f in faces), "Unity map geometry")
    if n is None or n.shape!=p.shape or not np.isfinite(n).all() or not n.any():
        n = normals(p,np.concatenate(faces))
    return mesh.m_Name,p,n,uv,faces,(mesh,reader) if mesh.m_BindPose else None


def recover_slots(renderers,filters,stats):
    """Only reuse a material if its mesh or authored label uniquely identifies it."""
    by_mesh = defaultdict(dict)
    by_name = defaultdict(dict)
    family = defaultdict(dict)
    variants = defaultdict(set)
    for entry in renderers:
        item = entry.read()
        mesh = filters.get(item.m_GameObject.path_id)
        if mesh is None or not mesh.path_id:
            continue
        for slot,value in enumerate(item.m_Materials):
            if not value.path_id:
                continue
            key = value.file_id,value.path_id
            by_mesh[mesh.file_id,mesh.path_id,slot][key] = value
            label = item.m_GameObject.deref().peek_name()
            by_name[label,slot][key] = value
            match = re.fullmatch(r"([a-zA-Z_]{6,})\d{3}",label)
            if match:
                group = mesh.file_id,match[1],slot
                family[group][key] = value
                variants[group].add(label)

    def choose(mesh,renderer,slot):
        choices = by_mesh[mesh.file_id,mesh.path_id,slot]
        if len(choices)==1:
            return next(iter(choices.values()))
        label = renderer.m_GameObject.deref().peek_name()
        choices = by_name[label,slot]
        if label and len(choices)==1:
            pointer = next(iter(choices.values()))
            if pointer.deref().peek_name()==label:
                return pointer
        # A few damaged wall sections have empty slots. Keep this inference
        # separate from authored links, and require consistent sibling slots.
        match = re.fullmatch(r"([a-zA-Z_]{6,})\d{3}",label)
        if match and mesh.deref().peek_name()==label:
            group = mesh.file_id,match[1],slot
            if len(family[group])==1 and len(variants[group])>=2:
                pointer = next(iter(family[group].values()))
                material = pointer.deref().peek_name()
                token = match[1].split("_")[0].lower()
                if len(token)>=4 and token in material.lower():
                    stats.setdefault("siblingMaterials",[]).append(dict(
                        mesh=label,slot=slot,material=material,examples=len(variants[group])))
                    return pointer
    return choose


def subset(p,n,uv,parts,transforms,batch):
    if any(v!=(1,1,0,0) for v in transforms.values()):
        slots = {key:SimpleNamespace(uv=lambda v=value:v) for key,value in transforms.items()}
        uv,parts,order = split_uv(uv,parts,slots)
        if order is not None:
            p,n = p[order],n[order]
    if batch:
        used,inverse = np.unique(np.concatenate(list(parts.values())).reshape(-1),return_inverse=True)
        start = 0
        for key,faces in parts.items():
            parts[key] = inverse[start:start+faces.size].reshape(-1,3)
            start += faces.size
        p,n,uv = p[used],n[used],uv[used]
    return dict(vertices=p,normals=n,uv=uv,parts=parts,instances=[])


def render(scene,types,nodes,resolve,blocked,objects,images,skipped,missing,stats):
    from unity_world import surface
    filters = {}
    for entry in types["MeshFilter"]:
        item = entry.read()
        filters[item.m_GameObject.path_id] = item.m_Mesh
    cache,matcache = {},{}
    recover = None
    for entry in types["MeshRenderer"]+types["SkinnedMeshRenderer"]+types["ParticleSystemRenderer"]:
        stats["renderers"] += 1
        if entry.path_id in blocked:
            stats["lowerLOD"] += 1
            continue
        try:
            renderer = entry.read()
            item = renderer.m_GameObject.path_id
            pose,on = resolve(nodes[item])
            if not renderer.m_Enabled or not on:
                stats["inactive"] += 1
                continue
            kind = entry.type.name
            if kind=="ParticleSystemRenderer" and renderer.m_RenderMode!=4:
                stats["otherParticles"] += 1
                continue
            mesh = filters.get(item) if kind=="MeshRenderer" else renderer.m_Mesh
            if not mesh or not mesh.path_id:
                stats["emptyRenderers"] += 1
                continue
            batch = renderer.m_StaticBatchInfo
            count = batch.subMeshCount if batch else 0
            first = batch.firstSubMesh if count else 0
            if count:
                pose = resolve(renderer.m_StaticBatchRoot.path_id)[0]
            key_id = mesh.file_id,mesh.path_id
            signature = (scene.name,key_id,first,count,tuple((ref.file_id,ref.path_id)
                         for ref in renderer.m_Materials),entry.path_id if kind=="SkinnedMeshRenderer" else 0)
            if signature not in objects:
                if key_id not in cache:
                    cache[key_id] = geometry(mesh)
                name,p,n,uv,tris,rig = cache[key_id]
                if kind=="SkinnedMeshRenderer" and rig is not None:
                    raw,reader = rig
                    p,n = skin_world(p,n,reader,renderer,raw,resolve)
                    pose = np.eye(4,dtype="<f4")
                parts,materials,transforms = {},{},{}
                for j,faces in enumerate(tris[first:first+count if count else None]):
                    if not len(faces):
                        continue
                    refs = renderer.m_Materials
                    ref = refs[min(j,len(refs)-1)] if refs else None
                    if ref is None or not ref.path_id:
                        if recover is None:
                            recover = recover_slots(types["MeshRenderer"],filters,stats)
                        ref = recover(mesh,renderer,j)
                        if ref is not None:
                            stats["recoveredMaterials"] += 1
                    if ref is None:
                        label = name+"#"+str(j)
                        values = (1,1,0,0)
                        if label not in images:
                            images[label] = None
                            missing.append([label,"No source material"])
                    else:
                        ident = ref.file_id,ref.path_id
                        if ident not in matcache:
                            matcache[ident] = surface(ref,images,missing)
                        label,values = matcache[ident]
                    parts[str(j)] = faces
                    materials[str(j)] = label
                    transforms[str(j)] = values
                check(parts and len(p)==len(n)==len(uv),"Unity geometry")
                objects[signature] = name,subset(p,n,uv,parts,transforms,count),materials
            objects[signature][1]["instances"].append(pose)
            stats["skinned"] += kind=="SkinnedMeshRenderer"
            stats["particles"] += kind=="ParticleSystemRenderer"
        except Exception as exc:
            skipped.append([entry.path_id,str(exc)[:150]])

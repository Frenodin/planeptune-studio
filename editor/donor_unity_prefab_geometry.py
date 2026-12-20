"""Walk one Unity prefab and apply each renderer's own mesh-space inverse bind."""
from dataclasses import dataclass, replace
from types import SimpleNamespace

import numpy as np

from donor_gbin import require
from donor_unity_prefab_material import material, split_uv
from donor_unity_preview import _stream, _tag
from donor_unity_skin import _identity, _weights, hierarchy


@dataclass
class Node:
    path: str
    obj: object
    transform: object
    components: dict
    world: np.ndarray
    active: bool


def _ancestor_matrix(catalog,transform):
    """Map the parent frame of a selected sub-object into the complete prefab."""
    from model_preview import local_matrix
    result = np.eye(4)
    seen = {_identity(transform)}
    while True:
        parent = transform.read().m_Father
        if not parent.path_id:
            return result
        transform = catalog.resolve(transform,parent)
        require(transform is not None and transform.type.name in ("Transform","RectTransform")
                and len(seen)<256 and _identity(transform) not in seen, "Unity ancestor chain")
        seen.add(_identity(transform))
        result = local_matrix(transform.read())@result
        require(np.isfinite(result).all(),"Unity ancestor matrix")


def _skeleton_parent(catalog,root):
    # A model or one of its LODs may be an independent address inside the rig.
    # Its mesh stays in the selected object's parent frame, just like static parts.
    selected = _ancestor_matrix(catalog,catalog.selection_root)
    armature = _ancestor_matrix(catalog,root)
    require(abs(np.linalg.det(selected[:3,:3]))>1.e-15,"Unity sub-object scale")
    return np.linalg.solve(selected,armature)


def _original_slot(catalog,mesh,slot):
    """Some runtime overrides start blank. Only use an unambiguous original renderer."""
    asset = mesh.assets_file
    labels = {}
    matching = set()
    for obj in asset.objects.values():
        if obj.type.name=="MeshFilter":
            value = obj.read()
            if _tag(obj,value.m_Mesh)==_identity(mesh):
                matching.add(_tag(obj,value.m_GameObject))
    for obj in asset.objects.values():
        if obj.type.name not in ("SkinnedMeshRenderer","MeshRenderer"):
            continue
        renderer = obj.read()
        if obj.type.name=="SkinnedMeshRenderer":
            if _tag(obj,renderer.m_Mesh)!=_identity(mesh):
                continue
        elif _tag(obj,renderer.m_GameObject) not in matching:
            continue
        if slot<len(renderer.m_Materials):
            pointer = renderer.m_Materials[slot]
            if pointer.path_id:
                labels[_tag(obj,pointer)] = obj,pointer
    if len(labels)==1:
        return catalog.resolve(*next(iter(labels.values())))


@dataclass
class Draw:
    node: Node
    obj: object
    renderer: object
    mesh: object

    def materials(self,catalog,parts):
        result = {}
        for i in parts:
            obj = None
            if i<len(self.renderer.m_Materials):
                pointer = self.renderer.m_Materials[i]
                obj = catalog.resolve(self.obj,pointer)
                require(not pointer.path_id or obj is not None, "Unity material dependency")
            label = f"{self.node.obj.peek_name()} [{i}]"
            if obj is None:
                original = _original_slot(catalog,self.mesh,i)
                if original:
                    archive = catalog.locations[original.assets_file.name][1]
                    result[i] = replace(material(catalog,original,label),recovered=archive)
                    continue
            result[i] = material(catalog,obj,label)
        return result

    def slots(self,catalog):
        mesh = self.mesh.read()
        if all(int(s.topology)==0 and not s.indexCount%3 for s in mesh.m_SubMeshes):
            counts = {i:s.indexCount//3 for i,s in enumerate(mesh.m_SubMeshes) if s.indexCount}
        else:
            counts = {i:len(faces) for i,faces in _mesh(self.mesh,mesh)[1].items()}
        for i,surface in self.materials(catalog,counts).items():
            yield dict(name=surface.name,triangles=counts[i],
                       images=[m["path"] for m in surface.links(catalog)])

    def armature(self,catalog,mesh):
        if self.obj.type.name=="SkinnedMeshRenderer" and mesh.m_BindPose:
            catalog.skins[_identity(self.mesh)] = self.obj
            rig = hierarchy(catalog,self.mesh,mesh)
            if rig is not None and _identity(rig.root) not in catalog.parents:
                catalog.parents[_identity(rig.root)] = _skeleton_parent(catalog,rig.root)
            return rig
        return None


def scene(catalog,root):
    from model_preview import local_matrix
    nodes = []
    skipped = set()
    seen = set()
    catalog.parents = {}
    def walk(obj,parent,prefix,active,depth):
        key = _identity(obj)
        require(depth<256 and len(seen)<20000 and key not in seen, "Unity prefab hierarchy")
        seen.add(key)
        go = obj.read()
        components = {}
        for pair in go.m_Component:
            item = catalog.resolve(obj,pair.component)
            if item is not None:
                components[item.type.name] = item
        transform = components.get("Transform") or components.get("RectTransform")
        require(transform is not None, "Unity prefab transform")
        local = transform.read()
        world = parent@local_matrix(local)
        require(np.isfinite(world).all(), "Unity prefab matrix")
        path = prefix+go.m_Name
        active = active and bool(go.m_IsActive or not depth)
        catalog.parents[_identity(transform)] = parent
        nodes.append(Node(path,obj,transform,components,world,active))
        group = components.get("LODGroup")
        if group is not None:
            lod = group.read()
            if lod.m_Enabled:
                levels = [{_tag(group,x.renderer) for x in level.renderers if x.renderer.path_id}
                          for level in lod.m_LODs]
                nonempty = [items for items in levels if items]
                if nonempty:
                    skipped.update(set().union(*nonempty[1:])-nonempty[0])
        for child in local.m_Children:
            tr = catalog.resolve(transform,child)
            require(tr is not None, "Unity prefab child")
            owner = catalog.resolve(tr,tr.read().m_GameObject)
            require(owner is not None, "Unity prefab owner")
            walk(owner,world,path+"/",active,depth+1)
    walk(root,np.eye(4),"",True,0)
    catalog.selection_root = nodes[0].transform
    nested = getattr(catalog,"nested",False)
    draws,hidden,particles,disabled = [],[],[],[]
    for node in nodes:
        for kind in ("SkinnedMeshRenderer","MeshRenderer","ParticleSystemRenderer"):
            obj = node.components.get(kind)
            if obj is None or _identity(obj) in skipped:
                continue
            renderer = obj.read()
            if not renderer.m_Enabled and not nested:
                continue
            particle = kind=="ParticleSystemRenderer"
            if particle and (renderer.m_RenderMode!=4 or not (node.active or nested)):
                continue
            origin = node.components.get("MeshFilter") if kind=="MeshRenderer" else obj
            if origin is None:
                continue
            pointer = origin.read().m_Mesh
            if not pointer.path_id:
                continue
            dormant = not renderer.m_Enabled or (particle and not node.active)
            group = disabled if dormant else particles if particle else draws if node.active else hidden
            group.append((node,obj,renderer,origin,pointer))
    # A transport assembled at runtime can have only inactive meshes. Particle
    # emitters with mesh mode expose an actual source model even without a mesh
    # renderer. Do not mix dormant or effect models into a visible prefab.
    selected = []
    # Dormant emitters, colliders and attachment subtrees still have source
    # meshes. Only expose them in isolation when there is no visible body.
    for node,obj,renderer,origin,pointer in draws or hidden or particles or disabled:
        mesh = catalog.resolve(origin,pointer)
        require(mesh is not None and mesh.type.name=="Mesh", "Unity mesh dependency")
        selected.append(Draw(node,obj,renderer,mesh))
    return nodes,selected


def _mesh(obj,mesh):
    from UnityPy.helpers.MeshHelper import MeshHandler
    require(mesh.m_VertexData and 0<mesh.m_VertexData.m_VertexCount<=2000000,"Unity vertex count")
    if mesh.m_StreamData and mesh.m_StreamData.path:
        mesh.m_VertexData.m_DataSize = _stream(obj,mesh.m_StreamData)
        mesh.m_StreamData = None
    h = MeshHandler(mesh)
    h.process()
    faces = {i:np.asarray(tri,"<i4").reshape(-1,3)
             for i,tri in enumerate(h.get_triangles()) if len(tri)}
    require(faces and sum(len(f) for f in faces.values())<=3000000 and
            all(0<=f.min() and f.max()<len(h.m_Vertices) for f in faces.values()),"Unity mesh faces")
    return h,faces


def _transform(view,world):
    require(world.shape==(4,4) and np.isfinite(world).all(), "Unity world placement")
    view["vertices"] = view["vertices"]@world[:3,:3].T+world[:3,3]
    view["normals"] = view["normals"]@np.linalg.pinv(world[:3,:3])
    if np.linalg.det(world[:3,:3])<0:
        view["parts"] = {key:f[:,::-1] for key,f in view["parts"].items()}


def _skin(view,armature,mesh,reader,parent):
    joints,_,weights = _weights(reader,armature.mapping,len(view["vertices"]))
    transforms = parent@armature.matrices()@armature.bind(mesh)
    if np.allclose(transforms[armature.mapping],np.eye(4),atol=.00001):
        return
    for start in range(0,len(joints),16384):
        part = slice(start,start+16384)
        matrix = sum(weights[part,i,None,None]*transforms[joints[part,i]] for i in range(4))
        v = view["vertices"][part]
        n = view["normals"][part]
        v[:] = np.einsum("nij,nj->ni",matrix[:,:3,:3],v)+matrix[:,:3,3]
        n[:] = np.einsum("nij,nj->ni",matrix[:,:3,:3],n)


def geometry(catalog,draw,active):
    from classic_world import normals
    from game_maker_mesh import preview
    mesh = draw.mesh.read()
    reader,parts = _mesh(draw.mesh,mesh)
    materials = draw.materials(catalog,parts)
    p = np.asarray(reader.m_Vertices,float)[:,:3]
    uv = np.asarray(reader.m_UV0,float)[:,:2] if reader.m_UV0 else np.zeros((len(p),2))
    n = np.asarray(reader.m_Normals,float)[:,:3] if reader.m_Normals else None
    if n is None or n.shape!=p.shape or not np.isfinite(n).all() or not n.any():
        n = normals(p,np.concatenate(list(parts.values())))
    uv,parts,ids = split_uv(uv,parts,materials)
    if ids is not None:
        p,n = p[ids],n[ids]
        def remap(array):
            return None if array is None else np.asarray(array)[ids]
        reader = SimpleNamespace(m_Vertices=p,m_BoneIndices=remap(reader.m_BoneIndices),
                                 m_BoneWeights=remap(reader.m_BoneWeights))
    view = preview(dict(vertices=p,normals=n,uv=uv,parts=parts))
    mirror = np.diag([-1.,1.,1.,1.])
    rig = None
    arm = draw.armature(catalog,mesh) if reader.m_BoneIndices is not None else None
    if arm is not None:
        key = _identity(arm.root)
        parent = mirror@catalog.parents[key]@mirror
        if active is not None and (not active or key in active) and np.allclose(parent,np.eye(4),atol=.00001):
            active.add(key)
            rig = arm.payload(mesh,reader)
        else:
            _skin(view,arm,mesh,reader,parent)
    else:
        _transform(view,mirror@draw.node.world@mirror)
    n = view["normals"]
    n /= np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1.e-10)
    return view,materials,rig

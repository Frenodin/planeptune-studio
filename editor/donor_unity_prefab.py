"""Whole source prefabs for PC and Switch, with selectable original variations."""
import numpy as np

from donor_gbin import require
from donor_structured import fields, record
from donor_unity_prefab_catalog import roots, select
from donor_unity_prefab_geometry import geometry, scene
from donor_unity_preview import _catalog, _identity
from donor_unity_skin import _identity as object_key
from editor_text import tr


def variants(source,archive,name,index):
    original,_ = _identity(source,archive,index)
    require(original==name, "Unity prefab asset")
    catalog = _catalog(source,archive,name,index)
    return [obj.peek_name() for _,obj in roots(catalog)]


def _scene(source,archive,name,index,variant=None):
    catalog,root = select(source,archive,name,index,variant)
    selection = object_key(root),catalog.nested
    if getattr(catalog,"scene_root",None)!=selection:
        catalog.scene_root = None
        catalog.current = scene(catalog,root)
        catalog.scene_root = selection
    nodes,draws = catalog.current
    return catalog,root,nodes,draws


def slots(source,archive,name,index,*,variant=None):
    catalog,_,_,draws = _scene(source,archive,name,index,variant)
    return [slot for draw in draws for slot in draw.slots(catalog)]


def model(source,archive,name,index,*,include_rig=False,variant=None):
    from donor_model import pack
    catalog,root,nodes,draws = _scene(source,archive,name,index,variant)
    require(draws,tr("В этом префабе нет видимой геометрии.","This prefab has no visible geometry."))
    objects,images,details = [],{},[]
    active = set() if include_rig else None
    limit = 512 if len(draws)>16 else 1024
    for draw in draws:
        view,materials,rig = geometry(catalog,draw,active)
        refs = {i:slot.bind(catalog,images,limit) for i,slot in materials.items()}
        objects.append((draw.node.path,view,refs))
        details.append((draw.node.path,materials,rig))
    result = pack(objects,images)
    notes = {}
    unassigned = set()
    for payload,(path,materials,rig),draw in zip(result["meshes"],details,draws):
        payload["node"] = path
        if rig:
            payload["sourceRig"] = rig
        for part,slot in zip(payload["parts"],materials.values()):
            part.update(sourcePart=slot.name,sourceMaps=slot.links(catalog,render=True))
            if slot.material is None:
                note = "unityEmpty" if draw.node.active and draw.renderer.m_Enabled else "unityInactiveSlot"
                part["materialNote"] = note
                notes[note] = None
                unassigned.add(slot.name[:512])
    if notes:
        result["materialNotes"] = list(notes)
        for issue in result["textureIssues"]:
            if issue["name"] in unassigned and issue["reason"] == "unresolved":
                issue["reason"] = "unassigned"
    result.update(prefabName=root.peek_name(),nodeCount=len(nodes))
    if any(not draw.node.active or not draw.renderer.m_Enabled for draw in draws):
        result["inactivePreview"] = True
    if any(draw.obj.type.name=="ParticleSystemRenderer" for draw in draws):
        result["particleMeshes"] = True
    return result


def armature(source,archive,name,index):
    catalog,_,_,draws = _scene(source,archive,name,index)
    for draw in draws:
        if draw.obj.type.name=="SkinnedMeshRenderer":
            value = draw.armature(catalog,draw.mesh.read())
            if value is not None and np.allclose(catalog.parents[object_key(value.root)],np.eye(4),atol=.00001):
                return value
    return None


def data_rows(source,archive,name,index):
    from donor_unity_prefab_catalog import variant_link
    catalog,root,nodes,draws = _scene(source,archive,name,index)
    link = variant_link(catalog,index,root) if not name.startswith("unity/") else None
    if link and not draws:
        catalog,root,nodes,draws = _scene(source,archive,link,index)
        if not draws:
            link = None
    inactive = any(not d.node.active or not d.renderer.m_Enabled for d in draws)
    yield record(root.path_id,"PrefabVariant",root.byte_start,root.peek_name(),
                 fields(dict(nodes=len(nodes),renderers=len(draws),cab=root.assets_file.name,
                             inactivePreview=inactive)),link)
    for node in nodes:
        go = node.obj
        owner = catalog.link(go)
        props = dict(active=node.active,components=list(node.components),matrix=node.world.tolist())
        yield record(go.path_id,"GameObject",go.byte_start,node.path,fields(props),
                     owner["path"] if owner else "")
        for kind in ("Light","ReflectionProbe","ParticleSystemRenderer"):
            component = node.components.get(kind)
            if component:
                ref = catalog.link(component)
                yield record(component.path_id,kind,component.byte_start,node.path+" · "+kind,
                             fields(component.read_typetree()),ref["path"] if ref else "")
    for draw in draws:
        mesh = draw.mesh
        source_mesh = catalog.link(mesh)
        rows = list(draw.slots(catalog))
        yield record(mesh.path_id,draw.obj.type.name,mesh.byte_start,draw.node.path,
                     fields(dict(mesh=mesh.peek_name(),materials=rows)),source_mesh["path"] if source_mesh else "")

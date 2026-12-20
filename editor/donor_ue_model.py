"""Build the common model preview payload from UE4 mesh and material exports."""
import base64

import numpy as np

from donor_gbin import require
from donor_ue_core import MESHES, MATERIALS, read_package, reference, select
from donor_ue_bake import compatible, preview_view
from donor_ue_material import Surface, diffuse, material_key, surface
from donor_ue_mesh import decode


def _binary(array, dtype):
    return base64.b64encode(np.asarray(array,dtype=dtype).tobytes()).decode("ascii")


def _rig(mesh):
    # The Y/Z axis swap has negative determinant. Rotate the vector component
    # of each quaternion with the corresponding sign change.
    pose = mesh.pose
    return dict(names=mesh.bones,parents=mesh.parents,skeleton=mesh.skeleton,
                positions=_binary(pose[:,[4,6,5]]*.01,"<f4"),
                rotations=_binary(pose[:,[0,2,1,3]]*[-1,-1,-1,1],"<f4"),
                scales=_binary(pose[:,[7,9,8]],"<f4"),influences=mesh.joints.shape[1],
                joints=_binary(mesh.joints,"<u2"),weights=_binary(mesh.weights,"u1"))


def material_slots(source, mesh, overrides=()):
    slots = {}
    for i in mesh.view["parts"]:
        value = overrides[i] if i<len(overrides) and overrides[i] not in ("None",None) else mesh.materials[i]
        if value in ("None",None):
            from donor_ue_colour import engine_default
            slots[i] = engine_default(source) or surface(source,None)
        else:
            slots[i] = value if isinstance(value,Surface) else surface(source,reference(source,value))
    return compatible(mesh,slots)


def slot_rows(mesh, materials):
    return [dict(name=mat.label,triangles=len(mesh.view["parts"][slot]),
                 images=[image["path"] for image in mat.maps]) for slot,mat in materials.items()]


def render(source, models, *, limit=1024, include_rig=False):
    """models contains (name, Mesh, slot->Surface, optional Nx4x4 instances)."""
    from donor_model import pack
    objects,images = [],{}
    for name,mesh,materials,_ in models:
        refs = {}
        for i,material in materials.items():
            key = material_key(material)
            if key not in images:
                images[key] = diffuse(source,material,limit)
            refs[i] = key
        objects.append((name,preview_view(mesh,materials),refs))
    result = pack(objects,images)
    notes = {}
    for payload,(name,mesh,materials,instances) in zip(result["meshes"],models):
        payload["node"] = name
        if instances is not None:
            data = np.asarray(instances,dtype="<f4")
            require(data.ndim==3 and data.shape[1:]==(4,4) and 0<len(data)<=100000
                    and np.isfinite(data).all(), "UE4 instances")
            payload["instances"] = _binary(data,"<f4")
        if include_rig and mesh.bones:
            payload["sourceRig"] = _rig(mesh)
        for i,part in zip(mesh.view["parts"],payload["parts"]):
            material = materials[i]
            part.update(sourcePart=material.label,sourceMaps=list(material.maps),outline=material.outline)
            if material.note:
                part["materialNote"] = material.note
                notes[material.note] = None
    if notes:
        result["materialNotes"] = list(notes)
    return result


def _meshes(source,pkg,obj,name,index):
    from donor_ue_world import COMPONENTS, models, choices
    extra = choices(pkg,index).get(name) if obj and obj.kind in COMPONENTS|MESHES else None
    if extra and extra.kind in ("Foliage","LevelMeshes"):
        yield from models(source,pkg,extra)
        return
    if (obj and obj.kind=="World") or (obj is None and any(o.kind=="World" for o in pkg.exports)):
        yield from models(source,pkg)
        return
    require(obj is None or obj.kind in MESHES, "UE4 mesh export")
    items = [obj] if obj else [o for o in pkg.exports if o.kind in MESHES]
    require(items, "UE4 model")
    for entry in items:
        mesh = decode(pkg,entry,extra.level if extra else 0)
        label = entry.name+(f" LOD{extra.level}" if extra else "")
        yield label,mesh,material_slots(source,mesh),None


def slots(source,archive,name,index):
    from donor_ue_core import path_for
    pkg,obj,_ = select(source,archive,name,index)
    if obj is None and not any(o.kind in MESHES for o in pkg.exports):
        obj = next((o for o in pkg.exports if o.kind in MATERIALS),None)
    if obj and obj.kind in MATERIALS:
        mat = surface(source,path_for(source,index))
        return [dict(name=mat.label,triangles=0,images=[image["path"] for image in mat.maps])]
    result = []
    for _,mesh,materials,_ in _meshes(source,pkg,obj,name,index):
        result.extend(slot_rows(mesh,materials))
    return result


def embedded_model(source,archive,name,index,*,include_rig=False):
    pkg,obj,_ = select(source,archive,name,index)
    models = list(_meshes(source,pkg,obj,name,index))
    return render(source,models,limit=256 if len(models)>16 else 1024,include_rig=include_rig)

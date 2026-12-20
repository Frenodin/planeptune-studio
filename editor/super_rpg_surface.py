"""Resolve Super RPG stage meshes through their own MeshFilter and MeshRenderer."""
import numpy as np

from super_rpg import check, material_texture, texture


def _placements(objects, mesh_id):
    """Match both components on the same local GameObject. IDs repeat in other files."""
    owners = set()
    for obj in objects.values():
        if obj.type.name == "MeshFilter":
            f = obj.read()
            if (not f.m_Mesh.file_id and f.m_Mesh.path_id == mesh_id
                    and not f.m_GameObject.file_id and f.m_GameObject.path_id):
                owners.add(f.m_GameObject.path_id)
    matches = []
    for obj in objects.values():
        if obj.type.name == "MeshRenderer":
            value = obj.read()
            go = value.m_GameObject
            if (not go.file_id and go.path_id in owners and value.m_Enabled
                    and value.m_Materials and all(p.path_id for p in value.m_Materials)):
                matches.append((go.path_id, obj.path_id, value.m_Materials))
    check(len(matches) <= 256, "stage placement count")
    return sorted(matches)


def _placement(objects, owner):
    from map_detail import matrices
    go = objects[owner].read()
    pointer = go.m_Component[0].component
    rows = []
    seen = set()
    while pointer.path_id:
        check(not pointer.file_id and pointer.path_id not in seen and len(seen) < 128, "stage hierarchy")
        seen.add(pointer.path_id)
        obj = objects[pointer.path_id]
        check(obj.type.name == "Transform", "stage transform")
        transform = obj.read()
        check(not transform.m_GameObject.file_id, "stage object")
        q = transform.m_LocalRotation
        s = transform.m_LocalScale
        rows.append((q.x, q.y, q.z, q.w, 0, 0, 0, s.x, s.y, s.z))
        pointer = transform.m_Father
    check(rows, "stage root")
    rotation = np.eye(3)
    for matrix in matrices(np.array(rows)):
        rotation = matrix[:3, :3] @ rotation
    return objects[transform.m_GameObject.path_id].peek_name(), rotation


def stage(source, entry, use=None):
    """Keep authored orientation, UVs and material. Center the chosen placement for orbit."""
    from UnityPy.helpers.MeshHelper import MeshHandler
    from classic_world import png
    from donor_model import single
    obj = source.obj(entry.archive, entry.path_id)
    mesh = MeshHandler(obj.read())
    mesh.process()
    vertices = np.asarray(mesh.m_Vertices)[:, :3]
    uv = np.asarray(mesh.m_UV0)[:, :2] if mesh.m_UV0 else np.zeros((len(vertices), 2))
    parts = {str(i): np.asarray(v).reshape(-1, 3) for i, v in enumerate(mesh.get_triangles()) if len(v)}
    objects = obj.assets_file.objects
    choices, selected = [], None
    for owner, renderer, materials in _placements(objects, entry.path_id):
        label, orientation = _placement(objects, owner)
        choices.append(dict(id=renderer, name=label))
        if (use is None and selected is None) or use == renderer:
            selected = orientation, materials
    if selected is None:
        check(use is None, "unknown stage placement")
        return single(dict(vertices=vertices, uv=uv, parts=parts), {})
    orientation, materials = selected
    images, info = {}, {}
    for key in parts:
        check(int(key) < len(materials), "stage material slot")
        ptr = materials[int(key)]
        arc, ident = source.ref(entry.archive, ptr.file_id, ptr.path_id)
        mat = source.obj(arc, ident)
        check(mat.type.name == "Material", "stage material")
        ref = material_texture(source, arc, mat)
        record = source.by_id(*ref)
        check(record.kind == "Texture2D", "stage colour")
        images[key] = png(texture(source, *ref), limit=2048)
        info[key] = mat.peek_name(), record
    # Unity UVs start at the bottom. Our decoded PNG and the orbit view start at the top.
    uv = np.column_stack((uv[:, 0], 1 - uv[:, 1]))
    points = vertices @ orientation.T
    points[:, 2] *= -1
    result = single(dict(vertices=points, uv=uv, parts=parts), images)
    result["sourcePlacements"] = choices
    for part in result["meshes"][0]["parts"]:
        name, image = info[part["sourcePart"]]
        part.update(sourcePart=name, sourceMaps=[dict(game=20, path=image.name, archive=image.archive,
                                                     index=image.index, role="colour", original=name)])
    return result

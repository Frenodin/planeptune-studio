"""Read the evaluated rest mesh inside Blender. All outputs live in the job directory."""
import bpy
import numpy as np


def material(mat, folder, index):
    if not mat:
        raise ValueError("Material slot is empty")
    rgba = list(mat.diffuse_color)
    if mat.use_nodes:
        nodes = mat.node_tree.nodes
        output = next((n for n in nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
        links = output.inputs["Surface"].links if output else []
        if not links or links[0].from_node.type != "BSDF_PRINCIPLED":
            raise ValueError(mat.name + " · use Principled BSDF")
        socket = links[0].from_node.inputs["Base Color"]
        rgba = list(socket.default_value)
        if socket.is_linked:
            node = socket.links[0].from_node
            if (node.type != "TEX_IMAGE" or socket.links[0].from_socket.name != "Color"
                    or not node.image or node.image.size[0] == 0):
                raise ValueError(mat.name + " · missing Base Color image or unsupported nodes")
            if node.inputs["Vector"].is_linked and node.inputs["Vector"].links[0].from_node.type != "UVMAP":
                raise ValueError(mat.name + " · bake UV mapping first")
            image = node.image
            if max(image.size) > 16384 or image.source not in ("FILE", "GENERATED"):
                raise ValueError(image.name + " · image size / source")
            # Save a copy, so repeated materials keep the original file and colour settings.
            image.save(filepath=str(folder / f"m{index}.png"), save_copy=True)
            return dict(name=mat.name, image=image.name, size=list(image.size),
                        uv=node.inputs["Vector"].links[0].from_node.uv_map if node.inputs["Vector"].is_linked else "")
    return dict(name=mat.name, color=rgba)


def extract(scene, objects, folder):
    links = []
    for obj in objects:
        mods = [m for m in obj.modifiers if m.type == "ARMATURE" and m.show_viewport]
        if len(mods) != 1 or not mods[0].object or not mods[0].use_vertex_groups or mods[0].vertex_group:
            raise ValueError(obj.name + " · expected one Armature modifier with vertex groups")
        links.append(mods[0].object)
    if len(set(links)) != 1:
        raise ValueError("Use one shared armature")
    rig = links[0]
    rig.data.pose_position = "REST"
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    bones = list(rig.data.bones)
    if not 1 <= len(bones) <= 512:
        raise ValueError("Expected 1–512 bones")
    index = {b.name: i for i, b in enumerate(bones)}
    names = [b.name for b in bones]
    parents = [index[b.parent.name] if b.parent else -1 for b in bones]
    world = [np.asarray(rig.matrix_world @ b.matrix_local).tolist() for b in bones]
    materials, ids, errors = [], {}, []
    vertices, triangles, counts = [], [], []
    total = unweighted = reduced = normalized = 0
    peak = 0
    for ob in objects:
        obj = ob.evaluated_get(graph)
        mesh = obj.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
        mesh.calc_loop_triangles()
        if not mesh.loop_triangles:
            obj.to_mesh_clear()
            continue
        total += len(mesh.loop_triangles)
        if total > 850000:
            raise ValueError("850000 triangles")
        matrix = np.asarray(obj.matrix_world)
        linear = matrix[:3, :3]
        normal_basis = np.linalg.inv(linear)
        reverse = np.linalg.det(linear) < 0
        groups = {g.index: index[g.name] for g in obj.vertex_groups
                  if g.name in index and bones[index[g.name]].use_deform}
        uv = mesh.uv_layers.active
        weights, cache, slots = {}, {}, {}
        missing = []
        for tri in mesh.loop_triangles:
            slot = tri.material_index
            if slot not in slots:
                mat = obj.material_slots[slot].material if slot < len(obj.material_slots) else None
                if not mat:
                    raise ValueError(ob.name + " · Material slot is empty")
                if mat not in ids:
                    ids[mat] = len(materials)
                    materials.append(material(mat, folder, len(materials)))
                slots[slot] = ids[mat]
            mid = slots[slot]
            info = materials[mid]
            layer = mesh.uv_layers.get(info["uv"]) if info.get("uv") else uv
            if not layer and info.get("image"):
                raise ValueError(ob.name + " · " + info["name"] + " · missing UV")
            face = [mid]
            for li in tri.loops:
                vi = mesh.loops[li].vertex_index
                v = mesh.vertices[vi]
                if vi not in weights:
                    pairs = sorted(((g.weight, groups[g.group]) for g in v.groups
                                    if g.group in groups and g.weight > 0), reverse=True)
                    peak = max(peak, len(pairs))
                    reduced += len(pairs) > 4
                    kept = pairs[:4]
                    value = sum(w for w, _ in kept)
                    if not value:
                        unweighted += 1
                        if len(missing) < 6:
                            missing.append(str(vi))
                        value = 1.
                    elif abs(value - 1) > .0001:
                        normalized += 1
                    kept += [(0., 0)] * (4 - len(kept))
                    weights[vi] = [j for _, j in kept] + [w / value for w, _ in kept]
                normal = tuple(mesh.corner_normals[li].vector)
                tex = tuple(layer.data[li].uv) if layer else (0., 0.)
                key = (vi, normal, tex)
                if key not in cache:
                    if len(vertices) >= 250000:
                        raise ValueError("250000 split vertices")
                    cache[key] = len(vertices)
                    n = np.asarray(normal) @ normal_basis
                    p = linear @ np.asarray(v.co) + matrix[:3, 3]
                    vertices.append([*p, *(n / max(np.linalg.norm(n), 1e-10)), *tex, *weights[vi]])
                face.append(cache[key])
            if reverse:
                face[1:] = face[:0:-1]
            triangles.append(face)
        if missing:
            errors.append(ob.name + " · #" + ", #".join(missing))
        counts.append(dict(name=ob.name, vertices=len(weights), triangles=len(mesh.loop_triangles)))
        obj.to_mesh_clear()
    if not vertices or len(materials) > 127:
        raise ValueError("Empty mesh or > 127 materials")
    np.asarray(vertices, "<f4").tofile(folder / "hero.vtx")
    np.asarray(triangles, "<i4").tofile(folder / "hero.idx")
    return dict(armature=rig.name, names=names, parents=parents, rest=world,
                unit=scene.unit_settings.scale_length if scene.unit_settings.system != 'NONE' else 1.,
                materials=materials, parts=counts, unweighted=unweighted, reduced=reduced,
                normalized=normalized, peak=peak, problems=errors)

"""Read the visible meshes and diffuse textures below one indexed Unity prefab."""
import argparse
import base64
import io
import json
import hashlib
import os
import sys
from pathlib import Path

from catalog import game_assets
from editor_text import tr
from stand import MOD,TOOLS,RESOURCE_CACHE

sys.path.insert(0, str(TOOLS))
import numpy as np
from PIL import Image
from UnityPy.helpers.MeshHelper import MeshHandler


def binary(values, dtype):
    return base64.b64encode(np.asarray(values, dtype=dtype).tobytes()).decode("ascii")


def opaque_hair(mat):
    """Use RGB for opaque toon hair. Uni stores a mask in the diffuse alpha."""
    if not mat.m_Name.lower().endswith(("_m_hair", "_m_hair_front")):
        return False
    values = dict(mat.m_SavedProperties.m_Floats)
    return (values.get("_SurfaceType") == 0 and values.get("_TransparentEnabled") == 0
            and values.get("_AlphaCutoffEnable") == 0 and values.get("_ClippingMode") == 0
            and values.get("_SrcBlend") == 1 and values.get("_DstBlend") == 0
            and values.get("_ZWrite") == 1 and mat.m_CustomRenderQueue < 2450
            and "_IS_TRANSCLIPPING_OFF" in (mat.m_ShaderKeywords or "").split())


def texture_png(reference, size, *, opaque=False):
    image = reference.read().image.convert("RGBA")
    if opaque:
        # Do this before resampling. With zero alpha a premultiplied thumbnail
        # loses the underlying hair colour even if opacity is restored later.
        image.putalpha(255)
    image.thumbnail((size, size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def local_matrix(transform):
    q, p, s = transform.m_LocalRotation, transform.m_LocalPosition, transform.m_LocalScale
    x, y, z, w = q.x, q.y, q.z, q.w
    basis = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                      [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                      [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
    matrix = np.eye(4)
    matrix[:3, :3] = basis * (s.x, s.y, s.z)
    matrix[:3, 3] = (p.x, p.y, p.z)
    return matrix


def prefab_transform(assets, asset):
    _, root = assets.asset(asset, "GameObject")
    return next(c.component.read() for c in root.read().m_Component if c.component.type.name == "Transform")


def socket_offsets(assets, prefab, wanted):
    found = {}

    def visit(transform, parent_name):
        obj = transform.m_GameObject.read()
        if not obj.m_IsActive:
            return
        if obj.m_Name in wanted:
            found[obj.m_Name] = (parent_name, transform)
        for child in transform.m_Children:
            visit(child.read(), obj.m_Name)

    visit(prefab_transform(assets, prefab), None)
    return found


# Model payloads include geometry, maps and original material thumbnails. Cache only
# complete editor previews, never the transient renders used while building atlases.
PREVIEW_LIMIT = 128 * 1024**2
PREVIEW_ROOT = RESOURCE_CACHE / "ModelCache"
PREVIEW_VERSION = 4

def _preview_key(assets, request):
    from material_editor import project_file
    from catalog import sha
    if request[2]:
        from native_clip import PROJECT
        if PROJECT.exists():return None  # native_clip.preview must rebuild its working bundles
    project=project_file()
    db=Path(assets.db.execute("pragma database_list").fetchone()[2])
    s=db.stat()
    key=[PREVIEW_VERSION, str(assets.game.resolve()),str(db),s.st_size,s.st_mtime_ns,s.st_ino,
         os.environ.get("SVS_EDITOR_LANG"),str(project.resolve()),sha(project) if project.is_file() else None,request]
    return hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()

def _load_preview(assets,key):
    path=PREVIEW_ROOT/(key+".svspreview")
    try:
        if path.stat().st_size>PREVIEW_LIMIT:return None
        with path.open("rb") as stream:
            checksum=stream.read(32)
            content=stream.read(PREVIEW_LIMIT+1)
        if hashlib.sha256(content).digest()!=checksum:return None
        record=json.loads(content)
        if record["key"]!=key or not record["sources"] or not record["scene"]["meshes"]:return None
        for rel in record["sources"]:
            row=assets.db.execute("select sha256 from containers where path=?",(rel,)).fetchone()
            if row is None:return None
            assets.checked_bundle(rel,row[0])
        os.utime(path,None)
        return record["scene"]
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        return None

def _save_preview(assets,key,scene):
    if not assets.verified or "animationError" in scene or "materialError" in scene:return
    try:
        sources=sorted(p.relative_to(assets.game).as_posix() for p in assets.verified)
        payload=json.dumps(dict(key=key,sources=sources,scene=scene),separators=(",",":"),ensure_ascii=False).encode()
        size=32+len(payload)
        if size>PREVIEW_LIMIT:return
        PREVIEW_ROOT.mkdir(parents=True,exist_ok=True)
        import msvcrt
        # A concurrent reader may render without waiting for another cache writer.
        with (PREVIEW_ROOT/"write.lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            tmp=PREVIEW_ROOT/"building.tmp"
            path=PREVIEW_ROOT/(key+".svspreview")
            tmp.unlink(missing_ok=True)
            entries=sorted((f.stat().st_mtime_ns,f.stat().st_size,f) for f in PREVIEW_ROOT.glob("*.svspreview"))
            used=sum(n for _,n,f in entries)
            for _,n,f in entries:
                if used+size<=PREVIEW_LIMIT:break
                f.unlink()
                used-=n
            try:
                with tmp.open("xb") as out:
                    out.write(hashlib.sha256(payload).digest())
                    out.write(payload)
                tmp.replace(path)
            finally:tmp.unlink(missing_ok=True)
    except (OSError,ValueError,TypeError):
        pass  # read-only, busy or full cache must not prevent opening a model


def geometry(game, asset, mounts=(), animations=False, materials=False, saved_appearance=False, try_on=None):
    with game_assets(game) as assets:
        key=None
        if materials or saved_appearance:
            request=[asset,list(mounts),animations,materials,saved_appearance,try_on]
            mounts=request[1]
            try:key=_preview_key(assets,request)
            except OSError:pass
            if key:
                cached=_load_preview(assets,key)
                if cached is not None:return cached
        if try_on is not None:
            from fitting import resolve_outfit
            outfit = resolve_outfit(assets, asset, *try_on)
            scene=assembled(assets, outfit["body"], outfit["parts"], animations, materials, saved_appearance, outfit)
        else:
            scene=assembled(assets, asset, mounts, animations, materials, saved_appearance)
        if key:
            try:
                if _preview_key(assets,request)==key:_save_preview(assets,key,scene)
            except OSError:pass
        return scene


def assembled(assets, asset, mounts, animations=False, materials=False, saved_appearance=False, outfit=None, *, processor=False):
    textures, meshes = {}, []
    mesh_keys = []
    mounts = [p if isinstance(p, dict) else dict(socket=p[0], asset=p[1]) for p in mounts]
    wanted = {p["socket"] for p in mounts}
    reference = outfit.get("socketReference") if outfit else None
    offsets = socket_offsets(assets, reference, {p["socket"] for p in mounts if p.get("slot") == "accessory"}) if reference else {}
    wanted.update(bone for bone, _ in offsets.values())
    targets, attached, motion_mounts = {}, [], []
    prefix = ""
    source = asset
    inspector = None
    saved = {}
    project_error = None
    if materials or saved_appearance:
        from material_editor import MaterialReader, checked_values, document, imported_image, project_file, compose, material_revision
        try:
            project = document(project_file())
            saved = project["materials"]
        except (ValueError, OSError) as exc:
            project = {"materials": {}}
            project_error = str(exc)
        if materials or saved:
            inspector = MaterialReader(assets, thumbnails=materials)

    def material_texture(material):
        if not material.path_id:
            return ""
        mat = material.read()
        props = dict(mat.m_SavedProperties.m_TexEnvs)
        for key in ("_MainTex", "_BaseMap", "_BaseColorMap"):
            prop = props.get(key)
            if not prop or not prop.m_Texture.path_id:
                continue
            ref = prop.m_Texture
            opaque = opaque_hair(mat)
            # Other materials can reuse this texture with different blending.
            texture_id = ("opaque/" if opaque else "") + f"{source}/{ref.file_id}/{ref.path_id}"
            if texture_id not in textures:
                textures[texture_id] = texture_png(ref, 512, opaque=opaque)
            return texture_id
        return ""

    def append(mesh_ptr, renderer, matrix, key):
        if not mesh_ptr.path_id or not renderer.m_Enabled:
            return
        mesh = mesh_ptr.read()
        handler = MeshHandler(mesh)
        handler.process()
        if not handler.m_Vertices:
            return
        vertices = np.asarray(handler.m_Vertices) @ matrix[:3, :3].T + matrix[:3, 3]
        vertices[:, 0] *= -1
        uv = np.array(handler.m_UV0) if handler.m_UV0 else np.zeros((len(vertices), 2))
        uv[:, 1] = 1 - uv[:, 1]
        parts = []
        for i, triangles in enumerate(handler.get_triangles()):
            if not triangles:
                continue
            ptr = renderer.m_Materials[i] if i < len(renderer.m_Materials) else None
            tex = material_texture(ptr) if ptr is not None else ""
            part = dict(indices=binary(np.asarray(triangles)[:, ::-1], "<i4"), texture=tex)
            if processor or (outfit is not None and prefix and socket.startswith("LOC_T")):
                from look_glow import emission
                mask = emission(ptr)
                if mask is not None:
                    part["emission"] = texture_png(mask, 256)
            if inspector and ptr is not None and ptr.path_id:
                obj = ptr.deref()
                material_key = inspector.key(obj)
                if materials:
                    part["material"] = material_key
                elif material_key in saved:
                    display_key = "material/" + material_key
                    if display_key not in textures:
                        info = inspector.describe(obj)
                        edits = checked_values(info, saved[material_key])
                        native_tint = next((f["values"] for f in info["fields"] if f["key"] == info["baseColor"]), [1]*4)
                        tint = edits.get(info["baseColor"], {}).get("values", native_tint)
                        replacement = edits.get(info["baseTexture"])
                        if replacement:
                            image = imported_image(replacement)
                            image.thumbnail((512, 512), Image.Resampling.LANCZOS)
                        elif tex:
                            image = Image.open(io.BytesIO(base64.b64decode(textures[tex]))).convert("RGBA")
                        else:
                            image = Image.new("RGBA", (1, 1), "white")
                        lut = [min(255, max(0, round(b*c))) for c in tint for b in range(256)]
                        png = io.BytesIO()
                        image.point(lut).save(png, "PNG")
                        textures[display_key] = base64.b64encode(png.getvalue()).decode("ascii")
                    part["texture"] = display_key
            parts.append(part)
        if materials:
            for i, ptr in enumerate(renderer.m_Materials):
                if ptr.path_id:
                    inspector.describe(ptr.deref())["uses"].append(f"{key[2:]} [{i}]")
        if parts:
            meshes.append(dict(positions=binary(vertices, "<f4"), uv=binary(uv, "<f4"), parts=parts, node=key))
            if animations:
                mesh_keys.append(key)
                if key.startswith("s:") and handler.m_BoneIndices is not None:
                    # Inverse binds are defined in the mesh coordinate system.
                    bind=np.asarray([[[getattr(b,"e%d%d"%(r,c)) for c in range(4)] for r in range(4)] for b in mesh.m_BindPose])
                    indices=np.asarray(handler.m_BoneIndices)
                    weights=handler.m_BoneWeights
                    # Unity omits BlendWeight on rigidly bound vertices (one BlendIndex).
                    if indices.shape==(len(vertices),1) and weights is None:
                        weights=np.ones_like(indices)
                    if (len(bind) and abs(np.linalg.det(matrix))>1.e-10 and indices.ndim==2 and
                            1<=indices.shape[1]<=4 and indices.shape==np.shape(weights)):
                        padding=((0,0),(0,4-indices.shape[1]))
                        meshes[-1]["rig"]=json.dumps(dict(indices=binary(np.pad(indices,padding),"<u2"),
                            weights=binary(np.pad(weights,padding),"<f4"),bind=binary(bind@np.linalg.inv(matrix),"<f4")))

    def visit(transform, parent, collect, parent_path):
        obj = transform.m_GameObject.read()
        if not obj.m_IsActive:
            return
        path = ""
        if (animations or materials or mounts) and parent_path is not None:
            path = f"{parent_path}/{obj.m_Name}" if parent_path else obj.m_Name
        matrix = parent @ local_matrix(transform)
        if collect and obj.m_Name in wanted:
            targets.setdefault(obj.m_Name, []).append((path, matrix))
        components = {c.component.type.name: c.component for c in obj.m_Component if c.component.path_id}
        if "SkinnedMeshRenderer" in components:
            renderer = components["SkinnedMeshRenderer"].read()
            append(renderer.m_Mesh, renderer, matrix, "s:" + prefix + path)
        if "MeshFilter" in components and "MeshRenderer" in components:
            append(components["MeshFilter"].read().m_Mesh, components["MeshRenderer"].read(), matrix, "m:" + prefix + path)
        for child in transform.m_Children:
            visit(child.read(), matrix, collect, path)

    def visit_prefab(path, matrix, collect):
        nonlocal source
        source = path
        visit(prefab_transform(assets, path), matrix, collect, None)

    visit_prefab(asset, np.eye(4), True)
    for part in mounts:
        socket, path = part["socket"], part["asset"]
        binding = dict(asset=path)
        bone = None
        if socket == "ROOT":
            parent, matrix = "", np.eye(4)
        elif socket in targets:
            (parent, matrix), = targets[socket]
        elif socket in offsets and offsets[socket][0] in targets:
            bone, local = offsets[socket]
            (parent, bone_matrix), = targets[bone]
            matrix = bone_matrix @ local_matrix(local)
            binding.update(position=[getattr(local.m_LocalPosition, k) for k in "xyz"],
                           rotation=[getattr(local.m_LocalRotation, k) for k in "xyzw"],
                           scale=[getattr(local.m_LocalScale, k) for k in "xyz"])
        elif socket in ("LOC_T10", "LOC_T11", "LOC_T12"):
            # Some HDD prefabs have fittings defined for optional sockets absent from the model.
            continue
        else:
            raise ValueError(f"{asset}: missing socket {socket}")
        binding["parent"] = parent
        prefix = f"~{len(motion_mounts)}/"
        motion_mounts.append(binding)
        first = len(meshes)
        visit_prefab(path, matrix, False)
        attached.append(dict(part, parent=parent, bone=bone, firstMesh=first, meshCount=len(meshes)-first,
                             mountMatrix=matrix.reshape(-1).tolist()))
    if not meshes:
        raise ValueError(tr("В выбранном префабе не найдено видимой геометрии.", "The selected prefab contains no visible geometry."))
    result = dict(meshes=meshes, textures=textures)
    if outfit is not None:
        result["outfit"] = dict(outfit, parts=attached)
    if materials:
        result.update(materials=list(inspector.materials.values()), maps=inspector.maps, project=str(project_file()))
        try:
            result["savedMaterials"] = len(saved)
            for entry in result["materials"]:
                edits = saved.get(entry["key"], {})
                entry["edits"] = checked_values(entry, edits)
                entry["revision"] = material_revision(project, entry["key"])
                stack = project.get("variants", {}).get(entry["key"])
                if stack is not None:
                    compose(stack, entry)
                    entry["stack"] = stack
        except (ValueError, OSError, TypeError, KeyError) as exc:
            project_error = str(exc)
            for entry in result["materials"]:
                entry["edits"] = {}
        if project_error:
            result["materialError"] = project_error
    if animations:
        from animation_source import animation_source
        try:
            result["animation"] = animation_source(assets,asset,mesh_keys,motion_mounts)
            if result["animation"]:
                from native_clip import preview
                preview(assets,result["animation"])
        except (ValueError, OSError) as exc:
            result.pop("animation",None)
            result["animationError"] = str(exc)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--asset", required=True)
    parser.add_argument("--animations", action="store_true")
    parser.add_argument("--materials", action="store_true")
    parser.add_argument("--saved-appearance", action="store_true")
    parser.add_argument("--mount", nargs=2, action="append", default=[], metavar=("SOCKET", "ASSET"))
    parser.add_argument("--try-on", nargs=5, type=int, metavar=("HERO", "WEAPON", "COSTUME", "ACCESSORY", "HDD_PARTS"))
    args = parser.parse_args()
    try:
        print(json.dumps(geometry(args.game, args.asset, args.mount, args.animations, args.materials, args.saved_appearance, args.try_on), separators=(",", ":")))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

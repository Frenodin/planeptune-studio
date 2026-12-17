"""Read original scene components on demand. Never follow unverified external paths."""
import json
from pathlib import PurePosixPath

from map_detail import scene_source


def references(value, field=""):
    if isinstance(value, dict):
        if "m_FileID" in value and "m_PathID" in value:
            if value["m_PathID"]:
                yield field, value["m_FileID"], value["m_PathID"]
        else:
            for k, item in value.items():
                yield from references(item, f"{field}.{k}" if field else k)
    elif isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            yield from references(item, f"{field}[{i}]")


def components(a, map_id, request):
    prefab = request.get("prefab")
    if prefab:
        if not prefab.startswith("Assets/") or not prefab.lower().endswith(".prefab"):
            raise ValueError("GameObject · prefab")
        info, root = a.asset(prefab, "GameObject")
        asset, bundle = info["asset"], info["bundle"]
        members = a.open_bundle(a.game / bundle)
        scene = members[info["member"]]
    else:
        _, asset, bundle, container = scene_source(a, map_id)
        member, = [i for i, name in a.db.execute("select member,name from members where c=?", (container,))
                   if "." not in name]
        members = a.open_bundle(a.game / bundle)
        scene = members[member]
        root = scene.objects.get(request["id"])
    if root is None or root.type.name != "GameObject":
        raise ValueError("GameObject · PathID")
    files = {m.name: m for m in members if hasattr(m, "objects")}
    data = root.read_typetree()

    def resolve(field, file_id, pid):
        name = scene.name
        if file_id:
            name = (scene.externals[file_id-1].path if 1 <= file_id <= len(scene.externals)
                    else "FileID " + str(file_id))
        source = files.get(PurePosixPath(name).name)
        obj = source.objects.get(pid) if source else None
        kind = obj.type.name if obj else "PPtr"
        owner = 0
        label = kind
        if obj:
            try:
                if kind == "MonoScript":
                    label = obj.read().m_ClassName
                elif source is scene and not prefab:
                    if kind == "GameObject":
                        owner = pid
                    elif kind in ("Transform", "RectTransform", "MeshRenderer", "MeshFilter",
                                  "MeshCollider", "MonoBehaviour", "Light", "Camera", "BoxCollider"):
                        owner = obj.read_typetree()["m_GameObject"]["m_PathID"]
                    if owner:
                        label += " · " + scene.objects[owner].read_typetree()["m_Name"]
            except (ValueError, KeyError, AttributeError, IndexError, TypeError):
                owner = 0
        return dict(field=field, file=name, fileId=file_id, path=str(pid), label=label, owner=owner)

    items = []
    remaining = 1024 * 1024
    for part in data["m_Component"]:
        ptr = part["component"]
        pid = ptr["m_PathID"]
        obj = scene.objects.get(pid) if ptr["m_FileID"] == 0 else None
        kind = obj.type.name if obj else "PPtr"
        try:
            tree = obj.read_typetree() if obj else ptr
        except Exception as error:
            tree = {"decodeError": str(error), "bytes": obj.byte_size,
                    "hexPreview": obj.get_raw_data()[:4096].hex()}
        links = []
        for field, fid, target in references(tree):
            if len(links) >= 256:
                break
            links.append(resolve(field, fid, target))
        script = next((r["label"] for r in links if r["field"] == "m_Script"), "")
        text = json.dumps(tree, ensure_ascii=False, indent=2, default=str)
        size = min(len(text), remaining, 256 * 1024)
        remaining -= size
        items.append(dict(kind=kind, path=str(pid), links=links, fields=text[:size],
                          limited=size < len(text) or len(links) == 256,
                          title=(script if script and script != "PPtr" else kind) + "  #" + str(pid)))
    return dict(asset=asset, bundle=bundle, member=scene.name, path=str(root.path_id),
                name=data["m_Name"], parts=items)

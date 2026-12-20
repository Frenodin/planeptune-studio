"""Resolve Unity animation paths against the selected CAB, its avatar and local transforms."""
import re
from zlib import crc32

from donor_gbin import require


def _id(name):
    return crc32(name.encode("utf-8")) & 0xFFFFFFFF


_FIELDS = {_id(key):key for key in (
    "Value","Opacity","m_Value","m_Weight","m_IsActive","m_Enabled","m_Alpha","m_Sprite","m_FillAmount","m_Volume","m_Pitch","m_FieldOfView",
    "field of view","orthographic size","m_Color.r","m_Color.g","m_Color.b","m_Color.a","m_SizeDelta.x",
    "m_SizeDelta.y","m_AnchoredPosition.x","m_AnchoredPosition.y","m_Pivot.x","m_Pivot.y",
    "m_AnchorMin.x","m_AnchorMin.y","m_AnchorMax.x","m_AnchorMax.y","m_RaycastTarget","m_Interactable")}


def _local_paths(asset):
    """Match only known hierarchy names, never invent a path for an unresolved ID."""
    result = {}
    objects = asset.objects
    transforms = [o for o in objects.values() if o.type.name in ("Transform","RectTransform")]
    if len(transforms)>8192:
        return result
    ancestry = {}
    for obj in transforms:
        item = obj.read()
        owner = item.m_GameObject
        if not owner.path_id or owner.file_id or owner.path_id not in objects:
            continue
        name = objects[owner.path_id].peek_name()
        if not name:
            continue
        parent = item.m_Father
        ancestry[obj.path_id] = (name,parent.path_id if parent and not parent.file_id else 0)
    for ident in ancestry:
        path = ""
        seen = set()
        while ident in ancestry:
            require(ident not in seen and len(seen)<256, "Unity transform cycle")
            seen.add(ident)
            name,ident = ancestry[ident]
            path = name+"/"+path if path else name
            code = _id(path)
            result[code] = path
    return result


def _avatars(asset):
    result = {}
    for obj in asset.objects.values():
        if obj.type.name=="Avatar":
            result.update(obj.read().m_TOS or ())
    return result


def _sibling(catalog):
    """Regional clips and controller patches may omit CAB links to the original prefab."""
    from donor_unity_preview import _load
    source = catalog.source
    if source.game in (6,7):
        if catalog.pack not in source.packs:
            return
        path = source.packs[catalog.pack].name
        match = re.fullmatch(r"((?:chara|enemy|vehicle|monster)_\w+?)(__qual_\w+?)(?:__patch_\d+)?_assets_all\.bundle",path,re.I)
        if match:
            name = match[1]+"_deps"+match[2]+"_assets_all.bundle"
        elif path.startswith("event_chara_") and "__reg_" in path:
            name = path.split("__reg_",1)[0]+"_assets_all.bundle"
        else:
            return
        for key,p in source.packs.items():
            if p.name==name and key!=catalog.pack:
                yield from _load(source,key).assets
                return
    if source.game==19:
        match = re.fullmatch(r"(.*/chara_c\d+)_anim_[^/]+\.bundle",catalog.pack,re.I)
        if match:
            name = match[1]+"_deps__qual_low_assets_all.bundle"
            if name in source.files:
                yield from _load(source,name).assets


def _external(catalog,asset):
    """Only inspect the selected character's dependencies and named companion."""
    from donor_unity_preview import _load
    source = catalog.source
    if source.game in (6,7) and asset.externals:
        names = {e.name for e in asset.externals}
        for key in catalog.dependencies():
            path = source.packs[key].name.lower()
            if "deps" not in path or not path.startswith(("chara_","enemy_","vehicle_","monster_")):
                continue
            if key not in catalog.external:
                env = _load(source,key)
                catalog.external[key] = True
                catalog.assets.update((a.name,a) for a in env.assets)
            for name in names.intersection(catalog.assets):
                names.remove(name)
                yield catalog.assets[name]
    yield from _sibling(catalog)


def names(catalog,obj,bindings):
    asset = obj.assets_file
    current = getattr(asset,"_motion_paths",None)
    if current is None:
        current = {0:"Root"}
        current.update(_avatars(asset))
        asset._motion_paths = current
    wanted = {b.path for b in bindings if b.path}.difference(current)
    if wanted and catalog is not None and not hasattr(asset,"_motion_avatar_checked"):
        seen = set()
        for external in _external(catalog,asset):
            if external.name in seen:
                continue
            seen.add(external.name)
            current.update(_avatars(external))
            if not wanted.issubset(current):
                current.update(_local_paths(external))
            if wanted.issubset(current):
                break
        asset._motion_avatar_checked = True
    if wanted.difference(current) and not hasattr(asset,"_motion_local_checked"):
        # Resolve all local paths once for this selected file. Multiple clips
        # can refer to disjoint transforms in the same prefab.
        current.update(_local_paths(asset))
        asset._motion_local_checked = True
    return current


def binding_name(binding,paths):
    from UnityPy.enums import ClassIDType
    path = paths.get(binding.path) or f"#{binding.path:08X}"
    if binding.typeID==4 and binding.attribute in (1,2,3,4):
        return path
    if binding.typeID==95 and binding.customType==8:
        if 0<=binding.attribute<14:
            group,axis = divmod(binding.attribute,7)
            label = ("Motion","Root")[group]
            component = "T."+"xyz"[axis] if axis<3 else "Q."+"xyzw"[axis-3]
            return f"{label}{component} [{binding.attribute}]"
        return f"Humanoid [{binding.attribute}]"
    field = _FIELDS.get(binding.attribute,f"#{binding.attribute:08X}")
    return f"{path} · {ClassIDType(binding.typeID).name} · {field}"

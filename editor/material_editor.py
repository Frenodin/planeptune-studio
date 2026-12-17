"""Inspect indexed Unity materials and export a copy of each edited source bundle."""
import argparse
import base64
import hashlib
import io
import json
import math
import os
import sys
import tempfile
import uuid
from copy import copy
from datetime import datetime
from pathlib import Path

from catalog import GameAssets, game_assets
from editor import atomic
from editor_text import tr
from stand import BUILD, PROJECTS, export_folder, project_document


def project_file():
    return Path(os.environ.get("SVS_EDITOR_MATERIAL_PROJECT") or
                project_document(PROJECTS, "Materials", "Материалы", ".svsmaterials.json"))


def document(path):
    if not path.exists():
        return dict(format=1, build=BUILD, materials={})
    return expand_materials(json.loads(path.read_text("utf-8-sig")))


def compose(stack, info=None):
    """Last enabled layer for a property wins. A null edit restores the game value."""
    invalid = tr("Проверьте варианты и слои материала.", "Check the material variants and layers.")
    if not isinstance(stack, dict) or type(stack.get("active")) is not int:
        raise ValueError(invalid)
    items = stack.get("items")
    if not isinstance(items, list) or not 0 <= stack["active"] < len(items):
        raise ValueError(invalid)
    fields = {f["key"] for f in info["fields"]} if info else None
    names, result = set(), {}
    for i, variant in enumerate(items):
        if not isinstance(variant, dict) or not isinstance(variant.get("layers"), list):
            raise ValueError(invalid)
        name = variant.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 64 or name.casefold() in names:
            raise ValueError(invalid)
        names.add(name.casefold())
        for layer in variant["layers"]:
            if (not isinstance(layer, dict) or not isinstance(layer.get("field"), str)
                    or type(layer.get("enabled")) is not bool or "edit" not in layer):
                raise ValueError(invalid)
            field, edit = layer["field"], layer["edit"]
            if edit is not None and not isinstance(edit, dict):
                raise ValueError(invalid)
            if info:
                if field not in fields:
                    raise ValueError(invalid)
                if edit is not None:
                    # Validate disabled layers too, before they can be activated in the preview.
                    safe = checked_values(info, {field: edit})
                    if not safe:
                        raise ValueError(invalid)
                    layer["edit"] = edit = safe[field]
            if i == stack["active"] and layer["enabled"]:
                if edit is None:
                    result.pop(field, None)
                else:
                    result[field] = edit
    return result


def expand_materials(data):
    if (not isinstance(data, dict) or data.get("format") not in (1, 2) or data.get("build") != BUILD or
            not isinstance(data.get("materials"), dict)):
        raise ValueError(tr("Неизвестный формат проекта материалов.", "Unrecognized material project format."))
    stacks = data.get("variants", {})
    if not isinstance(stacks, dict) or bool(stacks) != (data["format"] == 2):
        raise ValueError("variants / format")
    for key, stack in stacks.items():
        if key in data["materials"]:
            raise ValueError("Duplicate material " + key)
        edits = compose(stack)
        if edits:
            data["materials"][key] = edits
    return data


def material_revision(doc, key):
    stack = doc.get("variants", {}).get(key)
    return revision(stack if stack is not None else doc["materials"].get(key, {}))


def revision(edits):
    content = json.dumps(edits, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(content).hexdigest()


def imported_image(value):
    from PIL import Image
    data = base64.b64decode(value["png"], validate=True)
    with Image.open(io.BytesIO(data)) as image:
        if image.format != "PNG" or max(image.size) > 8192:
            raise ValueError(tr("Выберите PNG размером до 8192 пикселей по стороне.",
                                "Select a PNG of up to 8192 pixels per side."))
        return image.convert("RGBA")


class MaterialReader:
    def __init__(self, assets, thumbnails=False):
        self.assets = assets
        self.thumbnails = thumbnails
        self.shaders = {}
        self.members = {}
        self.maps = {}
        self.textures = {}
        self.materials = {}

    def bundle(self, member):
        if member not in self.members:
            rows = self.assets.db.execute(
                "select c.path from members m join containers c on m.c=c.id where m.name=?",
                (member.name,)).fetchall()
            name = member.parent.name
            matching = [r[0] for r in rows if Path(r[0]).name == name]
            bundle, = matching or [r[0] for r in rows]
            self.members[member] = bundle
        return self.members[member]

    def shader(self, mat):
        ref = mat.m_Shader
        key = (ref.assetsfile.name, ref.file_id, ref.path_id)
        if key not in self.shaders:
            try:
                parsed = ref.read().m_ParsedForm
                self.shaders[key] = parsed.m_Name, {p.m_Name: p for p in parsed.m_PropInfo.m_Props}
            except (AttributeError, FileNotFoundError, KeyError, ValueError):
                self.shaders[key] = f"Shader #{ref.path_id}", {}
        return self.shaders[key]

    def texture(self, ptr):
        obj = ptr.deref()
        key = f"{obj.assets_file.name}/{obj.path_id}"
        if key not in self.textures:
            tex = obj.read()
            supported = obj.type.name == "Texture2D"
            self.textures[key] = dict(texture=key, textureName=tex.m_Name, pathID=str(obj.path_id),
                                      width=getattr(tex, "m_Width", 0), height=getattr(tex, "m_Height", 0),
                                      replaceable=supported)
            if self.thumbnails and supported:
                from model_preview import texture_png
                self.maps[key] = texture_png(ptr, 128)
        return self.textures[key]

    def key(self, obj):
        member = obj.assets_file
        return f"{self.bundle(member)}|{member.name}|{obj.path_id}"

    def describe(self, obj):
        member = obj.assets_file
        key = self.key(obj)
        if key in self.materials:
            return self.materials[key]
        mat = obj.read()
        shader, spec = self.shader(mat)
        fields = {}
        saved = mat.m_SavedProperties
        for name, env in saved.m_TexEnvs:
            if env.m_Texture.path_id and (not spec or name in spec):
                fields[name] = dict(key=name, kind="texture", **self.texture(env.m_Texture))
        for name, color in saved.m_Colors:
            if not spec or name in spec:
                kind = "vector" if name in spec and spec[name].m_Type == 1 else "color"
                fields[name] = dict(key=name, kind=kind, values=[getattr(color, c) for c in "rgba"])
        for group, kind in ((saved.m_Floats, "number"), (saved.m_Ints or (), "integer")):
            for name, value in group:
                if spec and name not in spec:
                    continue
                p = spec.get(name)
                field = dict(key=name, kind=kind, values=[value])
                if p and p.m_Type == 3:
                    field.update(low=p.m_DefValue_1_, high=p.m_DefValue_2_)
                fields[name] = field
        base_color = next((name for name in ("_BaseColor", "_Color") if name in fields), None)
        base_texture = next((name for name in ("_MainTex", "_BaseMap", "_BaseColorMap") if name in fields), None)
        priority = [base_color, base_texture]
        ordered = sorted(fields.values(), key=lambda f: (priority.index(f["key"]) if f["key"] in priority
                                                         else 2 if f["kind"] == "texture" else 3, f["key"]))
        result = dict(key=key, pathID=str(obj.path_id), member=member.name, bundle=self.bundle(member), name=mat.m_Name,
                      shader=shader, baseColor=base_color, baseTexture=base_texture, fields=ordered, uses=[])
        self.materials[key] = result
        return result

    def resolve(self, key):
        bundle, member, pid = key.split("|")
        row = self.assets.db.execute(
            "select c.sha256,m.member from containers c join members m on m.c=c.id join objects o "
            "on o.c=c.id and o.member=m.member where c.path=? and m.name=? and o.path_id=? and o.type='Material'",
            (bundle, member, int(pid))).fetchone()
        if row is None:
            raise ValueError(tr("Материал отсутствует в индексе игры.", "Material is missing from the game index."))
        path = self.assets.checked_bundle(bundle, row[0])
        obj = self.assets.open_bundle(path)[row[1]].objects[int(pid)]
        return obj, self.describe(obj)


def checked_values(material, changes):
    if not isinstance(changes, dict):
        raise ValueError(tr("Неизвестный формат правки материала.", "Unrecognized material edit format."))
    fields = {f["key"]: f for f in material["fields"]}
    result = {}
    for name, change in changes.items():
        field = fields.get(name)
        if field is None or not isinstance(change, dict):
            raise ValueError(tr("Неизвестное свойство материала", "Unknown material property") + " " + name)
        if field["kind"] == "texture":
            if not field["replaceable"] or not isinstance(change.get("name"), str):
                raise ValueError(tr("Этот слот не поддерживает замену PNG.", "This slot does not support PNG replacements."))
            imported_image(change)
            result[name] = dict(name=Path(change["name"]).name, png=change["png"])
            continue
        values = change.get("values")
        if (not isinstance(values, list) or len(values) != len(field["values"]) or
                any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 3.4028234e38 for v in values)):
            raise ValueError(tr("Недопустимое числовое значение", "Invalid numeric value") + " " + name)
        value = values[0]
        if field["kind"] == "integer" and (int(value) != value or not -2147483648 <= value <= 2147483647):
            raise ValueError(name)
        if "low" in field and not field["low"] <= value <= field["high"] and values != field["values"]:
            raise ValueError(f"{name} [{field['low']}, {field['high']}]")
        if values != field["values"]:
            result[name] = dict(values=values)
    return result


def save_changes(assets, path, request):
    import msvcrt
    reader = MaterialReader(assets)
    variants = request.get("variants", {})
    if not isinstance(variants, dict) or not variants.keys() <= request["changes"].keys():
        raise ValueError("variants")
    changes = {}
    for key, edits in request["changes"].items():
        info = reader.resolve(key)[1]
        changes[key] = checked_values(info, edits)
        if key in variants and compose(variants[key], info) != changes[key]:
            raise ValueError(tr("Вариант не совпадает с предпросмотром.", "Variant does not match preview."))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        try:
            doc = document(path)
            materials = doc["materials"]
            for key in changes:
                if material_revision(doc, key) != request["expected"][key] or (
                        key in doc.get("variants", {}) and key not in variants):
                    raise ValueError(tr("Материал уже изменён в другом окне. Откройте модель заново.",
                                        "This material changed in another window. Reopen the model."))
            for key, edits in changes.items():
                if edits:
                    materials[key] = edits
                else:
                    materials.pop(key, None)
            if variants:
                doc["format"] = 2
                doc.setdefault("variants", {}).update(variants)
            # Do not duplicate the resolved edits and their PNG data on disk.
            stored = dict(doc, materials={k: v for k, v in materials.items() if k not in doc.get("variants", {})})
            atomic(path, json.dumps(stored, ensure_ascii=False, indent=2, allow_nan=False).encode())
            return dict(revisions={k: material_revision(doc, k) for k in changes}, total=len(materials), path=str(path))
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def new_texture(member, original, value, seed):
    from UnityPy.enums import TextureFormat
    image = imported_image(value)
    # Give this slot its own native Texture2D so another material can keep using the source texture.
    template = original.deref()
    obj = copy(template)
    if template.assets_file is not member:
        local_type = next((i for i, t in enumerate(member.types) if t.class_id == template.class_id), None)
        if local_type is None:
            local_type = len(member.types)
            member.types.append(template.serialized_type)
        obj.type_id = local_type
        obj.serialized_type = member.types[local_type]
    obj.assets_file = member
    pid = int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "little") >> 1
    while not pid or pid in member.objects:
        pid += 1
    obj.path_id = pid
    tex = template.read()
    tex.set_image(image, TextureFormat.RGBA32, tex.m_MipCount or 1)
    tex.m_Name = Path(value["name"]).stem
    tex.m_StreamingMipmaps = False
    tex.set_object_reader(obj)
    tex.save()
    member.objects[pid] = obj
    return pid


def write_material(obj, info, edits):
    native = obj.read()
    tree = obj.read_typetree()
    props = tree["m_SavedProperties"]
    for group in ("m_Colors", "m_Floats", "m_Ints"):
        entries = props.get(group, [])
        for i, (name, old) in enumerate(entries):
            if name in edits:
                values = edits[name]["values"]
                value = dict(zip("rgba", values, strict=True)) if group == "m_Colors" else values[0]
                entries[i] = (name, int(value) if group == "m_Ints" else value)
    inserted = []
    slots = dict(native.m_SavedProperties.m_TexEnvs)
    for name, env in props["m_TexEnvs"]:
        if name in edits:
            pid = new_texture(obj.assets_file, slots[name].m_Texture, edits[name], info["key"] + "/" + name)
            env["m_Texture"] = dict(m_FileID=0, m_PathID=pid)
            inserted.append(pid)
    obj.save_typetree(tree)
    return inserted


def extend_preloads(member, additions):
    header = next(o for o in member.objects.values() if o.type.name == "AssetBundle")
    tree = header.read_typetree()
    table, prefix = [], [0]
    for ref in tree["m_PreloadTable"]:
        table.append(ref)
        if ref["m_FileID"] == 0:
            table.extend(dict(m_FileID=0, m_PathID=pid) for pid in additions.get(ref["m_PathID"], ()))
        prefix.append(len(table))
    for entry in [tree["m_MainAsset"], *(e for _, e in tree["m_Container"])]:
        start, size = entry["preloadIndex"], entry["preloadSize"]
        if start >= 0:
            entry["preloadIndex"], entry["preloadSize"] = prefix[start], prefix[start + size] - prefix[start]
    tree["m_PreloadTable"] = table
    header.save_typetree(tree)


def export_bundles(assets, path, expected=None):
    doc = document(path)
    if expected and any(material_revision(doc, key) != value for key, value in expected.items()):
        raise ValueError(tr("Материал уже изменён. Откройте модель заново.", "Material changed. Reopen the model."))
    materials = doc["materials"]
    if not materials:
        raise ValueError(tr("Сначала сохраните изменения материалов.", "Save material changes first."))
    bundles = {}
    for key, changes in materials.items():
        bundles.setdefault(key.split("|", 1)[0], {})[key] = changes
    directory = export_folder(path.parent / "Экспорт", "Materials")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        stage = Path(tmp) / "bundles"
        for entries in bundles.values():
            # Editing a serialized object mutates its containing file. Isolate that file
            # from catalogue reads and start every export from the verified original.
            reader = MaterialReader(GameAssets(assets.game, assets.db))
            additions = {}
            for key, changes in entries.items():
                obj, info = reader.resolve(key)
                inserted = write_material(obj, info, checked_values(info, changes))
                if inserted:
                    additions.setdefault(obj.assets_file, {})[obj.path_id] = inserted
            for member, inserts in additions.items():
                extend_preloads(member, inserts)
            out = stage / info["bundle"]
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(obj.assets_file.parent.save("lz4"))
        stage.rename(target)
    return dict(path=str(target), total=len(materials), bundles=sorted(bundles))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("save", "export", "export-checked"))
    parser.add_argument("--game", type=Path, required=True)
    args = parser.parse_args()
    try:
        with game_assets(args.game) as assets:
            result = (save_changes(assets, project_file(), json.load(sys.stdin)) if args.action == "save"
                      else export_bundles(assets, project_file(), json.load(sys.stdin)["expected"]
                                           if args.action == "export-checked" else None))
        if args.action=="save" and os.environ.get("SVS_STUDIO_ACTIVE"):
            from workspace import checkpoint
            checkpoint()
        print(json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

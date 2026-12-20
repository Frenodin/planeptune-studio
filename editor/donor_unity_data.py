"""Read the Unity object and database views for GMRE, Riders and both Switch games."""
import csv
import json
from pathlib import PurePosixPath
import re
from struct import unpack_from

from donor_gbin import require
from donor_structured import fields, record
from editor_text import tr


def _switch_file(source, key):
    from svs_switch import ACTOR_DIGESTS, DIGESTS, GEAR_DIGESTS
    pos, n = source.files[key]
    require(0 < n <= 256 << 20, "RomFS file")
    if key in DIGESTS or key in ACTOR_DIGESTS or key in GEAR_DIGESTS:
        return source.open(key)
    if source.loose:
        path = (source.path/key).resolve(strict=True)
        require(path.is_relative_to(source.path) and path.stat().st_size == n, "RomFS path")
        data = path.read_bytes()
    else:
        # Keep each read within the existing RomFS reader's 64 MiB limit.
        # Split a large bundle at actual block boundaries to avoid a backwards seek.
        import bisect
        with source.stream() as stream:
            chunks = []
            while n:
                size = n if n <= 64 << 20 else source.keys[bisect.bisect_right(source.keys, pos+(64 << 20))-1]-pos
                require(0 < size <= n, "RomFS block")
                chunks.append(source.read(stream, pos, size))
                pos += size
                n -= size
            data = b"".join(chunks)
    if key.endswith(".json"):
        return data
    return _load(data)


def _load(data):
    import UnityPy
    require(data.startswith(b"UnityFS\0"), "UnityFS")
    return UnityPy.load(data)


def _pc_bundle(source, ident):
    path = source.path(source.packs[ident])
    size = path.stat().st_size
    require(0 < size <= 256 << 20 and size == source.sizes[path.name], "Bundle size")
    return _load(path.read_bytes())


def local_items(files):
    """Read only the CABs present before resolving asset pointers.

    Iterating Environment.container can load another CAB while UnityPy walks
    its registry. Dependencies must not replace the selected local address.
    """
    for block in tuple(files):
        if not block.is_dependency:
            yield from block.container.items()


def _asset(source, name):
    """The catalog resolves a GUID in Riders and a full address in Game Maker."""
    ident = source.ids[name]
    env = _pc_bundle(source, source.links[ident][0])
    address = source.container_key(name)
    refs = [p for k,p in local_items(env.assets) if k == address and p.m_FileID == 0]
    require(refs, "Unity address")
    return [p.deref() for p in refs]


def _switch_bundle(source, key):
    if source.game == 18:
        return _switch_file(source, key)
    path = source.files[key].resolve(strict=True)
    require(path.is_relative_to(source.root), "RomFS path")
    source.record(key)
    return _load(path.read_bytes())


def _table(obj):
    """Read each serialized row with its own offset inside the CAB file."""
    from UnityPy.helpers import TypeTreeHelper as types
    from UnityPy.streams import EndianBinaryReader
    reader = EndianBinaryReader(obj.get_raw_data(), endian=obj.reader.endian)
    config = types.TypeTreeConfig(True, obj.assets_file, False)
    tree, rows = {}, []
    for node in obj.serialized_type.node.m_Children:
        if node.m_Name != "datas_":
            tree[node.m_Name] = types.read_value(node, reader, config)
            continue
        array, = node.m_Children
        require(array.m_Type == "Array" and len(array.m_Children) == 2, "Unity database")
        count = reader.read_int()
        require(0 <= count <= 50000, "Unity row count")
        for _ in range(count):
            at = reader.Position
            row = types.read_value(array.m_Children[1], reader, config)
            require(isinstance(row, dict) and at < reader.Position <= obj.byte_size, "Unity row")
            rows.append((obj.byte_start+at, row))
        if types.metaflag_is_aligned(array.m_MetaFlag) or types.metaflag_is_aligned(node.m_MetaFlag):
            reader.align_stream()
    require(reader.Position == obj.byte_size, "Unity database size")
    return tree, rows


def _database(obj):
    node = obj.serialized_type.node
    return obj.type.name == "MonoBehaviour" and node and any(n.m_Name == "datas_" for n in node.m_Children)


def _texts(row):
    return [f"{k.split('_')[0].removesuffix('Text').upper()}  {v}"
            for k,v in row.items() if isinstance(v, str) and v and k.lower().endswith(("text_", "text"))]


class _Translations:
    """Lookup by ID within the matching string bank, never by ordinal."""
    def __init__(self, source, objects):
        self.source = source
        self.local = {o.peek_name():o for o in objects if _database(o)}
        self.cache = {}

    def fetch(self, kind):
        if kind in self.cache:
            return self.cache[kind]
        source, obj, link = self.source, self.local.get(kind), None
        if obj is None and source.game in (6, 7):
            names = [name for name in source.names if name.endswith("/"+kind+".asset")]
            # MULTI carries the largest localized set for these two releases.
            names.sort(key=lambda n: ("/Localized/MULTI/" not in n, "/Localized/" in n, "/Patch/" in n))
            if names:
                link = names[0]
                obj, = [o for o in _asset(source, link) if _database(o) and o.peek_name() == kind]
        elif obj is None and source.game == 19:
            key = f"database_{kind.lower()}__qual_high_assets_all.bundle"
            paths = [k for k in source.files if k.endswith("/"+key)]
            if paths:
                link, = paths
                obj, = [o for o in _switch_bundle(source, link).objects if _database(o) and o.peek_name() == kind]
        records = {}
        if obj is not None:
            for row in obj.read_typetree()["datas_"]:
                ident = row["id_"]
                require(ident not in records, "Duplicate "+kind+" ID")
                records[ident] = _texts(row)
        self.cache[kind] = records, link
        return records, link


KINDS = {"DbCharaPlayer":"player", "DbCharaEnemy":"enemy", "DbItem":"item", "DbSkill":"skill"}


def _motion_values(row):
    # Keep one searchable record per action. Store contiguous parameter families
    # as ordered arrays so the enemy bank fits the shared data viewer.
    result = row.copy()
    payload = row["inputdata"].copy()
    for prefix, total in (("param_int_",5), ("param_float_",5), ("param_string",2)):
        keys = [f"{prefix}{i}_" for i in range(1, total+1)]
        if all(key in payload for key in keys):
            payload[f"{prefix}[1..{total}]_"] = [payload.pop(key) for key in keys]
    result["inputdata"] = payload
    return result


def _db_rows(obj, names, details):
    tree, rows = _table(obj)
    table = tree["m_Name"]
    info = f"{details}\n{table}.datas_   {len(rows)}\n"+fields(tree)
    yield record(obj.path_id, tr("Таблица","Table"), obj.byte_start, table, info)
    quest = table.startswith("DbQuest")
    kind = "quest" if quest else KINDS.get(table.split("_")[0], table)
    bank = "StrQuest" if quest else "StrDatabase"
    for i, (pos, row) in enumerate(rows):
        key = row.get("id_", i)
        title = _texts(row)
        if table.startswith("Motion_") and isinstance(row.get("inputdata"), dict):
            action = row["inputdata"].get("action_name_") or row.get("nameOld_")
            if action:
                title = [action]
            row = _motion_values(row)
        link = None
        extra = []
        if quest or kind in ("player", "enemy", "item", "skill"):
            for col in ("name_id_", "base_language_name_id_", "description_id_", "save_name_id_", "next_hint_id_"):
                if not row.get(col):
                    continue
                strings, ref = names.fetch(bank)
                values = strings.get(row[col], [])
                if values:
                    link = ref
                    extra.append(f"{bank}  {col}  #{row[col]}\n"+"\n".join(values))
                    if not title:
                        title = values
        label = title[:2] or [f"{table}  #{key}"]
        summary = f"{table}.datas_[{i}]\n"+fields(row)
        if extra:
            summary += "\n\n"+"\n\n".join(extra)
        yield record(key, kind, pos, "\n".join(label), summary, link)


def _script(obj):
    """TextAsset stores arbitrary bytes after two little-endian lengths."""
    raw = obj.get_raw_data()
    n, = unpack_from("<I", raw)
    offset = 4+((n+3)&~3)
    require(n <= 65536 and offset+4 <= len(raw), "TextAsset name")
    size, = unpack_from("<I", raw, offset)
    start = offset+4
    require(0 <= len(raw)-start-size < 4, "TextAsset size")
    return raw[4:4+n].decode("utf-8"), raw[start:start+size], obj.byte_start+start


def _dialogue(cols, header, game, sep):
    command = cols[0]
    if header:
        values = dict(zip(header, cols))
    elif command in ("eTALK_SET_ALL", "CINEMA_SUBTITLES"):
        if game == 18:
            langs = ("jpn","eng","kor","chi") if sep == "," else ("jpn","eng","chi","chi_s","kor")
            skip = 4
        else:
            langs = ("jpn","eng","chi","chi_s","kor","spa","fre")
            skip = 5
        if len(cols) < skip+2*len(langs):
            return "", ""
        keys = [field+"_"+lang for field in ("name", "msg") for lang in langs]
        values = dict(zip(keys, cols[skip:]))
        values["voice_no"] = cols[skip-1]
    else:
        return "", ""
    lines = []
    for key, text in values.items():
        if key.startswith("msg_") and text:
            speaker = values.get("name_"+key[4:]) or ""
            lines.append(f"{key[4:].upper()}  {speaker}  {text}".strip())
    return "\n".join(lines), values.get("voice_no", "")


def script_rows(raw, base, game, title):
    start = 3 if raw.startswith(b"\xef\xbb\xbf") else 0
    header, sep = None, None
    for i, match in enumerate(re.finditer(rb"[^\r\n]+", raw[start:]), 1):
        line = match[0].decode("utf-8")
        if sep is None:
            marker = re.search("[\t;,]", line)
            sep = marker[0] if marker else "\t"
        cols, = csv.reader([line], delimiter=sep, quoting=csv.QUOTE_NONE)
        pos = base+start+match.start()
        if cols[0] == "command":
            header = cols
            yield record(i, "CSV", pos, title, line)
            continue
        speech, voice = _dialogue(cols, header, game, sep)
        names = header or []
        values = {names[j] if j < len(names) and names[j] else f"[{j}]":v for j,v in enumerate(cols)}
        details = f"{title}   [{i}]   {cols[0]}\n"+fields(values)
        label = speech or "  ".join(v for v in cols if v) or title
        yield record(voice or i, "dialogue" if speech else "OP", pos, label, details)


def _json_rows(raw, base, title):
    doc = json.loads(raw)
    for k, value in (doc.items() if isinstance(doc, dict) else [(title, doc)]):
        if isinstance(value, (str, list)):
            step = 8192 if isinstance(value, str) else 32
            for i in range(0, max(1,len(value)), step):
                yield record(i, "JSON", base, f"{k}  [{i}]", fields(value[i:i+step]))
        else:
            yield record(k, "JSON", base, k, fields(value))


def _array_rows(title, key, seq, pos, kind):
    """Represent large grids in row blocks, preserving column order and index ranges."""
    for i in range(0, len(seq), 128):
        part = seq[i:i+128]
        keys = tuple(part[0]) if isinstance(part[0], dict) else ()
        if keys and all(isinstance(v, dict) and tuple(v) == keys for v in part):
            text = "  ".join(keys)+"\n"+"\n".join(fields(list(v.values())) for v in part)
        else:
            text = fields(part)
        yield record(i, kind, pos, f"{title}  {key}  [{i} … {i+len(part)-1}]", text)


def _parts(title, key, data, pos, kind):
    if isinstance(data, dict):
        small = {}
        for k, value in data.items():
            name = ".".join(filter(None, (key, k)))
            if isinstance(value, dict) and not set(value) <= {"x", "y", "z", "w", "m_FileID", "m_PathID"}:
                yield from _parts(title, name, value, pos, kind)
            elif isinstance(value, list) and len(value) > 16:
                yield from _array_rows(title, name, value, pos, kind)
            else:
                small[k] = value
        if small or not data:
            yield record(key, kind, pos, f"{title}   {key}", fields(small))
    elif isinstance(data, list) and data:
        yield from _array_rows(title, key, data, pos, kind)
    else:
        yield record(key, kind, pos, f"{title}   {key}", fields(data))


def _text_rows(obj, game, path):
    name, raw, pos = _script(obj)
    if not raw:
        return
    if raw.startswith(b"@UTF"):
        from donor_cri_data import bank_rows
        yield from bank_rows(raw, pos)
    elif path.lower().endswith(".json") or raw.lstrip().startswith((b"{",b"[")):
        yield from _json_rows(raw, pos, name)
    elif path.lower().endswith(".csv") or raw.removeprefix(b"\xef\xbb\xbf").startswith((b"eSTART", b"command")):
        yield from script_rows(raw, pos, game, name)
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return
        if "\0" not in text:
            yield record(obj.path_id, "TextAsset", pos, name, text)


def _address(obj):
    # A global container lookup resolves all preload pointers, including
    # references to other bundles. Stay on this object's serialized file.
    container = obj.assets_file.container
    address = container.path_dict.get(obj.path_id, "")
    if address and address in container and container[address].file_id:
        return ""
    return address


def _compact_scene(objects):
    """Retain every PathID in large scenes without creating one control per object."""
    groups = {}
    detail = []
    for obj in objects:
        typ = obj.type.name
        if typ in ("TextAsset", "AnimatorController", "AnimatorOverrideController", "AssetBundle", "MonoScript") or _database(obj):
            detail.append(obj)
        else:
            groups.setdefault((obj.assets_file.name, typ), []).append(obj)
    for (cab, typ), items in groups.items():
        for i in range(0, len(items), 128):
            part = items[i:i+128]
            head = f"{cab}\nPathID   ·   offset   ·   bytes   ·   name"
            data = [f"{o.path_id}  0x{o.byte_start:X}  {o.byte_size}  {o.peek_name() or _address(o)}" for o in part]
            yield record(part[0].path_id, typ, part[0].byte_start, f"{typ}  [{i} … {i+len(part)-1}]", head+"\n"+"\n".join(data))
    return detail


def _atlas_page(source, address, obj, file_id, path_id):
    if not file_id:
        return obj.assets_file.objects.get(path_id), None
    require(0 < file_id <= len(obj.assets_file.externals), "Atlas FileID")
    cab = obj.assets_file.externals[file_id-1].path.split("/")[-1].lower()
    if address in source.ids:
        for ident in source.links[source.ids[address]][1:]:
            env = _pc_bundle(source, ident)
            for other in env.objects:
                if other.assets_file.name.lower() == cab and other.path_id == path_id:
                    return other, source.packs[ident].name
    return None, None


def _atlas_rows(source, address, obj, caption, details, link=None, *, inventory=False):
    data = obj.read_typetree()
    refs = data["m_PackedSprites"]
    names = data["m_PackedSpriteNamesToIndex"]
    atlas = data["m_RenderDataMap"]
    pages = {}
    for _, values in atlas:
        key = values["texture"]["m_FileID"], values["texture"]["m_PathID"]
        pages.setdefault(key, 0)
        pages[key] += 1
    linked = sum(bool(ref["m_PathID"]) for ref in refs)
    summary = [details, "", tr("Ссылки на спрайты", "Sprite references")+f"   {linked} / {len(refs)}",
               tr("Имена", "Names")+f"   {len(names)}", tr("Области", "Regions")+f"   {len(atlas)}",
               tr("Страницы атласа", "Atlas pages")+f"   {len(pages)}"]
    if not pages:
        summary.append(tr("В атласе нет страниц текстуры.", "The atlas has no texture pages."))
    for (file_id, path_id), count in pages.items():
        page, external = _atlas_page(source, address, obj, file_id, path_id)
        if page is not None and page.type.name == "Texture2D":
            status = page.peek_name() or "Texture2D"
            if external:
                status += "   "+external
                link = link or external
        elif file_id:
            status = tr("Внешняя страница не найдена", "External page not found")
        else:
            status = tr("Страница отсутствует", "Missing page")
        summary.append(f"FileID {file_id}   PathID {path_id}   ×{count}   {status}")
    summary.append(fields({k:v for k,v in data.items() if k not in ("m_PackedSprites", "m_PackedSpriteNamesToIndex", "m_RenderDataMap")}))
    yield record(obj.path_id, "SpriteAtlas", obj.byte_start, caption, "\n".join(summary), link)
    if inventory:
        return
    for i, ref in enumerate(refs):
        name = names[i] if i < len(names) else ""
        yield record(ref["m_PathID"], "Sprite", obj.byte_start, name or f"Sprite #{i}", fields(dict(index=i, **ref)))
    for i in range(len(refs),len(names)):
        yield record(i, "Sprite", obj.byte_start, names[i] or f"Sprite #{i}", f"m_PackedSpriteNamesToIndex[{i}]")
    # RenderDataMap is keyed by sprite GUID and local ID, not by the packed-sprite ordinal.
    for i,(ident, values) in enumerate(atlas):
        page = values["texture"]["m_PathID"]
        yield record(i, "RenderData", obj.byte_start, f"Texture2D   #{page}   [{i}]",
                     fields(dict(key=ident, **values)))


def _objects(source, objects, path, *, bundle=False):
    require(objects, "Unity objects")
    if bundle and len(objects) > 40000:
        objects = yield from _compact_scene(objects)
    aliases = dict(zip(source.internal, source.names)) if source.game in (6, 7) else {}
    names = _Translations(source, objects)
    for obj in objects:
        typ = obj.type.name
        address = _address(obj)
        address = aliases.get(address, address)
        link = address if bundle and address in getattr(source, "ids", {}) else None
        caption = obj.peek_name() or address or typ
        details = f"{obj.assets_file.name}\nPathID = {obj.path_id}\n{typ}   0x{obj.byte_start:X}   {obj.byte_size} B"
        if address:
            details += "\n"+address
        if typ == "SpriteAtlas" and source.game in (6, 7):
            yield from _atlas_rows(source, address, obj, caption, details, link, inventory=bundle)
            continue
        if _database(obj):
            yield from _db_rows(obj, names, details)
            continue
        if typ == "AssetBundle":
            tree = obj.read_typetree()
            details += "\n"+fields({k:v for k,v in tree.items() if k not in ("m_PreloadTable", "m_Container")})
        elif typ == "MonoScript":
            details += "\n"+fields(obj.read_typetree())
        yield record(obj.path_id, typ, obj.byte_start, caption, details, link)
        if typ == "TextAsset":
            yield from _text_rows(obj, source.game, address or path)
        elif typ in ("AnimatorController", "AnimatorOverrideController", "MonoBehaviour") and (
                not bundle or typ != "MonoBehaviour" or address.lower().endswith((".asset",".playable"))):
            tree = obj.read_typetree()
            if typ == "AnimatorController":
                for ident, label in tree.pop("m_TOS", []):
                    yield record(ident, "m_TOS", obj.byte_start, label or str(ident), caption)
            yield from _parts(caption, "", tree, obj.byte_start, typ)
        elif not bundle and typ in ("Material", "OcclusionCullingData"):
            yield from _parts(caption, "", obj.read_typetree(), obj.byte_start, typ)


def unity_rows(source, archive, name, index):
    if source.game in (6, 7):
        from game_maker import PREFIX
        if index>=len(source.names):
            from donor_unity_resources import extra_rows
            yield from extra_rows(source,archive,name,index)
            return
        require(0 <= index < len(source.names) and source.names[index].removeprefix(PREFIX) == name,
                "Addressable identity")
        if index not in source.packs and not source.links[index]:
            from donor_unity_resources import legacy_rows
            yield from legacy_rows(source,archive,name,index)
            return
        if index in source.packs:
            require(archive == name, "Bundle identity")
            env = _pc_bundle(source, index)
        else:
            require(source.links[index] and source.packs[source.links[index][0]].name == archive, "Asset identity")
            if name.lower().endswith(".unity"):
                from donor_unity_resources import scene_rows
                yield from scene_rows(source,archive,name,index)
                return
            if name.lower().endswith((".shadergraph",".mat",".shader",".compute",".tif",".bmp",".fbx")):
                from donor_unity_resources import direct_rows
                yield from direct_rows(source,archive,name,index)
                return
            yield from _objects(source, _asset(source, name), name)
            return
    else:
        key, _, tag = name.rpartition("#")
        require(tag == str(index) and 0 <= index < len(source.files) and list(source.files)[index] == key,
                "RomFS identity")
        expected = source.label(key) if source.game == 19 else ("RomFS v0" if source.loose else "RomFS")
        require(archive == expected, "RomFS archive")
        if not key.lower().endswith((".bundle",".json")) or key=="Data/StreamingAssets/aa/catalog.json":
            from donor_unity_startup import rows as startup
            yield from startup(source,archive,key,index)
            return
        env = _switch_bundle(source, key)
        if key.endswith(".json"):
            yield from _json_rows(env, 0, PurePosixPath(key).name)
            return
        if source.game == 19:
            from unlimited_switch import HIGH, collider_rows, data_kind, morph_rows
            if HIGH.fullmatch(key):
                kind = data_kind(env, PurePosixPath(key).name.split("_")[1].upper())
                if kind == "morphTable":
                    obj, = [obj for obj in env.objects if obj.type.name == "MonoBehaviour"]
                    yield from morph_rows(obj.read_typetree())
                    return
                if kind == "colliderNodes":
                    yield from collider_rows(env)
                    return
    from donor_unity_prefab_catalog import variant_rows
    yield from variant_rows(source,env,index if source.game in (6,7) else key,index)
    yield from _objects(source, env.objects, name, bundle=True)

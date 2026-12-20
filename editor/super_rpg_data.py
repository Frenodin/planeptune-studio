"""Read the game's Unity tables, links, I2 terms, scenes, materials and animation data."""
from collections import defaultdict
import math
from pathlib import Path
import re
from struct import unpack_from

from super_rpg import ASSETS, check, script
from super_rpg_atlas import payload, regions

TERMS = {
    "ActiveSkills":"skill", "EnemySkills":"skill", "PassiveSkills":"skill", "BreakAttacks":"skill",
    "Cutscenes":"dialogue", "Dialogue":"dialogue", "Quests":"quest", "Items":"item",
    "Equipments":"item", "CharactersStats":"player",
}
CLASSES = {
    "ActiveSkillDefinition":"skill", "PassiveSkillDefinition":"skill", "EquipmentDefinition":"item",
    "ConsumableDefinition":"item", "KeyItemDefinition":"item", "OutfitDefinition":"item",
    "CharacterDefinition":"player", "CutSceneScriptableGraphs":"dialogue", "QuestScriptableGraphs":"quest",
}


def _row(key, kind, offset, text, fields="", link="", **other):
    return dict(key=str(key), kind=kind, offset=offset, text=text, fields=fields, link=link, **other)


def _u32(data, pos):
    return unpack_from("<I", data, pos)[0]


def _string(data, pos):
    n = _u32(data,pos)
    end = pos+4+((n+3)&~3)
    check(n <= (1 << 20) and end <= len(data), "text bounds")
    return end, data[pos+4:pos+4+n].decode("utf8")


def languages(raw, offset):
    """I2 LanguageSource. Ignore import settings. Derive language order from the footer."""
    pos = 0
    for _ in range(4):
        pos,_ = _string(raw,pos)
    count = _u32(raw,pos+8)
    pos += 12
    check(0 < count <= 48000, "I2 term count")
    entries = []
    for _ in range(count):
        address = offset+pos
        pos,term = _string(raw,pos)
        typ = _u32(raw,pos)
        pos,desc = _string(raw,pos+4)
        channels = []
        for j in range(2):
            n = _u32(raw,pos)
            pos += 4
            check(n <= 32, "I2 languages")
            values = []
            for _ in range(n):
                pos,value = _string(raw,pos)
                values.append(value)
            channels.append(values)
        n = _u32(raw,pos)
        check(n <= 32, "I2 flags")
        pos += 4+((n+3)&~3)
        entries.append((address,term,typ,desc,channels))
    n = _u32(raw,pos)
    pos += 4
    check(0 < n <= 32, "I2 locales")
    locales = []
    for _ in range(n):
        pos,name = _string(raw,pos)
        pos,code = _string(raw,pos)
        pos += 4
        locales.append((name,code))
    for address,term,typ,desc,channels in entries:
        fields = []
        if desc:
            fields.append(desc)
        if typ:
            fields.append(f"I2 type = {typ}")
        for i,channel in enumerate(channels):
            if i and not any(channel):
                continue
            check(len(channel)==len(locales), "I2 column count")
            for (name,code),value in zip(locales,channel):
                suffix = " [2]" if i else ""
                fields.append(f"{name} ({code}){suffix}  {value}")
        yield _row(term,TERMS.get(term.partition("/")[0],"GSTR"),address,term,"\n".join(fields))


def _localization(source):
    if not hasattr(source,"_terms"):
        lookup = defaultdict(list)
        for entry in source.table(ASSETS).values():
            if entry.name.endswith("/I2Languages.asset"):
                obj = source.obj(ASSETS,entry.path_id)
                raw = payload(obj)
                for row in languages(raw,obj.byte_size-len(raw)):
                    name = row["key"].partition("/")[2].lower()
                    lookup[name].append(row)
                break
        source._terms = lookup
    return source._terms


def _class(source, arc, obj):
    ptr = obj.read(check_read=False).m_Script
    if not ptr.path_id:
        return "MonoBehaviour"
    if ptr.file_id and source.open(arc).assets[0].externals[ptr.file_id-1].name not in source.archives:
        return "MonoBehaviour"
    key = source.ref(arc,ptr.file_id,ptr.path_id)
    if not hasattr(source,"_scripts"):
        source._scripts = {}
    if key not in source._scripts:
        script_obj = source.obj(*key)
        source._scripts[key] = script_obj.read().m_ClassName if script_obj.type.name == "MonoScript" else "MonoBehaviour"
    return source._scripts[key]


def _strings(raw):
    pos = 0
    while pos+4 <= len(raw):
        n = _u32(raw,pos)
        if 2 <= n <= 8192 and pos+4+n <= len(raw):
            try:
                end,s = _string(raw,pos)
            except (UnicodeDecodeError,ValueError):
                pass
            else:
                if all(c.isprintable() or c in "\n\t\r" for c in s):
                    yield pos,s
                    pos = end
                    continue
        pos += 4


def _levels(raw):
    # CharacterDefinition stores a counted array of 43 words. Verify the
    # repeated layout and leave the unnamed parameter columns numbered.
    for pos in range(0,min(4096,len(raw)-4),4):
        n = _u32(raw,pos)
        if not (10 <= n <= 1000 and pos+4+172*n <= len(raw) <= pos+4+172*n+4096):
            continue
        blocks = [unpack_from("<43i",raw,pos+4+i*172) for i in range(n)]
        if all(0 < row[0] and 0 <= min(row[1:6]) <= 100000 for row in blocks):
            return pos+4,blocks
    return 0,[]


def _named(source, entry, obj, raw, base, cls):
    name = obj.peek_name() or Path(entry.name).stem
    kind = CLASSES.get(cls,cls)
    yield _row(obj.path_id,kind,base,name,f"{cls}\n{entry.archive}  #{obj.path_id}\n{len(raw)} B")
    linked = set()
    by_term = _localization(source) if cls in CLASSES else {}
    def matching(key):
        for suffix in ("","_desc","_desc_shop"):
            for row in by_term.get(key.lower()+suffix,()):
                if row["key"] not in linked:
                    linked.add(row["key"])
                    yield dict(row, link="data/resources.assets/I2Languages.asset")
    if by_term:
        yield from matching(name)

    start,levels = _levels(raw) if cls == "CharacterDefinition" else (0,[])
    end = start+172*len(levels)
    for i,values in enumerate(levels,1):
        params = "   ".join(f"[{j}] {v}" for j,v in enumerate(values) if v or j < 6 or j == 42)
        yield _row(i,"Lv",base+start+172*(i-1),f"Lv. {i}    {values[0]}    +{values[42]}",params)

    # Type trees for custom MonoBehaviours are stripped in this build. Extract
    # aligned strings and typed links, and preserve the remaining words with
    # their addresses. A numeric coincidence must not create an asset link.
    for pos,value in _strings(raw):
        if start <= pos < end or re.fullmatch(r"[a-z0-9]{13}",value):
            continue
        localized = list(matching(value)) if by_term else []
        if localized:
            yield from localized
        else:
            yield _row(pos,kind if kind in ("dialogue","quest") else "String",base+pos,value,cls)

    tables = source._by_id[entry.archive]
    for pos in range(0,len(raw)-11,4):
        if start <= pos < end:
            continue
        file_id,ident = unpack_from("<iq",raw,pos)
        if file_id or not ident:
            continue
        target = tables.get(ident)
        if target is None:
            continue
        # Supported target kinds are disjoint from the low integer counters
        # in resources.assets. Other opaque words stay in the block view.
        if cls in ("AtlasAsset","SkeletonDataAsset"):
            valid = target.kind in ("TextAsset","Material","MonoBehaviour")
        elif cls == "CharacterDefinition" or cls in CLASSES:
            valid = target.kind in ("Sprite","MonoBehaviour","AudioClip")
        elif cls in ("FaceData","CSSoundData","PlaybackDataInfos","FightParametersAsset","LevelMapData"):
            valid = target.kind in ("Sprite","MonoBehaviour","AudioClip","AnimationClip")
        else:
            valid = False
        if not valid:
            continue
        role = "portrait" if "battle_portrait" in target.name.lower() else "COLLECTION"
        yield _row(pos,role,base+pos,Path(target.name).name,f"PPtr  #{ident}\n{target.name}",target.name)

    for lo,hi in ((0,start),(end,len(raw))):
        for off in range(lo,hi,256):
            block = raw[off:min(off+256,hi)]
            if not any(block):
                continue
            lines = []
            for i in range(0,len(block)-3,4):
                value = unpack_from("<i",block,i)[0]
                f = unpack_from("<f",block,i)[0]
                as_float = f"    {f:g}f" if 1e-5 <= abs(f) <= 1e7 else ""
                lines.append(f"{base+off+i:06X}    {value:12}    0x{value&0xffffffff:08X}{as_float}")
            yield _row(f"+{off:X}","Int32 / Float32",base+off,f"{cls}   +0x{off:X}","\n".join(lines))


def _material(source, entry, obj):
    material = obj.read()
    fields = material.m_SavedProperties
    yield _row(obj.path_id, "material", 0, material.m_Name,
               f"{entry.archive}  #{obj.path_id}\nQueue = {material.m_CustomRenderQueue}")
    for key,prop in fields.m_TexEnvs:
        tex = prop.m_Texture
        link = ""
        if tex.path_id:
            try:
                ref = source.ref(entry.archive,tex.file_id,tex.path_id)
                link = source.by_id(*ref).name
            except (KeyError,ValueError):
                pass
        value = f"{tex.file_id} / #{tex.path_id}\n{link}\nScale = {prop.m_Scale}\nOffset = {prop.m_Offset}"
        yield _row(key,"Texture",0,key,value,link)
    for key,value in fields.m_Floats:
        yield _row(key,"Float",0,key,f"{value:g}")
    for key,value in fields.m_Colors:
        yield _row(key,"RGBA",0,key,str(value))


def _mesh(obj):
    """Uncompressed, single-stream Unity meshes in resources.assets."""
    data = obj.read()
    stream = data.m_VertexData
    count = stream.m_VertexCount
    channels = [(i, c.stream, c.offset, c.format, c.dimension)
                for i,c in enumerate(stream.m_Channels) if c.dimension]
    check(channels == [(0,0,0,0,3),(1,0,12,0,3),(3,0,24,0,2),(7,0,32,0,4)], "mesh layout")
    check(0 < count < 50000 and len(stream.m_DataSize) == 48*count, "vertex data")
    check(data.m_IndexFormat in (0,1) and 0 < len(data.m_SubMeshes) <= 1024, "mesh index format")
    width = 2 if data.m_IndexFormat == 0 else 4
    index = bytes(data.m_IndexBuffer)
    verts = bytes(stream.m_DataSize)
    raw = obj.get_raw_data()
    start = raw.find(index)
    xyz = raw.find(verts, start+len(index))
    check(index and start >= 4 and xyz >= 4 and _u32(raw,start-4) == len(index)
          and _u32(raw,xyz-4) == len(verts), "mesh offsets")
    check(1+len(data.m_SubMeshes)+count+len(index)//(width*3) <= 50000, "mesh rows")
    yield _row(obj.path_id, "Mesh", 0, data.m_Name,
               f"Vertices = {count}\nSubmeshes = {len(data.m_SubMeshes)}\nIndices = {len(index)//width}"
               f"\nVertex stride = 48 B\nIndex stride = {width} B")
    for i in range(count):
        values = unpack_from("<12f", verts, i*48)
        check(all(map(math.isfinite,values)), "mesh attributes")
        pos = ", ".join(f"{n:.9g}" for n in values[:3])
        info = (f"XYZ = {values[:3]}\nNormal = {values[3:6]}\nUV0 = {values[6:8]}"
                f"\nTangent = {values[8:12]}")
        yield _row(i, "Vertex", xyz+i*48, f"#{i}   ({pos})", info)
    cursor = 0
    for i, sub in enumerate(data.m_SubMeshes):
        check(sub.topology == 0 and sub.firstByte == cursor and sub.indexCount > 0
              and sub.indexCount%3 == 0 and cursor+width*sub.indexCount <= len(index), "mesh submesh")
        base = sub.baseVertex or 0
        end = sub.firstVertex+sub.vertexCount
        check(0 <= sub.firstVertex < end <= count, "mesh vertex range")
        yield _row(i, "SubMesh", start+cursor, f"#{i}   ·   {sub.indexCount//3} △",
                   f"First vertex = {sub.firstVertex}\nVertices = {sub.vertexCount}\nBase vertex = {base}")
        for j in range(sub.indexCount//3):
            ids = tuple(base+v for v in unpack_from("<3H" if width==2 else "<3I", index, cursor))
            check(sub.firstVertex <= min(ids) and max(ids) < end, "mesh triangle")
            yield _row(f"{i}.{j}", "Triangle", start+cursor, f"△ {j}   {ids}",
                       f"Submesh = {i}\nVertices = {ids}")
            cursor += 3*width
    check(cursor == len(index), "mesh index coverage")


def _animation(obj):
    import numpy as np
    clip = obj.read()
    muscle = clip.m_MuscleClip
    duration = f"{clip.m_SampleRate:g} fps"
    if muscle:
        duration += f"  {muscle.m_StartTime:g}–{muscle.m_StopTime:g} s\nLoop = {muscle.m_LoopTime}"
    yield _row(obj.path_id,"AnimationClip",0,clip.m_Name,duration)
    if clip.m_ClipBindingConstant:
        for i,binding in enumerate(clip.m_ClipBindingConstant.genericBindings):
            fields = f"typeID = {binding.typeID}\nattribute = {binding.attribute}\ncustomType = {binding.customType}"
            yield _row(i,"Binding",0,f"#{i}  {binding.path:08X}",fields)
    if muscle and muscle.m_Clip and muscle.m_Clip.data:
        source = muscle.m_Clip.data
        dense = source.m_DenseClip
        if dense.m_CurveCount and dense.m_FrameCount:
            data = np.asarray(dense.m_SampleArray).reshape(dense.m_FrameCount, dense.m_CurveCount)
            for i,frame in enumerate(data):
                t = dense.m_BeginTime+i/dense.m_SampleRate
                fields = "\n".join(f"#{j}  {v:g}" for j,v in enumerate(frame))
                yield _row(i,"DenseClip",0,f"{t:.5f} s",fields)
        raw = np.asarray(source.m_StreamedClip.data, "<u4").tobytes()
        pos = i = 0
        while pos < len(raw):
            t,n = unpack_from("<fI",raw,pos)
            pos += 8
            check(0 <= n <= 65536 and pos+n*20 <= len(raw), "streamed key")
            if math.isfinite(t) and abs(t)<1e10:
                fields = []
                for j in range(n):
                    idx,x,y,z,w = unpack_from("<I4f",raw,pos+j*20)
                    fields.append(f"#{idx}    {w:g}   ({x:g}   {y:g}   {z:g})")
                yield _row(i,"StreamedClip",0,f"{t:.5f} s","\n".join(fields))
                i += 1
            pos += n*20
        constant = source.m_ConstantClip
        if constant and constant.data:
            fields = "\n".join(f"#{j}  {v:g}" for j,v in enumerate(constant.data))
            yield _row(0,"ConstantClip",0,clip.m_Name,fields)
    for i,event in enumerate(clip.m_Events):
        yield _row(i,"Event",0,event.functionName,f"{event.time:g} s\n{event.data}")


def _text(source, entry, obj):
    if entry.name.endswith((".skel",".json")):
        from super_rpg_model import skeleton
        rig = skeleton(source,entry)
        yield _row(obj.path_id,"Spine",0,entry.name,
                   f"Spine {rig.version}   {rig.width:g} × {rig.height:g}\n"+"\n".join(rig.skins))
        for i,bone in enumerate(rig.bones):
            parent = rig.parents[i]
            params = "   ".join(f"{v:g}" for v in rig.base[i])
            yield _row(i,"node",0,bone,"θ  X  Y  Sx  Sy  Hx  Hy  L\n"+params,
                       parent=parent if parent >= 0 else None)
        for i,entry in enumerate(rig.textures):
            yield _row(i,"material",0,entry.name,rig.materials[i].name,entry.name)
        for i,(name,(_,duration)) in enumerate(rig.clips.items()):
            yield _row(i,"Animation",0,name,f"{duration:g} s")
        for i,(name,joint,tint,attachment,_) in enumerate(rig.slots):
            yield _row(i,"Slot",0,name,f"{rig.bones[joint]}   #{tint:08X}\n{attachment or ''}")
    elif obj.peek_name().endswith(".atlas"):
        for page,props,items in regions(script(obj).decode("utf-8-sig")):
            yield _row(page,"Atlas",0,page,"\n".join(f"{k} = {v}" for k,v in props.items()))
            for name,fields in items:
                yield _row(name,"Region",0,name,"\n".join([page]+[f"{k} = {v}" for k,v in fields.items()]))
    else:
        text = script(obj).decode("utf-8-sig")
        yield _row(obj.path_id,"TextAsset",0,obj.peek_name(),text)


def rows(source, entry):
    if entry.kind == "scene":
        from super_rpg_world import nodes
        objects = source.open(entry.archive).assets[0].objects
        yield _row(0,"Scene",0,entry.name,entry.archive)
        for key,(title,parent,visible,mat) in nodes(objects).items():
            fields = f"Active = {visible}\nWorld XYZ = "+"    ".join(f"{v:g}" for v in mat[:3,3])
            yield _row(key,"node",0,title,fields,parent=parent or None)
        if entry.name.startswith("data/scenes/"):
            from super_rpg_ui import rows as canvas_rows
            yield from canvas_rows(source,entry.archive,entry.name)
        return
    obj = source.obj(entry.archive,entry.path_id)
    if entry.kind == "MonoBehaviour":
        cls = _class(source,entry.archive,obj)
        check(cls != "GameSave", "object type")
        raw = payload(obj)
        offset = obj.byte_size-len(raw)
        if cls == "LanguageSource":
            yield from languages(raw, offset)
        else:
            yield from _named(source, entry, obj, raw, offset, cls)
    elif entry.kind == "Material":
        yield from _material(source, entry, obj)
    elif entry.kind == "Mesh":
        yield from _mesh(obj)
    elif entry.kind == "AnimationClip":
        yield from _animation(obj)
    elif entry.kind == "TextAsset":
        yield from _text(source, entry, obj)
    else:
        raise ValueError("Super Neptunia RPG · "+entry.kind)

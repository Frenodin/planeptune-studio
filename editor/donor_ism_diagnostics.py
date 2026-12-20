"""Read-only ISM2 source inspector for PAC, CPK and CL3 model entries.

Face numbers, offsets and vertex indices refer to the unmodified ISM2. A
preview may discard invalid faces or use a reflected vertex. Never present
those changes as source coordinates. Each page inspects at most 256 faces.
"""
from collections import defaultdict
import re
from struct import unpack_from
from typing import NamedTuple

import numpy as np

from donor_gbin import require
from donor_static import _layout, node_rows, rigid
from donor_structured import record
from editor_text import tr


_PAGE = 256
_SMALL = 12
_GAMES = (1, 2, 3, 4, 5, 15, 16, 17)
_NUMBER = r"(?:0|[1-9][0-9]{0,4})"
_MEMBER = re.compile(r"([^@]+)@(model|data)/("+_NUMBER+r"(?:\."+_NUMBER+r")?)\.ism2")
_RANGE = re.compile(r"(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,6})")
_EXTRA = ("model/attach/t2440/model.ism2a05756", "model/attach/t5210/model.ism2a01116")


def supported(game, name):
    if game not in _GAMES or not name or len(name) > 2048:
        return False
    name, page, key = name.partition("@faces/")
    if page and (not _RANGE.fullmatch(key) or int(key.partition(".")[2]) % _PAGE):
        return False
    child = _MEMBER.fullmatch(name)
    if child:
        name = child[1]
    path, sep, row = name.lower().partition("#")
    if game in (15, 16, 17):
        if not sep or not re.fullmatch(r"0|[1-9][0-9]{0,8}", row):
            return False
    elif sep:
        return False
    if any(ch in path for ch in "\\:@\0") or set(path.split("/")) & {"", ".", ".."}:
        return False
    if child:
        return path.endswith(".cl3")
    return path.endswith(".ism2") or game == 4 and path in _EXTRA


def _values(data):
    return " ".join(f"{float(x):.9g}" if np.isfinite(x) else "NaN" for x in data)


def _bounds(points):
    return _values(points.min(axis=0))+" … "+_values(points.max(axis=0))


class _Group(NamedTuple):
    mesh: int
    start: int
    pos: int
    faces: np.ndarray
    xyz: np.ndarray
    normal: np.ndarray
    uv: object
    invalid: object
    omitted: object

    def offset(self, i):
        return self.pos+(i-self.start)*3*self.faces.itemsize

    def describe(self, i):
        ids = self.faces[i-self.start]
        fields = [f"Mesh #{self.mesh}   ·   0x{self.offset(i):X}"]
        for idx in ids:
            fields.append(f"#{idx}   XYZ   {_values(self.xyz[idx])}   N   {_values(self.normal[idx])}"+
                          (f"   UV   {_values(self.uv[idx])}" if self.uv is not None else ""))
        return "\n".join(fields)


def _geometry(raw, view, big, collision):
    """Retain the validated index streams and their local vertex numbering."""
    nums, children, sections = _layout(raw, big)
    names = view["names"]
    order = ">" if big else "<"
    slots = {}
    if 3 in sections:
        for node in children(sections[3]):
            for ref in children(node):
                if nums(ref)[0] in (76, 77):
                    for link in children(ref):
                        key, material = nums(link+12, 2)
                        slots[key] = names[material].lower().removesuffix("_c")
    groups, lengths = defaultdict(list), defaultdict(int)
    meshes, damaged = [], []
    total = num_groups = 0
    skipped = view.get("skippedTriangles", 0)
    recovered = view.get("recoveredVertices", 0)
    for index, obj in enumerate(children(sections[11])):
        streams = children(obj)
        geom = streams[0]
        n, stride = nums(geom+16, 2)
        attrs = {nums(p)[0]:nums(p, 6) for p in children(geom)}

        def values(code, fmt, width):
            _, _, _, step, off, base = attrs[code]
            return np.ndarray((n, width), order+fmt, raw, base+off, (step, np.dtype(fmt).itemsize))

        xyz = values(0, "f4", 3)
        normal = values(2, "f2", 3)
        uv = None
        if not collision and big:
            field = children(streams[1])[0]
            base = nums(field+20)[0]
            uv = np.frombuffer(raw, ">f2", n*2, base).reshape(n, 2)
        elif not collision and 14 in attrs:
            uv = np.column_stack((values(2,"f2",4)[:,3], values(14,"f2",4)[:,3]))
        invalid = omitted = None
        if skipped or recovered:
            invalid = ~np.isfinite(xyz).all(axis=1) | ~np.isfinite(normal).all(axis=1)
            if skipped:
                omitted = invalid.copy() if recovered else invalid
        local_groups = []
        faces_here = 0
        for group in streams[1:]:
            if nums(group)[0] != 70:
                continue
            key = nums(group+12)[0]
            slot = slots[key] if key in slots else names[key].lower()
            require(slot in view["parts"], "ISM2 group")
            idx = children(group)[0]
            width, amount, fmt = nums(idx+4, 3)
            faces = np.frombuffer(raw, order+("u4" if fmt in (7,65543) else "u2"), amount, idx+width).reshape(-1,3)
            faces_here += len(faces)
            num_groups += 1
            require(total+faces_here <= 3000000 and num_groups <= 8192, "ISM2 draw limit")
            item = _Group(index, lengths[slot], idx+width, faces, xyz, normal, uv, invalid, omitted)
            groups[slot].append(item)
            if invalid is not None:
                local_groups.append((key, faces))
                rows = np.flatnonzero(invalid[faces].any(axis=1))
                require(len(damaged)+len(rows) <= 1024, "ISM2 invalid faces")
                for i in rows:
                    damaged.append((slot,item,item.start+int(i)))
            lengths[slot] += len(faces)
        if skipped and recovered and invalid.any():
            # A file can contain both classes. Run the viewer's exact test on
            # scratch arrays to classify faces, leaving the raw buffers intact.
            from donor_static import _mirrored_patch
            _mirrored_patch(xyz.astype(float), normal.astype(float), uv, local_groups, omitted)
        total += faces_here
        meshes.append((geom, n, stride, attrs[0][-1], faces_here, uv is not None))
    require(total == sum(map(len, view["parts"].values()))+skipped, "ISM2 face count")
    require(sum(_omitted(group,i) for _,group,i in damaged)==skipped, "ISM2 omitted faces")
    return sections, meshes, groups, damaged


def _omitted(group, i):
    return group.omitted is not None and bool(group.omitted[group.faces[i-group.start]].any())


def _faces(slot, groups, first, end):
    for group in groups:
        for i in range(max(first, group.start), min(end, group.start+len(group.faces))):
            ids = group.faces[i-group.start]
            bad = group.invalid is not None and group.invalid[ids].any()
            title = f"{slot}   ·   #{i}   ·   "+" ".join(map(str, ids))
            fields = group.describe(i)
            if bad:
                fields += "\n"+tr("В исходнике есть NaN", "Source contains NaN")
            yield record(i, "ISM2_SKIPPED" if _omitted(group,i) else "ISM2_FACE", group.offset(i), title, fields)


def _channels(raw, big, names):
    """Match the file and sampler via the actual effect, preserving its channel tag."""
    nums, children, sections = _layout(raw, big)
    positions = {}
    result = defaultdict(list)
    if 97 not in sections:
        return positions, result
    by_effect = defaultdict(list)
    for node in children(sections[97]):
        if nums(node)[0] == 13:
            slot = names[nums(node+12)[0]].lower().removesuffix("_c")
            positions[slot] = node
            by_effect[nums(node+20)[0]].append(slot)
    if not {46,98} <= sections.keys():
        return positions, result
    images = {}
    for node in children(sections[46]):
        tag, key, _, _, file = nums(node,5)
        if tag==45 and max(key,file)<len(names):
            images[names[key]] = names[file].lower()
    compact = {}

    def sampler_fields(slot):
        # A two-word sampler in earlier files carries a direct pointer to
        # the material's 106 field. Never follow it outside that material.
        if slot not in compact:
            compact[slot] = {field:nums(field+12)[0]
                             for group in children(positions[slot]) if nums(group)[0]==108
                             for field in children(group) if nums(field)[0]==106}
        return compact[slot]

    count = 0
    for effect in children(sections[98]):
        if nums(effect)[0] != 99:
            continue
        slots = by_effect.get(nums(effect+12)[0], ())
        if not slots:
            continue
        for channel in children(effect):
            if nums(channel)[0] != 101:
                continue
            for param in children(channel):
                tag, kind, n, target = nums(param,4)
                if kind & 65535 != 2 or not (n==2 or 4<=n<=64 and n%4==0):
                    continue
                for index in nums(param+16,n)[::4]:
                    if index >= len(names):
                        continue
                    sampler = names[index].removesuffix("-sampler")
                    filename = images.get(sampler)
                    if filename:
                        for slot in slots:
                            if n==2 and (not names[index].endswith("-sampler") or
                                         sampler_fields(slot).get(target)!=index):
                                continue
                            count += 1
                            require(count <= 8192, "ISM2 channel count")
                            result[slot,filename].append((tag & 65535, sampler, param))
    return positions, result


def _anm_names(raw):
    """Read the face ANM neutral pose without creating or compositing any pixels."""
    require(len(raw) >= 104, "Face ANM")
    order = "<" if raw[3] == 63 else ">"
    version, n = unpack_from(order+"fI",raw)
    require(round(version,3) in (1.3,1.4) and 0<n<=4096, "Face ANM version")
    pos = 8+96*n
    require(pos+4 <= len(raw), "Face ANM poses")
    count, = unpack_from(order+"I",raw,pos)
    table = pos+4+57*count
    require(count <= 8192 and table+4 <= len(raw), "Face ANM cells")
    textures, = unpack_from(order+"I",raw,table)
    require(0 < textures <= 64 and table+4+32*textures <= len(raw), "Face ANM texture table")
    for cell in unpack_from(order+"8i",raw,8):
        if cell == -1:
            continue
        require(0 <= cell < count,"Face ANM cell")
        idx, = unpack_from(order+"I",raw,pos+4+57*cell)
        require(idx < textures, "Face ANM texture")
        start = table+4+32*idx
        name = raw[start:start+32].split(b"\0",1)[0].decode("cp932")
        require(name.endswith(".tid") and not any(c in name for c in "/\\:#@"), "Face ANM path")
        yield name.lower()


def _direct_maps(source, archive, view, path, paths, read):
    from donor_ism_materials import (_choose, _directories, _maps, _members, _provenance,
                                     _screen_overlay, _verified_aliases)
    game = source.game
    folder = path.rpartition("/")[0]+"/"
    roots,bundle = _directories(game,path,folder,paths,None,view,read)
    aliases = _verified_aliases(game,path,view,paths,read)
    resolve = _provenance(source,archive,paths,True)
    local = {bundle+"#"+k for k in _members(read(bundle))} if bundle else set()

    def exists(key):
        return key in local or key in paths

    def link(key, role, original=None):
        # A valid CL3 parent alone cannot prove that a named member exists.
        if not exists(key):
            return dict(path=key,role="missing",original=original)
        return resolve(key,role,original)

    def maps(slot):
        key = _choose(view,slot,roots,exists,aliases)
        refs = view.get("surfaces",{}).get(slot,())
        if exists(key):
            return _maps(link,key,refs,exists,aliases)
        face = slot.strip("_")=="face" or key.rsplit("#",1)[-1].rsplit("/",1)[-1]=="face_c.tid"
        if face and folder+"face.anm" in paths:
            prefix = folder+"face/001/" if game==4 else roots[0]
            layers = dict.fromkeys(_anm_names(read(folder+"face.anm")))
            return [link(prefix+leaf,"expression") for leaf in layers]
        entries = _maps(link,key,refs,exists,aliases)
        if game==4 and path=="model/map/0900/003/model03.ism2" and slot=="m09_screen":
            front = _screen_overlay(source,archive,view,link)
            if front:
                entries.append(front)
        return entries
    return maps


def _local_maps(source, archive, index, view, prefix, targets):
    from donor_ism_materials import _maps, _safe, _tid

    def link(key, role, original=None):
        return dict(path=prefix+str(targets[key]),archive=archive,index=index,
                    game=source.game,role=role,original=original)

    def maps(slot):
        leaves = [_tid(n) for n in view.get("diffuseSamplers",{}).get(slot,()) if _safe(n)]
        key = next((leaf for leaf in leaves if leaf in targets),None)
        if key is None:
            names = view.get("diffuseSamplers",{}).get(slot,())
            return [dict(path=leaves[0] if leaves else slot,role="missing",
                         original=next((n for n in names if _safe(n)),None))]
        return _maps(link,key,view.get("surfaces",{}).get(slot,()),targets.__contains__,{})
    return maps


def _map_row(index, slot, pos, item, channels):
    role = item["role"]
    path = item["path"]
    original = item.get("original")
    source = channels.get((slot,original),())
    lines = []
    if original:
        lines.append(original)
    if source:
        pos = source[0][2]
        for tag, sampler, at in source:
            lines.append(f"{sampler}   ·   {tr('Канал','Channel')} {tag}   ·   0x{at:X}")
    if role == "missing":
        caption = tr("Нет основной карты","Missing base map") if any(k==3 for k,_,_ in source) else tr(
            "Карта не найдена","Map not found")
    else:
        caption = {
            "colour": tr("Основная карта","Base map"),
            "reference": tr("Дополнительная карта","Additional map"),
            "overlay": tr("Накладка соседней модели","Overlay on adjacent model"),
            "ramp": tr("Таблица освещения","Lighting ramp"),
            "expression": tr("Слой лица","Face layer")+"   ·   face.anm",
        }[role]
        lines.append(f"{item['archive']}   ·   ID {item['index']}")
    lines.append(path)
    line = record(index, "ISM2_MAP", pos, f"{slot}   ·   {caption}   ·   {original or path.rsplit('/',1)[-1]}",
                  "\n".join(lines))
    if role != "missing":
        line.update(link=path,mediaArchive=item["archive"],mediaIndex=item["index"])
    return line


def _warnings(game, path, slot, refs, pos, index):
    missing = {m.get("original") for m in refs if m["role"]=="missing"}
    if not missing:
        return
    if game==4 and slot=="m03_screen" and "screen.dds" in missing and path in (
            "model/map/0300/003/model00.ism2","model/map/0300/009/model00.ism2"):
        if any(m.get("original")=="specular_non.dds" and m["role"]=="colour" for m in refs):
            yield record(index,"ISM2_WARNING",pos,slot+"   ·   screen.dds",tr(
                "У основного канала m03_screen_c есть specular_non.dds. У дополнительного канала "
                "m03_screen_I отсутствует screen.dds. Отсутствие этой карты не мешает открыть сетку.",
                "The main m03_screen_c channel uses specular_non.dds. The additional m03_screen_I "
                "channel lacks screen.dds. The mesh remains available."))
    elif game==4 and slot=="m09_screen" and "screen.dds" in missing and any(m["role"]=="overlay" for m in refs):
        yield record(index,"ISM2_WARNING",pos,slot+"   ·   screen.dds",tr(
            "У задней поверхности нет screen.dds. Впереди расположены две панели из model05.ism2. "
            "Их четыре треугольника, UV и изображение показаны в 3D отдельной частью.",
            "The back surface lacks screen.dds. Two panels from model05.ism2 sit in front. "
            "Their four triangles, UVs and image appear as a separate part in 3D."))
    elif (game in (15,16) and path=="model/dungeon/map/object/001/model.ism2" and
          any(x in missing for x in ("0001bod01.png","0001bod02.png","0001eye.png","0001mou.png"))):
        yield record(index,"ISM2_WARNING",pos,slot+"   ·   test_nepuko",tr(
            "Для этого материала тестовой модели карта не найдена. Нейтральная окраска в 3D "
            "нужна для осмотра геометрии. Она не хранится в модели.",
            "This test model lacks the requested map for this material. The neutral color in 3D "
            "helps inspect the mesh and is not stored in the model."))


def _summary(source, archive, name, index, path, raw, view, big, collision,
             sections, meshes, groups, damaged, maps):
    positions, channels = _channels(raw,big,view["names"])
    skipped = view.get("skippedTriangles",0)
    recovered = view.get("recoveredVertices",0)
    count = sum(x[1] for x in meshes)
    faces = sum(x[4] for x in meshes)
    info = [f"{archive}   ·   ID {index}", name,
            f"{len(raw)} B   ·   {'BE' if big else 'LE'}   ·   {tr('Сетки','Meshes')}   {len(meshes)}",
            f"{tr('Вершины','Vertices')}   {count}   →   {len(view['vertices'])}",
            f"{tr('Треугольники','Triangles')}   {faces}   →   {faces-skipped}",
            f"{tr('Части','Parts')}   {len(groups)}", "XYZ   "+_bounds(view["vertices"]),
            tr("Слева исходное количество, справа количество в 3D. Смещения от начала ISM2.",
               "Counts show source → 3D preview. Offsets start at the ISM2 header.")]
    if collision:
        info.append(tr("Коллизия. Цвет слоя задаёт просмотрщик, текстур и UV здесь нет.",
                       "Collision mesh. The viewer assigns the layer color. No texture or UV data is used."))
    elif any(row[5] for row in meshes):
        info.append("UV   "+_bounds(view["uv"]))
    yield record("H","ISM2",0,name.rsplit("/",1)[-1],"\n".join(info))
    if skipped or recovered:
        details = [f"{tr('Пропущено треугольников','Triangles skipped')}   {skipped}",
                   f"{tr('Восстановлено вершин в 3D','Vertices recovered in 3D')}   {recovered}"]
        arrays = {group.mesh:group for batch in groups.values() for group in batch}
        for field,label in (("xyz","XYZ"),("normal","N")):
            missing = sum(int(np.isnan(getattr(g,field)[:,0]).sum()) for g in arrays.values())
            details.append(f"{tr('Вершины с NaN','Vertices with NaN')}   ·   {label}   {missing}")
        if skipped:
            details.append(tr("Пропущенные грани содержат NaN. Ниже показаны исходные индексы и сохранённые UV.",
                              "Skipped faces contain NaN. Their original indices and saved UVs appear below."))
        if recovered:
            details.append(tr("В 3D использованы проверенные зеркальные вершины. В таблице оставлены исходные числа.",
                              "3D uses verified mirrored vertices. The table retains the original values."))
        yield record("NaN","ISM2_WARNING",sections[11],details[0 if skipped else 1],"\n".join(details))
        large = {slot for slot,batch in groups.items() if sum(len(g.faces) for g in batch)>_SMALL}
        for slot,group,i in damaged:
            if slot not in large:
                continue  # Listed in full under its material.
            if _omitted(group,i):
                yield from _faces(slot,[group],i,i+1)
            else:
                yield record(i,"ISM2_WARNING",group.offset(i),f"{slot}   ·   #{i}   ·   NaN",group.describe(i))
    for i,(pos,n,stride,base,nfaces,has_uv) in enumerate(meshes):
        fields = [f"{tr('Вершины','Vertices')}   {n} × {stride} B   ·   0x{base:X}",
                  f"{tr('Треугольники','Triangles')}   {nfaces}",
                  "UV   "+(("BE f16" if big else "LE f16") if has_uv else "∅")]
        yield record(i,"ISM2_MESH",pos,f"Mesh #{i}   ·   {n}   /   {nfaces}","\n".join(fields))
    image_num = 0
    for part,(slot,triangles) in enumerate(view["parts"].items()):
        batch = groups[slot]
        nfaces = sum(len(g.faces) for g in batch)
        pos = positions.get(slot,batch[0].pos)
        text = f"{slot}   ·   {tr('Треугольники','Triangles')}   {nfaces}"
        names = view.get("surfaces",{}).get(slot,())
        fields = ["Mesh   "+", ".join(str(i) for i in dict.fromkeys(g.mesh for g in batch)),
                  f"{tr('Треугольники','Triangles')}   {nfaces}   →   {len(triangles)}"]
        if not collision and any(g.uv is not None for g in batch):
            fields.append("UV   "+_bounds(view["uv"][triangles.ravel()]))
        if names:
            fields.append(tr("Имена в материале","Material references")+"   ·   "+", ".join(names))
        yield record(part,"ISM2_MATERIAL",pos,text,"\n".join(fields))
        colour = view.get("diffuseColours",{}).get(slot)
        if not collision and colour:
            yield record(image_num,"ISM2_MAP",pos,slot+"   ·   RGB"+("A" if len(colour)==4 else ""),
                         tr("Цвет записан в материале","Color stored in material")+"\n"+_values(colour))
            image_num += 1
        elif not collision:
            refs = maps(slot)
            for item in refs:
                yield _map_row(image_num,slot,pos,item,channels)
                image_num += 1
            yield from _warnings(source.game,path,slot,refs,pos,part)
        if nfaces<=_SMALL:
            yield from _faces(slot,batch,0,nfaces)
            continue
        segment = 0
        for first in range(0,nfaces,_PAGE):
            while first >= batch[segment].start+len(batch[segment].faces):
                segment += 1
            last = min(first+_PAGE,nfaces)-1
            key = f"{part}.{first}"
            yield record(key,"ISM2_RANGE",batch[segment].offset(first),f"{slot}   ·   #{first} … #{last}",
                         tr("Нажмите «Открыть грани», чтобы увидеть три вершины каждой грани и их исходные координаты.",
                            "Click Open faces to see each triangle's three vertices and their source coordinates."),
                         name+"@faces/"+key)


def data_rows(source, archive, name, index):
    require(supported(source.game,name), "ISM2 path")
    name, page, key = name.partition("@faces/")
    embedded = _MEMBER.fullmatch(name)
    if embedded:
        from donor_cl3_children import _layout as child
        view, prefix, data, files, targets = child(source,archive,name.replace("@data/","@model/"),index)
        item = files[int(embedded[3].rsplit(".",1)[-1])]
        raw = data[item.offset:item.offset+item.length]
        big = int.from_bytes(raw[16:20],"big")==len(raw)
        collision = False
        path = item.name.lower()
    else:
        from donor_model import ism_source
        raw, paths, read = ism_source(source,archive,name,index)
        path = name.partition("#")[0].lower()
        if len(raw)<=4096 and raw[:4]==b"ISM2":
            _,_,sections = _layout(raw,int.from_bytes(raw[16:20],"big")==len(raw))
            if 11 not in sections:
                require(not page, "ISM2 nodes")
                return node_rows(raw)
        big = source.game in (15,16) or (source.game==4 and int.from_bytes(raw[16:20],"big")==len(raw)
                                        and int.from_bytes(raw[16:20],"little")!=len(raw))
        collision = "/col_" in path
        view = rigid(raw,ps3=big,collision=collision,bind_pose=True,preview=True)
    require(0 < len(view["parts"]) <= 256, "ISM2 material limit")
    geometry = _geometry(raw,view,big,collision)
    if page:
        part, first = map(int,key.split("."))
        require(part<len(view["parts"]), "ISM2 part index")
        slot = list(view["parts"])[part]
        groups = geometry[2][slot]
        nfaces = sum(len(g.faces) for g in groups)
        require(first<nfaces, "ISM2 face range")
        result = _faces(slot,groups,first,min(first+_PAGE,nfaces))
    else:
        maps = None
        if not collision:
            maps = (_local_maps(source,archive,index,view,prefix,targets) if embedded else
                    _direct_maps(source,archive,view,path,paths,read))
        result = _summary(source,archive,name,index,path,raw,view,big,collision,*geometry,maps)
    rows = []
    size = 0
    for line in result:
        size += sum(len(v.encode("utf-8")) for v in line.values() if isinstance(v,str))+144
        require(size<=24<<20 and len(rows)<48000, "ISM2 data limit")
        rows.append(line)
    return rows

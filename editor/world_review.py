"""Read the same world files as the 3D editor. Never modify or export the source."""
import json
import re
from zipfile import ZipFile
from editor_text import tr
from workspace import world_family
from catalog import sha


def read_metadata(path):
    if path.suffix.lower() not in (".svsnav",".svsworld"):
        return json.loads(path.read_bytes())
    name="nav.json" if path.suffix.lower()==".svsnav" else "world.json"
    with ZipFile(path) as z:
        if z.getinfo(name).file_size>8<<20:raise ValueError(name)
        return json.loads(z.read(name))


def objects(path,digest,section):
    if path.stat().st_size>4<<20:raise ValueError("4 MiB")
    doc=read_metadata(path)
    entries=doc.get("entries")
    if (doc.get("format")!=1 or doc.get("world")!=digest or doc.get("cell")!=section or
        not isinstance(entries,list) or len(entries)>4096):
        raise ValueError(tr("Расстановка не соответствует карте или участку.","Wrong world or section."))
    ids=set()
    allowed="npc enemy treasure switch safe_area destroy_object trigger warp tree pine grass rock water prop svs".split()
    for entry in entries:
        uid=entry["id"]
        if (not re.fullmatch("[a-fA-F0-9]{32}",uid) or uid in ids or entry["kind"] not in allowed or
            not (0<=entry["record"] and 1<=entry["count"]<=9999 and .01<=entry["scale"]<=100) or
            not all(abs(entry[k])<=1000000 for k in ("x","y","z","yaw"))):
            raise ValueError(tr("Ошибка объекта ","Invalid object ")+str(uid))
        ids.add(uid)
    return len(ids)


def inspect(files):
    import world_logic,world_project,world_collision,world_nav,world_terrain
    groups={}
    for key,path in files:
        family=world_family(key)
        if family:groups.setdefault(family.casefold(),{})[key]=path
    def status(key,role,ex=None):
        msg=key+" · "+role+" · "+tr("Только для редактора","Editor only")
        return "✓ "+msg if ex is None else "× "+msg+" · "+(str(ex) or type(ex).__name__)
    for group in groups.values():
        world=next((k for k in group if k.lower().endswith(".svsworld")),None)
        role=tr("Карта","World")
        if not world:
            for k in group:yield status(k,role,tr("Нет файла карты","Missing world file"))
            continue
        path=group[world]
        try:
            digest=sha(path)
            with ZipFile(path) as z:
                cells=world_project.manifest(z)["cells"]
                for c in cells:
                    world_logic.read(z,c)
                    for layer in c.get("collision",{}):world_collision.read(z,c,layer)
                    world_project.read_cell(path,c["id"],strokes=[])
            if sha(path)!=digest:raise ValueError(tr("Карта изменилась","World changed"))
        except Exception as e:
            for k in group:yield status(k,role,e)
            continue
        yield status(world,role)
        seen={world}
        for c in cells:
            section=c["id"]
            prefix=world[:-len(".svsworld")]+"."+section+"."
            layers=(("svsobjects.json",tr("Объекты","Objects")),("svsterrain.json",tr("Рельеф","Terrain")),
                    ("svsnav",tr("Навигация","Navigation")))
            terrain=[]
            for suffix,label in layers:
                k=prefix+suffix
                if k not in group:
                    if suffix=="svsnav" and "ground" in c.get("collision",{}):
                        yield status(k,label,tr("Нет файла. Постройте навигацию.","Missing file. Build navigation."))
                    continue
                seen.add(k)
                try:
                    if suffix=="svsobjects.json":objects(group[k],digest,section)
                    elif suffix=="svsterrain.json":
                        terrain=None
                        terrain=world_terrain.load(path,c)
                    else:
                        if terrain is None:raise ValueError(tr("Проверьте рельеф.","Check terrain."))
                        world_nav.load(group[k],section,world_terrain.digest(c,terrain))
                    yield status(k,label)
                except Exception as e:yield status(k,label,e)
        for k in sorted(group.keys()-seen):
            yield status(k,role,tr("Неизвестный участок.","Unknown section."))

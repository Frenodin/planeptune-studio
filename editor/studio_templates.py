"""Named-project templates. Only small definitions are copied, not the hero asset pool."""
import copy
import json
import math
from editor_text import tr
from stand import BUILD
from workspace import current, fingerprint, safe
from editor import atomic, json_bytes

LIMIT = 8 * 1024 * 1024
RECORDS = "Records.svsdata.json"
FIRST_MAP = 102001


def builtins():
    def line(lane, ru, en):
        return dict(kind="line", lane=lane, actor="", text=tr(ru, en), a=0, b=0, c=0)
    story = [line(0, "У моста на песке видны свежие следы.", "Fresh tracks cross the sand by the bridge.")]
    fork = story + [line(1, "Следы исчезают у самой воды.", "The tracks vanish at the water's edge."),
                    line(2, "С моста видна тропа за деревьями.", "From the bridge, you spot a path behind the trees.")]
    def quest(nodes, **answers):
        script = json.dumps(nodes, ensure_ascii=False, separators=(",", ":"))
        return dict(prototype=41010, fields=dict(script=script, **answers))
    return {
        "hero": ("hero", tr("Герой на основе Нептун", "Hero based on Neptune"),
                 dict(format=1, build=BUILD, prototype=1, description=tr("Новый герой", "New hero"),
                      decorateModel=False, crystal="86EAF7", metal="C6D9FF")),
        "forest": ("encounter", tr("Слайну у реки", "Dogoo by the river"),
                   dict(format=4, build=BUILD, map=FIRST_MAP, custom=dict(center=dict(x=-43,y=2,z=165),radius=4))),
        "story": ("quest", tr("Следы на песке", "Tracks in the sand"), quest(story)),
        "fork": ("quest", tr("Развилка у моста", "A choice by the bridge"),
                 quest(fork, left=tr("К реке", "Go to the river"), right=tr("На мост", "Cross the bridge")))
    }


def label(kind):
    return {"hero":tr("Герой", "Hero"), "encounter":tr("Встреча", "Encounter"), "quest":tr("Квест", "Quest")}[kind]


def text(value, limit):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or any(ord(c)<32 for c in value):
        raise ValueError(tr("Проверьте название", "Check the name")+f" · 1–{limit}")
    return value.strip()


def free(used, lo, hi):
    for n in range(lo, hi+1):
        if n not in used:
            used.add(n)
            return n
    raise ValueError(tr("Нет свободных ID", "No free IDs")+f" · {lo}–{hi}")


def template_folder(root):
    folder = root/"Templates"
    if folder.resolve()!=folder.absolute():
        raise ValueError("Templates")
    return folder


def library(root):
    items = builtins()
    invalid = []
    for path in sorted(template_folder(root).glob("*.svstemplate.json")):
        try:
            if path.resolve()!=path.absolute() or path.stat().st_size>LIMIT:
                raise ValueError(path.name)
            raw = path.read_bytes()
            key = fingerprint(raw)
            if path.name!=key+".svstemplate.json":
                raise ValueError(path.name)
            entry = json.loads(raw)
            kind = entry["kind"]
            if (entry["format"]!=1 or entry["build"]!=BUILD or kind not in ("hero","quest","encounter")
                    or not isinstance(entry["data"],dict)):
                raise ValueError(path.name)
            items[key] = (kind, text(entry["title"],64), entry["data"])
        except (ValueError, KeyError, TypeError, OSError):
            invalid.append(path.name)
    return items, invalid


def read_project(root, doc):
    sources, fights, actors = {}, {}, set()
    for path, digest in doc["files"].items():
        if not path.lower().endswith((".svshero.json",".svsproject.json")) and path!=RECORDS:
            continue
        raw = safe(root,path).read_bytes()
        if fingerprint(raw)!=digest:
            raise ValueError(tr("Обновите проект", "Reload project")+" · "+path)
        data = json.loads(raw)
        if data.get("build")!=BUILD:
            raise ValueError(path)
        if path==RECORDS:
            for k,edit in data["changes"].items():
                if k.startswith("story/"):
                    sources[k] = ("quest", edit["fields"].get("name",k), edit)
        elif path.lower().endswith(".svshero.json"):
            n = data["id"]
            actors.add(n)
            sources[f"hero/{n}"] = ("hero", data["name"], data)
        else:
            groups = data["encounters"] if data["format"]==5 else [data]
            fights[path] = groups
            for group in groups:
                if group["format"]<3:
                    actors.add(group["id"])
                    continue
                actors.update(e["id"] for e in group["enemies"])
                if group["format"]==4:
                    key = "battle/"+str(group["battle"])
                    sources[key] = ("encounter", group["enemies"][0]["name"], group)
    return sources, fights, actors


def options(items):
    return [dict(key=k, kind=kind, title=label(kind)+" · "+title, name=title,
                 count=len(data["enemies"]) if isinstance(data.get("enemies"),list) else 1,
                 map=data.get("map") if type(data.get("map"))==int else 0)
            for k,(kind,title,data) in items.items()]


def saved(root, source, title):
    kind, _, data = source
    raw = json_bytes(dict(format=1, build=BUILD, kind=kind, title=text(title,64), data=data))
    if len(raw)>LIMIT:
        raise ValueError("8 MiB")
    key = fingerprint(raw)
    path = template_folder(root)/(key+".svstemplate.json")
    if path.exists():
        if current(path)!=key:
            raise ValueError("SHA-256")
    else:
        atomic(path,raw)
    return key


def choose_center(a, group, previous):
    from locations import custom_map, guide_geometry, on_ground
    zone = group["custom"]
    origin, radius, map_id = zone["center"], zone["radius"], group["map"]
    _, meshes = guide_geometry(a,custom_map(a,map_id)["folder"])
    taken = [p["custom"] for p in previous if p["map"]==map_id and "custom" in p]
    # Keep offsets and avoid overlapping custom encounter areas on this map.
    for ring in range(10):
        for i in range(max(1,8*ring)):
            angle = i*math.pi/(4*max(1,ring))
            step = ring*(2*radius+1)
            x = origin["x"]+step*math.sin(angle)
            z = origin["z"]+step*math.cos(angle)
            y = origin["y"]
            if any(math.hypot(x-p["center"]["x"],z-p["center"]["z"])<radius+p["radius"] for p in taken):
                continue
            if on_ground(meshes,x,y,z,.55) and all(on_ground(meshes,x+e["x"],y,z+e["z"],
                    1.5+math.hypot(e["x"],e["z"])*.65) for e in group["enemies"]):
                return dict(x=x,y=y,z=z)
    raise ValueError(tr("На этой высоте нет свободного места для группы. Переместите встречу в 3D.",
                        "No free ground at this height. Move the encounter in 3D."))


def encounter(a, root, doc, group, title, fights, used, builtin):
    from editor import draft, read_encounter, prepare_document
    from locations import custom_encounter, custom_map
    if len(fights)>1:
        raise ValueError(tr("В проекте несколько файлов встреч. Объедините их перед добавлением.",
                            "Multiple encounter files. Combine them before adding another encounter."))
    path, groups = next(iter(fights.items()), ("Encounters.svsproject.json", []))
    if groups and groups[0]["format"]<3:
        groups = [prepare_document(a,groups[0])[0]]
    if group.get("format")!=4 or group.get("build")!=BUILD:
        raise ValueError("Encounter format")
    battles = {r["id_"] for r in a.rows("DbBattle")[1]} | {p["battle"] for p in groups}
    locators = {p["locator"] for p in groups}
    installed = a.game/"BepInEx/plugins/SvsEditorEncounter/Resources"
    if installed.is_dir():
        for path in [installed/"creature.json",*(installed/"encounters").glob("*.json")]:
            if not path.is_file():continue
            row = json.loads(path.read_text("utf-8-sig"))
            if "encounter" in row:
                battles.add(row["encounter"]["battle"])
                locators.add(row["encounter"]["locator"])
            used.update(member["id"] for member in row.get("creatures",[]))
    folder = custom_map(a,group["map"])["folder"]
    path_id = folder+"/Locator/Locator.asset"
    if a.db.execute("select 1 from aliases where asset glob ? limit 1",("*/"+path_id,)).fetchone():
        _, obj = a.asset(path_id,"MonoBehaviour")
        locators.update(r["number_"] for g in obj.read_typetree()["map_locator_"]["locator_type_list_"]
                        for r in g["locator_type_"])
    group["battle"] = free(battles,1000000,1999999)
    group["locator"] = free(locators,100000,1099999)
    if builtin:
        card,_ = read_encounter(a,custom_encounter(a,group),kind="enemy",source_id=110)
        group["enemies"] = [dict(draft(card,0),x=0,z=1.5)]
    for enemy in group["enemies"]:
        enemy["id"] = free(used,7301,65535)
    if title:
        group["enemies"][0]["name"] = text(title,64)
    group["custom"]["center"] = choose_center(a,group,groups)
    result = dict(format=5, build=BUILD, encounters=groups+[group])
    prepare_document(a,result)
    target = safe(root,path)
    if current(target)!=doc["files"].get(path):
        raise ValueError(tr("Файл встречи изменился.", "Encounter file changed."))
    atomic(target,json_bytes(result))
    return dict(kind="encounter",id=group["battle"],locator=group["locator"],map=group["map"],
                position=group["custom"]["center"],members=[r["id"] for r in group["enemies"]],path=path)


def quest(a,root,doc,data,name):
    from records import Records,RANGES,command
    from story_scene import LOCALES
    from quest_catalog import scene_index
    path = safe(root,RECORDS)
    if current(path)!=doc["files"].get(RECORDS):
        raise ValueError(tr("Файл записей изменился.", "Records file changed."))
    raw = path.read_bytes() if path.exists() else b""
    db = Records(a,json.loads(raw) if raw else {"changes":{}})
    import record_ids
    claim=record_ids.query(root,db,"story") if record_ids.enabled(root) else None
    if claim and not claim["next"]:raise ValueError(tr("Свободных ID нет.","No free IDs."))
    used = set(db.ids("story")) | set(db.quest_names)
    for locale in LOCALES:
        used.update(n-6000000 for n in db.table(locale))
    while True:
        n = claim["next"] if claim else free(used,*RANGES["story"])
        if claim or not scene_index(a,80000000+n):
            break
    fields = {k:str(v) for k,v in db.defaults("story",db.base["story"][41010]).items()}
    fields.update(data["fields"])
    fields["name"] = text(name or fields.get("name") or f"#{n}",100)
    command(a,dict(cmd="save",kind="story",id=n,create=True,prototype=41010,
                   revision=fingerprint(raw),values=fields,profile=claim and claim["profile"]),projects=root)
    return dict(kind="quest",id=n,scene=80000000+n,titleId=6000000+n,path=RECORDS)


def instantiate(game,bin_dir,root,doc,template,title,fights,used,builtin):
    from editor import game_assets, occupied
    kind, caption, original = template
    data = copy.deepcopy(original)
    with game_assets(game) as a:
        if kind=="quest":
            return quest(a,root,doc,data,title or (caption if builtin else ""))
        used.update(occupied(game))
        for path in (game/"BepInEx/plugins/StudioHeroes/Resources").glob("hero[0-9]*.json"):
            if path.stem[4:].isdigit():
                used.add(int(path.stem[4:]))
        for table in ("DbCharaPlayer","DbCharaEnemy"):
            used.update(r["id_"] for r in a.rows(table)[1])
        if kind=="encounter":
            return encounter(a,root,doc,data,title,fights,used,builtin)
    from hero_editor import command
    store = root/"Heroes"
    used.update(n for n in range(15,100) if (store/f"{n}.svshero.json").exists())
    number = free(used,15,99)
    data.update(id=number,name=text(title or data.get("name") or tr("Герой","Hero")+f" #{number}",48))
    data.pop("revision",None)
    path = f"Heroes/{number}.svshero.json"
    safe(root,path)
    command("hero-save",game,bin_dir,data,projects=root)
    return dict(kind="hero",id=number,path=path)


def run(game,bin_dir,root,doc,request):
    from workspace import snapshot
    items, invalid = library(root)
    sources, fights, used = read_project(root,doc)
    result = {}
    cmd = request["cmd"]
    if cmd!="templates":
        name = request.get("title","").strip()
        key = request["template"]
        if key not in (sources if cmd=="save-template" else items):
            raise ValueError(tr("Источник недоступен. Обновите список шаблонов.",
                                "Source unavailable. Refresh the templates list."))
        if cmd=="save-template":
            selected = saved(root,sources[key],name)
            items, invalid = library(root)
            result.update(selectedTemplate=selected)
        elif cmd=="use-template":
            created = instantiate(game,bin_dir,root,doc,items[key],name,fights,used,key in builtins())
            snapshot(root,doc)
            sources, _, _ = read_project(root,doc)
            result.update(created=created,selectedTemplate=key)
        else:
            raise ValueError(cmd)
    return dict(result, templates=options(items), sources=options(sources), invalidTemplates=invalid)

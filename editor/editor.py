"""Validate a native encounter roster against the game and export one manager package."""
import argparse
import incremental
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from catalog import character_catalog, game_assets, sha
from editor_text import tr
from locations import custom_encounter, editable_maps, find_encounter, location_choices, overview, scene_surface
from stand import BUILD, MANAGER, MOD, SOURCE, export_folder

sys.path.insert(0, str(MANAGER / "fixtures"))
from pack75 import digest, json_bytes, stored_zip

HERO = 1
TEMPLATE = 3001
BATTLE = 1021
PACKAGE_ID = "local.svs.editor.encounter"
ADAPTER_ID = "local.svs.creatures"
CORE_ID = "local.svs.extender"


def atomic(path, data, *, expected_hash=None, exclusive=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        import time
        # Windows can briefly retain an image mapping after the private client exits.
        delays=(.04,.1,.25,.5,1,2,3,4,5,6,8,None) if path.suffix.lower()==".dll" else (.03,.07,.15,.3,None)
        if expected_hash is not None:
            # A scanner may open project JSON without FILE_SHARE_DELETE.
            # Recheck the target before each retry to preserve external edits.
            from workspace import current
            delays=(.04,.1,.25,.5,.75,1,1.5,None)
        for delay in delays:
            try:
                if expected_hash is not None and current(path)!=expected_hash:
                    raise ValueError(path.name+" · "+tr("Файл изменился извне.","External change."))
                if exclusive:
                    # Publishing a new file must not overwrite one created during preparation.
                    if os.name=="nt":os.rename(temp,path)
                    else:os.link(temp,path)
                else:os.replace(temp,path)
                break
            except PermissionError:
                if delay is None:raise
                time.sleep(delay)
    finally:
        temp.unlink(missing_ok=True)


def forest_encounter(assets):
    return find_encounter(assets, 103001, BATTLE, 24)


def read_encounter(assets, encounter, portrait=False, kind="hero", source_id=HERO):
    source, heroes = assets.rows("DbCharaPlayer")
    enemy_source, enemies = assets.rows("DbCharaEnemy")
    if kind not in ("hero", "enemy") or type(source_id) is not int:
        raise ValueError(tr("Укажите тип и ID исходной записи", "Select a source type and character ID"))
    if kind == "enemy":
        source = enemy_source
    for index, row in enumerate(heroes if kind == "hero" else enemies):
        if row["id_"] == source_id:
            break
    else:
        raise ValueError(tr(f"Исходная запись {kind} #{source_id} отсутствует в игре",
                            f"Source {kind} #{source_id} was not found in the game"))
    card = assets.character(kind, source, index, row)
    if not card["aiProfiles"]:
        raise ValueError(tr(f"Для {kind} #{source_id} не найден совместимый игровой ИИ",
                            f"No compatible game AI was found for {kind} #{source_id}"))
    if card["prefab"] is None:
        raise ValueError(tr("Не найдена модель ", "Missing character model ") + card["modelKey"])
    assets.asset(card["prefab"]["asset"], "GameObject", False)
    # Named maps also have name/en. Keep the character labels used in clones and exports.
    card.update({k:v for k,v in encounter.items() if k not in ("name","en")}, build=BUILD, prototype=card["aiProfiles"][0],
                rank=str(row["chara_rank_"]), scalePercent=row["size_adjust_"],
                profiles=list(assets.clone_options.profiles.values()),
                attackNames=assets.clone_options.attack_names, itemIds=assets.clone_options.item_ids)
    if portrait:
        card["portrait"] = assets.portrait(row, 360) if kind == "hero" else assets.enemy_portraits[card["modelKey"]]
    return card, {r["id_"] for r in heroes + enemies}


def scenario_card(assets, portrait=False):
    card, used = read_encounter(assets, forest_encounter(assets), portrait)
    used.update(occupied(assets.game))
    card["occupiedIds"] = sorted(used)
    card["attackLabelsRu"] = assets.clone_options.labels_ru
    card["attackLabelsEn"] = assets.clone_options.labels_en
    card["draft"] = encounter_project(card, [default(card, used)])
    card["locations"] = location_choices(assets)
    card["maps"] = editable_maps(assets)
    card["storyEvents"] = list(assets.story_events.values())
    return card


def occupied(game):
    used = set()
    plugins = game / "BepInEx/plugins"
    for kind in ("creature", "hero"):
        for path in plugins.glob(f"**/Resources/{kind}.json"):
            if any(path.parent.parent.glob("*.dll")):
                definition = json.loads(path.read_text("utf-8-sig"))
                rows = definition["creatures"] if kind == "creature" and "creatures" in definition else [definition]
                used.update(row["id"] for row in rows)
    for path in plugins.glob("**/SvsEditorEncounter/Resources/encounters.json"):
        if (path.parent.parent / "SvsEditorEncounter.dll").is_file():
            for number in json.loads(path.read_text("utf-8-sig"))["battles"]:
                if not integer(number, 1):
                    raise ValueError(f"{path}: {number!r}")
                group = json.loads((path.parent / "encounters" / f"{number}.json").read_text("utf-8-sig"))
                used.update(row["id"] for row in group["creatures"])
    return used


def draft(card, clone_id):
    attacks = next(profile["attacks"] for profile in card["profiles"] if profile["id"] == card["prototype"])
    return dict(sourceKind=card["kind"], sourceId=card["id"], prototype=card["prototype"], id=clone_id,
                name=tr(card["name"] + " · двойник", card["en"] + " · clone"), level=card["level"], stats=dict(card["stats"]),
                attacks=list(attacks), reward=dict(card["reward"]), x=3, z=4)


def default(card, used):
    clone_id = next((i for i in range(7301, 65536) if i not in used), None)
    if clone_id is None:
        raise ValueError(tr("Для новой копии нет свободного ID в диапазоне 7301–65535",
                            "There are no available clone IDs in the range 7301–65535"))
    return draft(card, clone_id)


def integer(value, minimum=0, maximum=2147483647):
    return type(value) is int and minimum <= value <= maximum


def encounter_project(encounter, enemies):
    project = dict(format=3, build=BUILD, map=encounter["map"], battle=encounter["battle"], locator=encounter["locator"], enemies=enemies)
    if "custom" in encounter:
        project.update(format=4, custom=encounter["custom"])
    return project


def validate_enemy(p, card, used):
    keys = {"sourceKind", "sourceId", "id", "name", "x", "z", "prototype", "level", "stats", "attacks", "reward"}
    if p.keys() - {"yaw","phases","damage","effects","rules"} != keys:
        raise ValueError(tr("Неполные или неизвестные параметры противника", "Incomplete or unknown enemy fields"))
    from encounter_balance import validate_rules
    validate_rules(p.get("rules"))
    effects=p.get("effects")
    if effects is not None:
        if not isinstance(effects,list) or len(effects)>10:
            raise ValueError(tr("До десяти эффектов на противника.","Up to ten effects per enemy."))
        used_types=set()
        for row in effects:
            if (not isinstance(row,dict) or set(row)!={"name","hp","template","power","time","interval"}
                or not isinstance(row["name"],str) or not 1<=len(row["name"].strip())<=40 or any(ord(x)<32 or x in "|<>" for x in row["name"])
                or not integer(row["template"],1,20) or (row["template"]-1)%10 in used_types
                or not integer(row["power"],1,100) or not integer(row["hp"],1,100) or not integer(row["time"],1,36000)
                or not (integer(row["interval"],1,row["time"]) if row["template"] in (1,11) else integer(row["interval"],0,0))):
                raise ValueError(tr("Проверьте название, вид, силу, порог HP, время и интервал эффекта.","Check effect name, type, power, HP threshold, time and interval."))
            used_types.add((row["template"]-1)%10)
    rule=p.get("damage")
    if rule is not None:
        keys={"outgoing","incoming","attack","defense"}
        if (not isinstance(rule,dict) or set(rule)!=keys|{"minimum","maximum"}
                or any(not integer(rule[k],0,500) for k in keys)
                or not integer(rule["minimum"],1,99999999) or not integer(rule["maximum"],rule["minimum"],99999999)):
            raise ValueError(tr("Проверьте формулу урона и пределы.","Check damage formula and limits."))
    phases=p.get("phases")
    if phases is not None:
        if not isinstance(phases,list) or len(phases)>7:
            raise ValueError(tr("Допускается до 7 переходов.","Up to 7 phase transitions."))
        prev=100
        for phase in phases:
            if (not isinstance(phase,dict) or set(phase)-{"move","size","delay"}!={"hp","attack","defense"}
                or not integer(phase.get("delay",300),0,10000) or not integer(phase.get("size",100),25,300)
                or not integer(phase.get("move",-1),-1)
                or (phase.get("move",-1)!=-1 and (not isinstance(p["attacks"],list) or phase["move"] not in p["attacks"]))
                or not integer(phase["hp"],1,prev-1)
                or any(not integer(phase[k],1,500) for k in ("attack","defense"))):
                raise ValueError(tr("Фазы требуют убывающих порогов HP 99–1% и коэффициентов 1–500%. Проверьте ID атаки, паузу (0–10000 мс) и размер (25–300%).",
                                    "Use descending HP thresholds 99–1% and multipliers 1–500%. Check attack ID, delay (0–10000 ms) and size (25–300%)."))
            prev=phase["hp"]
    if p.get("yaw") is not None and not integer(p["yaw"], 0, 359):
        raise ValueError(tr("Поворот должен быть целым числом от 0 до 359°.", "Facing must be a whole number from 0 to 359°."))
    if not integer(p["id"], 1, 65535) or p["id"] in used:
        raise ValueError(tr("Игровой ID занят или вне диапазона 1–65535", "The game ID is in use or outside 1–65535"))
    if not integer(p["prototype"]) or p["prototype"] not in card["aiProfiles"]:
        raise ValueError(tr("Выбранный ИИ несовместим с таблицей действий персонажа",
                            "The selected AI is incompatible with this character's action table"))
    available = next(profile["attacks"] for profile in card["profiles"] if profile["id"] == p["prototype"])
    attacks = p["attacks"]
    if (not isinstance(attacks, list) or not attacks or any(not integer(a) or a not in available for a in attacks)
            or len(set(attacks)) != len(attacks)):
        raise ValueError(tr("Выберите одну или несколько различных атак из профиля ИИ",
                            "Select one or more distinct attacks from the AI profile"))
    stats = p["stats"]
    if (not integer(p["level"], 1) or not isinstance(stats, dict) or stats.keys() != card["stats"].keys()
            or any(not integer(v, 1 if k == "hp" else 0) for k, v in stats.items()) or stats["ap_base"] > stats["ap_max"]):
        raise ValueError(tr("Проверьте уровень, характеристики и предел AP", "Check the level, stats and AP limit"))
    reward = p["reward"]
    if (not isinstance(reward, dict) or reward.keys() != card["reward"].keys()
            or any(not integer(v) for v in reward.values()) or reward["item"] and reward["item"] not in card["itemIds"]):
        raise ValueError(tr("Проверьте размер наград и ID гарантированного предмета",
                            "Check the reward amounts and guaranteed item ID"))
    if not isinstance(p["name"], str) or not p["name"].strip() or len(p["name"]) > 64 or any(ord(c) < 32 or c in "|<>" for c in p["name"]):
        raise ValueError(tr("Введите имя длиной до 64 знаков без разметки и управляющих символов",
                            "Enter a name of up to 64 characters without markup or control characters"))
    for axis in ("x", "z"):
        if type(p[axis]) not in (int, float) or not math.isfinite(p[axis]):
            raise ValueError(tr("Введите конечные координаты X и Z.", "Enter finite X and Z coordinates."))
    if math.hypot(p["x"], p["z"]) > card["radius"] + .00001:
        raise ValueError(tr("Точка за пределами радиуса встречи.", "The point is outside the encounter radius."))


def prepare_roster(assets, project, reserved=None):
    if not isinstance(project, dict) or type(project.get("format")) is not int or project["format"] not in (1, 2, 3, 4):
        raise ValueError(tr("Неполный или неизвестный формат проекта", "Incomplete or unknown project format"))
    version = project["format"]
    encounter = (custom_encounter(assets, project) if version == 4 else
                 find_encounter(assets, project.get("map"), project.get("battle"), project.get("locator"))
                 if version == 3 else forest_encounter(assets))
    header = dict(format=version, build=BUILD, map=encounter["map"], battle=encounter["battle"], locator=encounter["locator"])
    if any(type(project.get(k)) is not type(v) or project.get(k) != v for k, v in header.items()):
        raise ValueError(tr("Сборка или встреча не совпадает с проектом.", "Game build or encounter does not match the project."))
    if version >= 3:
        enemies = project.get("enemies")
        extra = {"enemies", "custom"} if version == 4 else {"enemies"}
        if not integer(project.get("partyLimit",0),0,3):raise ValueError(tr("Размер отряда 1–3","Party size 1–3"))
        if project.keys() - {"partyLimit","difficulty","economy"} != header.keys() | extra or not isinstance(enemies, list):
            raise ValueError(tr("В проекте ожидается список противников", "The project must contain an enemy list"))
    elif version == 2:
        enemies = [{k: v for k, v in project.items() if k not in header}]
    else:
        fields = {"hero", "prototype", "id", "name", "hp", "x", "z"}
        if (project.keys() != header.keys() | fields or not integer(project["hero"]) or project["hero"] != HERO
                or not integer(project["prototype"]) or project["prototype"] != TEMPLATE):
            raise ValueError(tr("Проект формата 1 не соответствует исходной встрече Нептун",
                                "The version 1 project does not match the original Neptune encounter"))
        original, _ = read_encounter(assets, encounter)
        converted = draft(original, project["id"])
        converted.update((k, project[k]) for k in ("name", "x", "z"))
        converted["stats"]["hp"] = project["hp"]
        enemies = [converted]
    limit = len(encounter["slots"])
    if not 1 <= len(enemies) <= limit:
        raise ValueError(tr(f"Во встрече можно разместить от 1 до {limit} копий.",
                            f"The encounter has room for 1 to {limit} clones."))
    used = occupied(assets.game) if reserved is None else set(reserved)
    cards = []
    for position, (slot, enemy) in enumerate(zip(encounter["slots"], enemies), 1):
        try:
            if not isinstance(enemy, dict):
                raise ValueError(tr("Ожидалась запись противника", "Expected an enemy record"))
            card, native_ids = read_encounter(assets, encounter, kind=enemy.get("sourceKind"), source_id=enemy.get("sourceId"))
            validate_enemy(enemy, card, used | native_ids)
            used.add(enemy["id"])
            card["slot"] = slot
            cards.append(card)
        except ValueError as exc:
            raise ValueError(tr(f"Противник {position}: {exc}", f"Enemy {position}: {exc}")) from exc
    if version == 4:
        custom_encounter(assets, project, check_members=True)
    enemies = [{k: v for k, v in e.items() if (k not in ("yaw","damage") or v is not None) and (k not in ("phases","effects","rules") or v)} for e in enemies]
    result=encounter_project(encounter,enemies)
    if project.get("difficulty") is not None:
        from encounter_balance import adjust
        for enemy in enemies:adjust(enemy,project["difficulty"])
        result["difficulty"]=project["difficulty"]
    if project.get("economy") is not None:
        from encounter_balance import rewards
        rewards(enemies,project["economy"])
        result["economy"]=project["economy"]
    if project.get("partyLimit"):
        result["partyLimit"]=cards[0]["partyLimit"]=project["partyLimit"]
    return result,cards


def prepare_document(assets, project):
    if not isinstance(project, dict) or type(project.get("format")) is not int or project["format"] != 5:
        return prepare_roster(assets, project)
    if (project.keys() != {"format", "build", "encounters"} or project["build"] != BUILD
            or not isinstance(project["encounters"], list) or not project["encounters"]):
        raise ValueError(tr("Проверьте сборку и список встреч проекта.", "Check the build and encounter list."))
    used = occupied(assets.game)
    battles, locators, encounters, groups = set(), set(), [], []
    for index, entry in enumerate(project["encounters"], 1):
        try:
            if not isinstance(entry, dict) or entry.get("format") not in (3, 4):
                raise ValueError(tr("Ожидалась встреча с локацией и составом.", "Expected a map and a roster."))
            group, cards = prepare_roster(assets, entry, used)
            locator = group["map"], group["locator"]
            if group["battle"] in battles or locator in locators:
                raise ValueError(tr("Повторяется ID встречи или локатор на карте.", "Duplicate battle ID or map locator."))
            battles.add(group["battle"])
            locators.add(locator)
            used.update(member["id"] for member in group["enemies"])
            encounters.append(group)
            groups.append(cards)
        except ValueError as exc:
            raise ValueError(tr(f"Встреча {index}: {exc}", f"Encounter {index}: {exc}")) from exc
    return dict(format=5, build=BUILD, encounters=encounters), groups


def prepare(game, project):
    with game_assets(game) as assets:
        return prepare_document(assets, project)


def validated_project(game, project):
    return prepare(game, project)[0]


def package(folder, package_id, version, deps, files):
    manifest = dict(format=1, id=package_id, version=version, game_build=BUILD, sdk_api=1,
                    dependencies=[dict(id=k, version=v) for k, v in deps], conflicts=[], files=[])
    payload = []
    for rel, data in files.items():
        path = "BepInEx/plugins/" + rel
        kind = "plugin" if rel.endswith(".dll") else "resource"
        manifest["files"].append(dict(path=path, size=len(data), sha256=digest(data), kind=kind))
        payload.append(("payload/" + path, data))
    archive = folder / f"{package_id}-{version}.svsmod"
    incremental.publish(archive,incremental.segments([("manifest.json", json_bytes(manifest)), *payload]))
    return archive


def creature_record(p, card):
    text_id = 8000000 + 2 * p["id"]
    hero = p["sourceKind"] == "hero"
    creature = dict(id=p["id"], prototype=p["prototype"] if hero else p["sourceId"], nameId=text_id,
                    descriptionId=text_id + 1, name=p["name"], description=f"{p['name']} · {card['en']} #{card['id']}",
                    hp=p["stats"]["hp"], stats=p["stats"], level=p["level"], attacks=p["attacks"], reward=p["reward"],
                    rank=card["rank"], scalePercent=card["scalePercent"], spawn=dict(map=card["map"], battle=card["battle"],
                    locator=card["locator"], slot=card["slot"], x=p["x"], z=p["z"]),
                    ai=dict(source=p["prototype"], compulsoryProbability=100, waitTime=0.3))
    if p.get("rules"):creature["rules"]=p["rules"]
    if p.get("effects"):
        creature["effects"]=[dict(r,id=81000000+p["id"]*10+i) for i,r in enumerate(p["effects"])]
    if p.get("damage"):creature["damage"]=p["damage"]
    if p.get("phases"):creature["phases"]=p["phases"]
    if hero:
        creature["heroSource"] = p["sourceId"]
    if p.get("yaw") is not None:
        creature["spawn"]["yaw"] = p["yaw"]
    return creature


def creature_records(project, cards):
    from encounter_balance import adjust
    from encounter_balance import rewards
    roster=rewards(project["enemies"],project.get("economy"))
    return [creature_record(adjust(enemy,project.get("difficulty")),card) for enemy, card in zip(roster, cards, strict=True)]


def build(p, game, folder, bin_dir):
    project, cards = prepare(game, p)
    if project["format"] == 5:
        groups = [definition(creature_records(group, roster), roster[0])
                  for group, roster in zip(project["encounters"], cards, strict=True)]
        return export_groups(groups, folder, bin_dir, multiple=True)
    return export(creature_records(project, cards), folder, bin_dir, cards[0])


def export(creatures, folder, bin_dir, location=None):
    return export_groups([definition(creatures, location)], folder, bin_dir, multiple=False)


def definition(creatures, location):
    result = {"creatures": creatures}
    if location and location.get("partyLimit"):result["partyLimit"]=location["partyLimit"]
    if location and "custom" in location:
        result["encounter"] = {k: location[k] for k in ("map", "battle", "locator", "center", "radius", "bgm")}
        if "condition" in location["custom"]:
            result["encounter"]["condition"] = location["custom"]["condition"]
    return result


def export_groups(groups, folder, bin_dir, multiple):
    core = MOD / "SDK/Runtime/local.svs.extender-1.0.0.svsmod"
    core_out = folder / core.name
    incremental.publish(core_out,[core.read_bytes()])
    adapter = package(folder, ADAPTER_ID, "1.3.0", [(CORE_ID, ">=1.0.0 <2.0.0")],
                      {"SvsCreatures/SvsCreatures.dll": (bin_dir / "Editor/SvsCreatures.dll").read_bytes()})
    files = {"SvsEditorEncounter/SvsEditorEncounter.dll": (bin_dir / "Editor/SvsEditorEncounter.dll").read_bytes()}
    resources = "SvsEditorEncounter/Resources/"
    if multiple:
        battles = []
        for group in groups:
            battle = group["creatures"][0]["spawn"]["battle"]
            battles.append(battle)
            files[resources + f"encounters/{battle}.json"] = json_bytes(group)
        files[resources + "encounters.json"] = json_bytes(dict(battles=battles))
    else:
        files[resources + "creature.json"] = json_bytes(groups[0])
    encounter = package(folder, PACKAGE_ID, "1.10.0", [(ADAPTER_ID, ">=1.3.0 <2.0.0")], files)
    archives = [core_out, adapter, encounter]
    cli(bin_dir, "verify", *archives)
    return archives


def cli(bin_dir, *args):
    p = subprocess.run([bin_dir / "svs-mod-manager.exe", *args], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    if p.returncode:
        raise ValueError(p.stderr.decode("utf-8", "replace").strip())
    return json.loads(p.stdout)


def build_room(game, bin_dir, output):
    from developer_room import room
    with game_assets(game) as assets:
        catalog = room(assets)
    core = MOD / "SDK/Runtime/local.svs.extender-1.0.0.svsmod"
    incremental.publish(output / core.name,[core.read_bytes()])
    archive = package(output, "local.svs.editor.devroom", "1.1.0", [(CORE_ID, ">=1.0.0 <2.0.0")], {
        "SvsDeveloperRoom/SvsDeveloperRoom.dll": (bin_dir / "Editor/SvsDeveloperRoom.dll").read_bytes(),
        "SvsDeveloperRoom/Resources/room.json": json_bytes(catalog)})
    cli(bin_dir, "verify", output / core.name, archive)
    return dict(path=str(archive), files=[str(output/core.name), str(archive)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["card-art","workspace","media","records","hero-list","hero-save","hero-export","hero-import","hero-rebirth","hero-preview","hero-media","card", "catalog", "quest-scene", "quest-layout", "quest-get", "quest-save", "quest-export", "dialogue-save", "dialogue-export", "skill-get", "skill-save", "skill-export", "skill-battle", "room", "room-package", "room-install", "scene", "overview", "detail", "detail-prefabs", "components", "map-export", "validate", "build", "battle", "battle-full", "load-trial", "load-history", "course-project", "course-lab"])
    parser.add_argument("--quest", type=int)
    parser.add_argument("--skill", type=int)
    parser.add_argument("--map", type=int)
    parser.add_argument("--check-snapshot", action="store_true")
    parser.add_argument("--encounter", type=int)
    parser.add_argument("--locator", type=int)
    parser.add_argument("--center", type=float, nargs=3)
    parser.add_argument("--radius", type=float)
    parser.add_argument("--game", type=Path, default=SOURCE)
    parser.add_argument("--project", type=Path)
    parser.add_argument("--bin", type=Path, default=MANAGER / "gui/bin")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.command=="card-art":
        from stand import TOOLS
        from catalog import GameAssets
        import menu_art
        sys.path.insert(0,str(TOOLS))
        return menu_art.load(GameAssets(args.game,None))
    if args.command=="course-lab":
        from course_labs import command
        return command(args.game,args.bin,json.load(sys.stdin.buffer))
    if args.command=="course-project":
        from course_project import command
        return command(args.game,args.bin,json.load(sys.stdin.buffer))
    if os.environ.get("SVS_STUDIO_ACTIVE") and args.command!="workspace":
        from workspace import TRANSACTION,PROJECTS,checkpoint
        if args.command=="catalog" or (PROJECTS/TRANSACTION).exists():
            checkpoint()
    if args.command=="workspace":
        from workspace import command
        return command(args.game,args.bin,json.load(sys.stdin.buffer))
    if args.command=="media":
        from studio_media import command
        with game_assets(args.game) as a:
            return command(a,args.bin,json.load(sys.stdin.buffer),output=args.output)
    if args.command=="records":
        from records import command
        from workspace import lock,FILE,PROJECTS
        from contextlib import nullcontext
        request=json.load(sys.stdin.buffer)
        with game_assets(args.game) as a:
            with lock(PROJECTS) if (PROJECTS/FILE).is_file() else nullcontext():
                return command(a,request,output=args.output)
    if args.command in ("hero-list","hero-save","hero-export","hero-import","hero-rebirth","hero-preview","hero-media"):
        from hero_editor import command
        return command(args.command,args.game,args.bin,None if args.command=="hero-list" else json.load(sys.stdin.buffer),output=args.output)
    if args.command == "map-export":
        from map_export import export_map
        with game_assets(args.game) as assets:
            return export_map(assets, args.project, args.bin, args.map, args.output,
                              sys.stdin.buffer.read().decode("utf-8") if args.check_snapshot else None)
    if args.command == "catalog":
        from quest_editor import project_file
        from studio_health import verify
        health=verify(args.game)
        data=character_catalog(args.game, scenario_card, include_items=True, include_skills=True, include_quests=True,
                                 quest_project=args.project or project_file())
        data["compatibility"]=health["lines"][0] if health["errors"] else ""
        return data
    if args.command in ("quest-get", "quest-save", "quest-export"):
        from quest_editor import export_quests, project_file, save_quest, snapshot
        path = args.project or project_file()
        with game_assets(args.game) as assets:
            if args.command == "quest-export":
                return export_quests(assets, path)
            if args.quest is None:
                parser.error("--quest")
            return (snapshot(assets, path, args.quest) if args.command == "quest-get"
                    else save_quest(assets, path, args.quest, json.load(sys.stdin)))
    if args.command in ("quest-scene", "quest-layout", "dialogue-save", "dialogue-export"):
        from dialogue_editor import export_dialogues, load_scene, project_file, save_scene
        path = args.project or project_file()
        english = os.environ.get("SVS_EDITOR_LANG") == "en"
        with game_assets(args.game) as assets:
            if args.command == "dialogue-export":
                return export_dialogues(assets, path)
            if args.quest is None:
                parser.error("--quest")
            if args.command == "quest-layout":
                from dialogue_layout import inspect_layout
                return inspect_layout(assets, path, args.quest, english, json.load(sys.stdin))
            if args.command == "dialogue-save":
                return save_scene(assets, path, args.quest, english, json.load(sys.stdin))
            return load_scene(assets, path, args.quest, english)
    if args.command == "skill-battle":
        from skill_editor import project_file
        from skill_battle import run
        if args.skill is None:
            parser.error("--skill")
        return run(args.game,args.project or project_file(),args.skill,json.load(sys.stdin),args.bin)
    if args.command in ("skill-get", "skill-save", "skill-export"):
        from skill_editor import export_skills, project_file, save_skill, snapshot
        path = args.project or project_file()
        with game_assets(args.game) as assets:
            if args.command == "skill-export":
                return export_skills(assets, path, args.bin)
            if args.skill is None:
                parser.error("--skill")
            return (snapshot(assets, path, args.skill) if args.command == "skill-get"
                    else save_skill(assets, path, args.skill, json.load(sys.stdin)))
    if args.command == "room":
        from developer_room import room
        with game_assets(args.game) as assets:
            return room(assets)
    if args.command in ("room-package", "room-install"):
        result = build_room(args.game, args.bin, args.output or export_folder(MOD / "DeveloperRoom/Packages", "DeveloperRoom"))
        if args.command == "room-install":
            from room_install import install
            return install(args.game, result["files"], args.bin)
        return result
    if args.command == "card":
        with game_assets(args.game) as assets:
            return scenario_card(assets, portrait=True)
    if args.command == "components":
        from map_components import components
        with game_assets(args.game) as assets:
            return components(assets, args.map, json.load(sys.stdin.buffer))
    if args.command == "detail":
        from map_detail import detail
        with game_assets(args.game) as assets:
            return detail(assets,args.map,args.output)
    if args.command == "detail-prefabs":
        from map_detail import prefabs
        with game_assets(args.game) as assets:
            return prefabs(assets,args.map,args.output)
    if args.command in ("scene", "overview"):
        with game_assets(args.game) as assets:
            if args.command == "overview":
                return overview(assets, args.map)
            e = (custom_encounter(assets, dict(map=args.map, battle=args.encounter, locator=args.locator,
                 custom=dict(center=dict(zip("xyz",args.center)), radius=args.radius))) if args.center
                 else find_encounter(assets, args.map, args.encounter))
            return scene_surface(assets, e)
    if args.command in ("load-trial", "load-history"):
        from load_trial import history, run as run_load_trial
        if args.command == "load-history":
            return history()
        return run_load_trial(args.game, args.bin, json.load(sys.stdin)["count"])
    if not args.project:
        parser.error(tr("Требуется --project", "--project is required"))
    p = json.loads(args.project.read_text("utf-8-sig"))
    if args.command == "validate":
        return validated_project(args.game, p)
    if args.command == "build":
        output = export_folder(args.project.parent, "Encounters") / (args.project.stem + ".packages")
        archives = build(p, args.game, output, args.bin)
        return dict(path=str(archives[-1]), files=[str(a) for a in archives])
    from battle import run
    if p.get("format") == 5:
        project = validated_project(args.game, p)
        selected = next((e for e in project["encounters"] if e["battle"] == args.encounter), None)
        if selected is None:
            raise ValueError(tr("Выберите встречу проекта для проверки.", "Select a project encounter to test."))
        p = selected
    return run(p, args.game, args.bin, placement=args.command == "battle")


if __name__ == "__main__":
    try:
        result=main()
        if os.environ.get("SVS_STUDIO_ACTIVE") and sys.argv[1] in ("hero-save","hero-export","records","media","dialogue-save","skill-save","quest-save"):
            from workspace import checkpoint
            checkpoint()
        if os.environ.get("SVS_STUDIO_ROOT") and sys.argv[1] not in ("workspace","course-project","course-lab"):
            from studio_health import log
            log(sys.argv[1])
        print(json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        if isinstance(exc,InterruptedError) and os.environ.get("SVS_CATALOG_SESSION") and sys.argv[1]=="catalog":
            print(str(exc),file=sys.stderr)
            sys.exit(130)
        if os.environ.get("SVS_STUDIO_ROOT") and sys.argv[1] not in ("course-project","course-lab"):
            from studio_health import log
            log(sys.argv[1],exc,True)
        if isinstance(exc,OSError) and (exc.errno==28 or getattr(exc,"winerror",None) in (39,112)):
            print(tr("Недостаточно места. Освободите место и откройте проект снова для восстановления.",
                     "Disk full. Free space and reopen the project to recover."),file=sys.stderr)
        else:print(str(exc), file=sys.stderr)
        sys.exit(1)

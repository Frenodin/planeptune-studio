"""Quest cards and native, language-specific scene records."""
import io
import json
import re
from pathlib import PurePosixPath

from editor_text import tr
from scene_commands import apply_commands
from locations import named_locations, patch_revision


TABLES = ("DbQuestMain", "DbQuestSub", "DbQuestSkit", "DbTweetOrder")
QUEST_TEXT = "Assets/Project/AppData/Language/MULTI/Game/PC/Database/StrQuest"
ORDER_TEXT = "Assets/Project/AppData/Patch/101/Language/MULTI/Game/PC/Database/StrTweet"
JP_QUEST = "Assets/Project/AppData/Language/EN/Game/Database/Data/Object/StrQuest"
JP_ORDER = "Assets/Project/AppData/Patch/101/Language/EN/Game/Database/Data/Object/StrTweet"


def scene_index(assets, event_id=None):
    number = "[0-9]*" if event_id is None else f"{event_id:08d}"
    patterns = (f"*/Game/Event/Scenario/scenario_{number}.csv", f"*/Game/Skit/Talk/talk_{number}.csv")
    query = assets.query + "(a.asset glob ? or a.asset glob ?)"
    scenes = {}
    for row in assets.db.execute(query, ("TextAsset", *patterns)):
        path = row[0]
        english = "/Language/EN/" in path
        if ("/Language/" in path and not english) or not (assets.game / row[1]).is_file():
            continue
        key = int(PurePosixPath(path).stem.split("_")[1]), english
        if key not in scenes or patch_revision(path) > patch_revision(scenes[key]["asset"]):
            scenes[key] = assets.info(row)
    return scenes


def names(assets, localized, original):
    jp = {r["id_"]: r["jpText_"].strip() for r in assets.rows(original)[1]}
    return {r["id_"]: (r["jpText_"].strip(), r["enText_"].strip(), jp.get(r["id_"], ""))
            for r in assets.rows(localized)[1]}


REQUIRE_TYPES = (("Без условия", "No requirement"), ("Переменная", "Global variable"), ("Флаг", "Global flag"),
                 ("Появление квеста", "Quest available"), ("Принятие квеста", "Quest accepted"),
                 ("Завершение квеста", "Quest completed"), ("Персонаж в отряде", "Party member"),
                 ("Уровень отряда", "Party level"), ("Кредиты", "Credits"), ("Предмет в запасе", "Item in stock"),
                 ("Число прохождений", "Clear count"), ("Доля веры", "Share rate"), ("Состояние объекта", "Gimmick state"),
                 ("Принятие поручения", "Request accepted"), ("Завершение поручения", "Request completed"),
                 ("Избранная запись", "Favorite post"), ("Блокировка", "Block"), ("Текущая карта", "Current map"),
                 ("Число боёв", "Battle count"), ("Выполнено поручений", "Requests completed"))
OPERATORS = ("", "=", "≠", "<", "≤", ">", "≥")
ORDER_GOALS = (("Найти предмет", "Find item"), ("Победить противника", "Defeat enemy"),
               ("Собрать предмет", "Collect item"), ("Спасти персонажа", "Rescue the NPC"))


def requirement(rule, language, ref):
    kind, func, target, value = (rule[k] for k in ("type_", "func_", "target_", "data_"))
    if kind == 0:
        return ""
    if kind in (5, 14) and func == 1 and value in (0, 1):
        labels = (("Не завершён квест", "Quest incomplete"), ("Завершён квест", "Quest completed")) if kind == 5 else (
            ("Не выполнено поручение", "Request incomplete"), ("Выполнено поручение", "Request completed"))
        return labels[value][language] + " " + ref("quest", target)
    label = REQUIRE_TYPES[kind][language]
    key = f" #{target}" if target or kind in (1, 2, 11) else ""
    operator = OPERATORS[func]
    return f"{label}{key} {operator} {value}" if operator else label + key


def trigger(event, language, ref):
    kind = event["timing_"]
    a, b = event["data_"]
    if kind in (1, 2, 3, 9, 11):
        place = ref("map", a)
        if kind == 1:
            return (f"Карта {place} · точка №{b}", f"Map {place} · locator {b}")[language]
        if kind == 2:
            return (f"Вход на карту {place} · вход №{b}", f"Enter map {place} · entrance {b}")[language]
        if kind == 3:
            return (f"Выход с карты {place} · выход №{b}", f"Leave map {place} · exit {b}")[language]
        label = {9: ("Выбор карты на карте мира", "Select on the world map"),
                 11: ("Перемещение по карте", "Walk on map")}[kind][language]
        return f"{label} {place}"
    if kind == 7:
        return ("При завершении квеста ", "When quest completes · ")[language] + ref("quest", a)
    if kind == 6:
        result = [labels[language] for flag, labels in ((1, ("победа", "win")), (2, ("поражение", "loss")),
                  (4, ("бегство", "escape"))) if b & flag]
        return ("Исход боя", "Battle result")[language] + " · " + ref("enemy", a) + " · " + " / ".join(result)
    if kind == 5:
        return ("Урон противнику ", "Damage to enemy ")[language] + ref("enemy", a) + (" · порог ", " · threshold ")[language] + f"{b}%"
    if kind == 4:
        return ("Начало боя", "Battle start")[language] + " · " + ref("enemy", a)
    if kind == 0:
        return ("Сразу при выполнении условий", "As soon as the requirements are met")[language]
    if kind == 10:
        return ("На карте мира", "On the world map")[language]
    return ("Событие арены", "Arena result")[language] + f" · {a}, {b}"


def next_action(step, language, ref):
    kind = step["next_type_"]
    a, b = step["data_"]
    if not kind:
        return ""
    if kind == 1:
        place = ref("map", a)
        return (f"Переход на карту {place} · вход №{b}", f"Go to map {place} · entrance {b}")[language]
    return {2: ("Переход на карту мира", "Return to the world map"), 3: ("Возврат на базу", "Return to base"),
            4: (f"Начать бой #{a}", f"Start battle #{a}"), 5: (f"Бой в точке {a}, {b}", f"Battle at locator {a}, {b}"),
            6: (f"Концовка #{a}", f"Ending #{a}"), 7: (f"Установить переменную #{a} = {b}", f"Set global variable #{a} = {b}"),
            8: (f"Переместиться в точку события {a}, {b}", f"Move to event locator {a}, {b}")}[kind][language]


def quest_text(row, language, refs):
    def ref(kind, number):
        names = refs.get((kind, number))
        if not names:
            return f"#{number}"
        label = names[language]
        if kind == "quest" and language == 0:
            label = f"«{label}»"
        return f"{label} #{number}"

    if "order_type_" in row:
        start = requirement(row["start_timing_require_"], language, ref)
        kind, target = row["order_type_"], row["target_"]
        if kind == 3:
            goal = ORDER_GOALS[kind][language]
        else:
            verb = ORDER_GOALS[kind][language]
            goal = f"{verb} {ref('enemy' if kind == 1 else 'item', target['target_data_'])} × {target['target_count_']}"
        points = []
        for point in target["target_one_"]:
            if not point["dungeon_id_"]:
                continue
            place = ref("map", point["dungeon_id_"]) + (" · точка №", " · locator ")[language] + str(point["locate_"])
            if kind == 3:
                npc, rescue, complete = point["data_"]
                place += f" · NPC #{npc} · DbNpcTalk #{rescue} / #{complete}"
            points.append(place)
        end = requirement(row["end_timing_require_"], language, ref)
        finish = [goal, *points]
        if end:
            finish.append(("Окончание доступности · ", "Availability ends · ")[language] + end)
        rewards = [f"{ref('item', p['item_id_'])} × {p['count_']}" for p in row["reward_"]["reward_item_"] if p["item_id_"]]
        return dict(start=start or ("Без предварительных условий", "No prerequisites")[language],
                    finish="\n".join(finish), reward="\n".join(rewards))
    event = row["event_"]
    rules = [requirement(rule, language, ref) for rule in event["occur_"]["require_"]]
    rules.append(trigger(event["locate_"], language, ref))
    scene = event["event_id_"]
    finish = [(f"Завершить сцену #{scene}", f"Complete scene #{scene}")[language] if scene else
              ("Отдельное условие завершения не задано", "No separate completion condition is defined")[language]]
    after = next_action(row["next_"], language, ref)
    if after:
        finish.append(("Затем · ", "Then · ")[language] + after)
    share = row["achieve_share_"]
    reward = ("Доля веры", "Shares")[language] + f" +{share}" if share else ""
    return dict(start="\n".join(filter(None, rules)), finish="\n".join(finish), reward=reward)


def quest_context(assets, records=None):
    titles = names(assets, QUEST_TEXT, JP_QUEST)
    orders = names(assets, ORDER_TEXT, JP_ORDER)
    maps = named_locations(assets, [dict(map=r["id_"], fieldText=r["field_name_id_"], areaText=r["area_name_id_"])
                                   for r in assets.rows("DbDungeon")[1]])
    refs = {("map", m["map"]): (m["name"], m["en"]) for m in maps}
    if records is None:
        from catalog_names import LOCALIZED, ORIGINAL
        from item_catalog import item_names, item_tables
        localized = {r["id_"]: r for r in assets.rows(LOCALIZED.removesuffix(".asset"))[1]}
        original = {r["id_"]: r for r in assets.rows(ORIGINAL.removesuffix(".asset"))[1]}
        for _, rows in item_tables(assets):
            for r in rows:
                refs["item", r["id_"]] = item_names(r["name_id_"], localized, original)[:2]
        for key, actor in assets.names.items():
            refs[key] = actor["name"], actor["en"]
    else:
        for r in records:
            refs["item" if "item" in r else r["kind"], r["id"]] = r["name"], r["en"]
    labels = {}
    for table in TABLES:
        order = table == "DbTweetOrder"
        for row in assets.rows(table)[1]:
            number = row["id_"]
            title_id = row["title_id_"] if order else row["name_id_"]
            ru, en, jp = (orders if order else titles).get(title_id, ("", "", ""))
            ru, en = ru or f"Квест #{number}", en or f"Quest #{number}"
            refs["quest", number] = ru, en
            labels[number] = ru, en, jp
    return labels, refs


def quest_details(row, refs, scenes):
    order = "order_type_" in row
    scene = 0 if order else row["event_"]["event_id_"]
    return dict(category=4 if order else row["category_"], nameId=row["title_id_" if order else "name_id_"],
                sceneId=scene, sceneRu=(scene, False) in scenes, sceneEn=(scene, True) in scenes,
                data=json.dumps(row, ensure_ascii=False, indent=2),
                ru=quest_text(row, 0, refs), en=quest_text(row, 1, refs))


def add_quests(assets, catalog, project=None):
    from quest_editor import document, effective_row
    labels, refs = quest_context(assets, catalog["records"])
    scenes = scene_index(assets)
    try:
        entries = document(project)["quests"] if project is not None else {}
    except (ValueError, OSError) as exc:
        entries = {}
        catalog["questProjectError"] = str(exc)
    for table in TABLES:
        source, rows = assets.rows(table)
        for index, native in enumerate(rows):
            number = native["id_"]
            ru, en, jp = labels[number]
            row = native
            error = None
            if str(number) in entries:
                try:
                    row = effective_row(assets, source, native, entries[str(number)])
                except ValueError as exc:
                    error = str(exc)
            detail = quest_details(row, refs, scenes)
            if error:
                detail["conditionError"] = error
            aliases = list(dict.fromkeys(filter(None, (ru, en, jp, row["extend"]["UniqueName_"]))))
            record = dict(kind="quest", id=number, name=ru, en=en, jp=jp, aliases=aliases, source=source,
                          rowIndex=index, quest=detail)
            catalog["records"].append(record)


def find_quest(assets, number):
    for table in TABLES:
        source, rows = assets.rows(table)
        row = next((r for r in rows if r["id_"] == number), None)
        if row is not None:
            return source, row
    raise ValueError(tr("Квест не найден.", "Quest not found.") + f" #{number}")


def quest_scene_source(assets, quest_id, english, quest_project=None):
    from quest_editor import document, effective_row
    src, quest = find_quest(assets, quest_id)
    if quest_project is not None:
        quest = effective_row(assets, src, quest, document(quest_project)["quests"].get(str(quest_id)))
    scene = quest["event_"]["event_id_"] if "event_" in quest else 0
    source = scene_index(assets, scene).get((scene, english)) if scene else None
    if not source:
        raise ValueError(tr("Файл связанной сцены не найден", "The linked scene file was not found") + f" · #{scene}")
    return scene, source


def scene_delimiter(script):
    return ";" if ";" in script.partition("\n")[0].partition(",")[0] else ","


def display_text(text, delimiter):
    punctuation = "，" if delimiter == "," else "；"
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\\n", "\n").replace(punctuation, delimiter)


_MARKER = re.compile(r"</?[A-Za-z][^<>\n]*>|#[A-Z][A-Z_0-9]*|\{\d+(?::[^{}]+)?\}|%(?:\d+\$)?[sdiuf]")


def scene_data(raw, english, edits=None, commands=None):
    """Apply text cells by source identity, then assemble native command blocks."""
    edits = edits or {}
    script = raw.removeprefix("\ufeff")
    delimiter = scene_delimiter(script)
    lines, awards = [], []
    records = list(io.StringIO(script, newline=""))
    applied = set()
    header = {}
    for i, record in enumerate(records, 1):
        body = record.rstrip("\r\n")
        row = body.split(delimiter)
        op = row[0]
        if op == "command":
            header = {key: n for n, key in enumerate(row)}
        elif op in ("eTALK_SET_ALL", "CINEMA_SUBTITLES", "WIPE_TALK"):
            if op == "WIPE_TALK":
                lang = "eng" if english else "jpn"
                speaker, message = header["name_" + lang], header["msg_" + lang]
                voice = header["voice_no"]
            else:
                speaker, message = (5, 10) if english else (4, 8)
                voice = 3
            if len(row) > message and row[message].strip():
                original = text = display_text(row[message], delimiter)
                key = str(i)
                if key in edits:
                    text = display_text(edits[key], delimiter)
                    if any(ord(c) < 32 and c not in "\n\t" for c in text) or _MARKER.findall(text) != _MARKER.findall(original):
                        raise ValueError(tr("Проверьте управляющие символы реплики", "Check the dialogue control characters") + f" · {i}")
                    if text != original:
                        punctuation = "，" if delimiter == "," else "；"
                        row[message] = text.replace("\n", "\\n").replace(delimiter, punctuation)
                        records[i-1] = delimiter.join(row) + record[len(body):]
                    applied.add(key)
                lines.append(dict(line=i, op=op, column=message, voice=row[voice], speaker=row[speaker], original=original, text=text))
    if applied != edits.keys():
        raise ValueError(tr("Проект ссылается на отсутствующую реплику.", "A project entry does not reference a dialogue line."))
    records, blocks, positions = apply_commands(records, delimiter, commands or {})
    for line in lines:
        line["scriptLine"] = positions.get(line["line"], line["line"])
    for i, record in enumerate(records, 1):
        row = record.rstrip("\r\n").split(delimiter)
        if row[0] == "DATABASE_ITEM_ADD" and int(row[2]) > 0:
            awards.append(dict(kind="item", id=int(row[1]), count=int(row[2]), line=i))
        elif row[0] == "DATABASE_UNLOCK_GALLERY_BGM":
            awards.append(dict(kind="bgm", id=int(row[1]), count=1, line=i))
    return dict(lines=lines, awards=awards, blocks=blocks, delimiter=delimiter, script="".join(records))


def read_scene(assets, quest_id, english):
    scene, source = quest_scene_source(assets, quest_id, english)
    _, obj = assets.asset(source["asset"], "TextAsset")
    return dict(id=scene, source=source, **scene_data(obj.read().m_Script, english))

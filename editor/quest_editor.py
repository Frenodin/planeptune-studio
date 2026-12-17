"""Editable native quest requirements, event triggers and completion objectives."""
import json
import msvcrt
import os
import tempfile
import uuid
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from catalog import GameAssets
from editor_text import tr
from item_catalog import item_tables
from quest_catalog import OPERATORS, ORDER_GOALS, REQUIRE_TYPES, TABLES, find_quest, quest_context, quest_details, scene_index
from stand import BUILD, PROJECTS, export_folder, project_document


TIMINGS = (("Сразу", "Immediately"), ("Точка на карте", "Map locator"), ("Вход на карту", "Enter map"),
           ("Выход с карты", "Leave map"), ("Начало боя", "Battle starts"), ("Урон противнику", "Enemy damaged"),
           ("Исход боя", "Battle result"), ("Завершение квеста", "Quest completed"), ("Результат арены", "Arena result"),
           ("Выбор локации на карте мира", "Select a location on the world map"), ("Карта мира", "World map"),
           ("Перемещение по карте", "Walk on map"))
COMPARE = (("Всегда", "Always"),) + tuple((op, op) for op in OPERATORS[1:])


def project_file():
    return Path(os.environ.get("SVS_EDITOR_QUEST_PROJECT") or project_document(PROJECTS, "Quests", "Квесты", ".svsquests.json"))


def document(path):
    if not path.exists():
        return dict(format=1, build=BUILD, quests={})
    doc = json.loads(path.read_text("utf-8-sig"))
    if (not isinstance(doc, dict) or doc.get("format") != 1 or doc.get("build") != BUILD or
            not isinstance(doc.get("quests"), dict)):
        raise ValueError(tr("Неизвестный формат проекта квестов.", "Unrecognized quest project format."))
    for key, entry in doc["quests"].items():
        if (not key.isascii() or not key.isdecimal() or str(int(key)) != key or not isinstance(entry, dict)
                or not isinstance(entry.get("fields"), dict)):
            raise ValueError(tr("Повреждена запись проекта квестов.", "Invalid quest project entry.") + " #" + key)
    return doc


def node(tree, path):
    for part in path:
        tree = tree[part]
    return tree


@dataclass(frozen=True)
class Field:
    path: tuple
    ru: str
    en: str
    options: tuple = ()
    signed: bool = False

    @property
    def key(self):
        return "".join(f"[{p}]" if isinstance(p, int) else "."+p for p in self.path).lstrip(".")

    def check(self, value):
        lo, hi = (-(2**63), 2**63-1) if self.signed else (0, 2**32-1)
        if type(value) is not int or not lo <= value <= hi or (self.options and not 0 <= value < len(self.options)):
            raise ValueError(tr("Недопустимое значение", "Invalid value") + " · " + self.key)


def rule_fields(path):
    return [Field(path+("type_",), "Тип условия", "Requirement", REQUIRE_TYPES),
            Field(path+("func_",), "Сравнение", "Comparison", COMPARE),
            Field(path+("target_",), "ID цели", "Target ID"),
            Field(path+("data_",), "Значение", "Value", signed=True)]


def groups(row):
    if "event_" in row:
        for i in range(len(row["event_"]["occur_"]["require_"])):
            yield f"require{i+1}", f"Условие запуска {i+1}", f"Start requirement {i+1}", rule_fields(("event_", "occur_", "require_", i))
        p = ("event_", "locate_")
        yield "trigger", "Событие запуска", "Start trigger", [
            Field(p+("timing_",), "Событие", "Event", TIMINGS),
            Field(p+("data_", 0), "Параметр 1", "Argument 1"), Field(p+("data_", 1), "Параметр 2", "Argument 2")]
        yield "scene", "Завершение · сцена", "Completion · scene", [Field(("event_", "event_id_"), "ID завершающей сцены", "Completion scene ID")]
    else:
        yield "start", "Условие запуска", "Start requirement", rule_fields(("start_timing_require_",))
        yield "goal", "Завершение · цель поручения", "Completion · request objective", [
            Field(("order_type_",), "Тип цели", "Objective type", ORDER_GOALS),
            Field(("target_", "target_data_"), "ID цели", "Target ID"), Field(("target_", "target_count_"), "Количество", "Quantity")]
        yield "end", "Окончание доступности", "Availability ends", rule_fields(("end_timing_require_",))
        for i in range(len(row["target_"]["target_one_"])):
            p = ("target_", "target_one_", i)
            yield f"point{i+1}", f"Точка задания {i+1}", f"Objective point {i+1}", [
                Field(p+("dungeon_id_",), "ID карты", "Map ID"), Field(p+("locate_",), "Номер точки", "Locator number"),
                Field(p+("data_", 0), "Параметр точки / NPC", "Point parameter / NPC"),
                Field(p+("data_", 1), "Диалог при встрече", "Encounter dialogue"), Field(p+("data_", 2), "Диалог завершения", "Completion dialogue")]


def _validate_links(assets, original, row, custom=None):
    def additional(kind):
        if custom is not None:return custom.get(kind,set())
        from workspace import FILE
        path=PROJECTS/"Records.svsdata.json"
        if not (PROJECTS/FILE).is_file() or not path.is_file():return set()
        from records import Records
        from record_ids import custom as added
        return added(Records(assets,json.loads(path.read_bytes())),kind)
    def reference(value, valid, label):
        if value not in valid:
            raise ValueError(tr("Неизвестный ID", "Unknown ID") + f" · {label} #{value}")

    def ids(table):
        return {r["id_"] for r in assets.rows(table)[1]}

    def quest_ids():
        return additional("story").union(*(ids(t) for t in TABLES[:3]))

    def item_ids():
        return additional("item") | {r["id_"] for _, rows in item_tables(assets) for r in rows}

    def rule(old, new, start):
        if new == old:
            return
        kind, target = new["type_"], new["target_"]
        if (kind, target) != (old["type_"], old["target_"]):
            if kind in (3, 4, 5):
                reference(target, quest_ids(), "Quest")
            elif kind in (13, 14):
                reference(target, ids("DbTweetOrder"), "DbTweetOrder")
            elif kind == 9:
                reference(target, item_ids(), "DbItem")
        if start and kind in (5, 14) and target == row["id_"] and new["func_"] == 1 and new["data_"] == 1:
            raise ValueError(tr("Квест требует собственного завершения для запуска.", "The quest requires its own completion to start."))

    if "event_" in row:
        before, event = original["event_"], row["event_"]
        for old, new in zip(before["occur_"]["require_"], event["occur_"]["require_"], strict=True):
            rule(old, new, True)
        scene = event["event_id_"]
        if scene != before["event_id_"] and scene and not scene_index(assets, scene) and scene-80000000 not in additional("story"):
            raise ValueError(tr("Файл сцены не найден.", "Scene file not found.") + f" #{scene}")
        old, new = before["locate_"], event["locate_"]
        k = new["timing_"]
        a, b = new["data_"]
        if (k, a) != (old["timing_"], old["data_"][0]):
            table = {1:"DbDungeon", 2:"DbDungeon", 3:"DbDungeon", 9:"DbDungeon", 11:"DbDungeon",
                     4:"DbCharaEnemy", 5:"DbCharaEnemy", 6:"DbCharaEnemy"}.get(k)
            if table:
                reference(a, ids(table), table)
            elif k == 7:
                reference(a, quest_ids(), "Quest")
                if a == row["id_"]:
                    raise ValueError(tr("Квест не может запустить сам себя.", "A quest cannot trigger itself."))
        if old != new and ((k == 5 and b > 100) or (k == 6 and b > 7)):
            raise ValueError(tr("Недопустимый параметр события запуска.", "Invalid start trigger argument."))
    else:
        rule(original["start_timing_require_"], row["start_timing_require_"], True)
        rule(original["end_timing_require_"], row["end_timing_require_"], False)
        kind, target, old = row["order_type_"], row["target_"], original["target_"]
        if kind != 3 and (kind, target["target_data_"]) != (original["order_type_"], old["target_data_"]):
            reference(target["target_data_"], ids("DbCharaEnemy") if kind == 1 else item_ids(), "DbCharaEnemy" if kind == 1 else "DbItem")
        if kind != 3 and (kind, target["target_count_"]) != (original["order_type_"], old["target_count_"]) and not target["target_count_"]:
            raise ValueError(tr("Укажите положительное количество для цели.", "Enter a positive quantity for the objective."))
        for p, q in zip(old["target_one_"], target["target_one_"], strict=True):
            if q["dungeon_id_"] and q["dungeon_id_"] != p["dungeon_id_"]:
                reference(q["dungeon_id_"], ids("DbDungeon"), "DbDungeon")


def patched_row(source, native, entry):
    if entry is None:
        return native
    if any(entry.get(k) != source[k] for k in ("asset", "pathID", "sha256")):
        raise ValueError(tr("Изменился источник квеста.", "The quest source has changed.") + f" #{native['id_']}")
    fields = {f.key: f for _, _, _, group in groups(native) for f in group}
    row = deepcopy(native)
    for key, value in entry["fields"].items():
        if key not in fields:
            raise ValueError(tr("Неизвестное поле условия.", "Unknown condition field.") + " " + key)
        f = fields[key]
        f.check(value)
        node(row, f.path[:-1])[f.path[-1]] = value
    return row


def effective_row(assets, source, native, entry, custom=None):
    row = patched_row(source, native, entry)
    if entry is not None:
        _validate_links(assets, native, row, custom)
    return row


def result(assets, path, doc, source, native):
    row = effective_row(assets, source, native, doc["quests"].get(str(native["id_"])))
    sections = []
    for key, ru, en, fields in groups(native):
        values = [dict(key=f.key, ru=f.ru, en=f.en, optionsRu=[x[0] for x in f.options], optionsEn=[x[1] for x in f.options],
                       original=node(native, f.path), value=node(row, f.path)) for f in fields]
        sections.append(dict(key=key, ru=ru, en=en, fields=values))
    _, refs = quest_context(assets)
    scenes = scene_index(assets, row["event_"]["event_id_"]) if "event_" in row else {}
    return dict(detail=quest_details(row, refs, scenes), groups=sections, path=str(path), total=len(doc["quests"]))


def snapshot(assets, path, number):
    source, native = find_quest(assets, number)
    return result(assets, path, document(path), source, native)


def save_quest(assets, path, number, request):
    from editor import atomic
    source, native = find_quest(assets, number)
    receipt = {k: source[k] for k in ("asset", "pathID", "sha256")}
    if request.get("source") != receipt:
        raise ValueError(tr("Источник карточки изменился.", "The card source has changed."))
    changes = request.get("changes")
    sections = {key: fields for key, _, _, fields in groups(native)}
    if not isinstance(changes, dict) or not changes or changes.keys() - sections.keys():
        raise ValueError(tr("Неверный набор условий.", "Invalid condition changes."))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        try:
            doc = document(path)
            saved = doc["quests"].get(str(number))
            current = effective_row(assets, source, native, saved)
            edits = dict(saved["fields"]) if saved else {}
            for key, change in changes.items():
                fields = sections[key]
                actual = {f.key: node(current, f.path) for f in fields}
                if (not isinstance(change, dict) or not all(isinstance(change.get(k), dict) and change[k].keys() == actual.keys()
                        and all(type(v) is int for v in change[k].values()) for k in ("expected", "values"))):
                    raise ValueError(tr("Неполное условие.", "Incomplete condition.") + " " + key)
                if actual != change["expected"] and actual != change["values"]:
                    raise ValueError(tr("Условие изменено в другом окне. Обновите карточку.", "This condition changed in another window. Reload the card."))
                for f in fields:
                    value = change["values"][f.key]
                    f.check(value)
                    if value == node(native, f.path):
                        edits.pop(f.key, None)
                    else:
                        edits[f.key] = value
            if edits:
                doc["quests"][str(number)] = dict(receipt, fields=edits)
            else:
                doc["quests"].pop(str(number), None)
            data = result(assets, path, doc, source, native)
            atomic(path, json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8"))
            return data
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def export_quests(assets, path):
    import UnityPy
    doc = document(path)
    if not doc["quests"]:
        raise ValueError(tr("Сначала сохраните условия квеста.", "Save quest conditions first."))
    tables = {}
    for key, entry in doc["quests"].items():
        src, row = find_quest(assets, int(key))
        tables.setdefault(src["asset"], {})[row["id_"]] = effective_row(assets, src, row, entry)
    reader = GameAssets(assets.game, assets.db)
    bundles = {}
    for asset, edits in tables.items():
        src, obj = reader.asset(asset, "MonoBehaviour")
        tree = obj.read_typetree()
        tree["datas_"] = [edits.get(row["id_"], row) for row in tree["datas_"]]
        obj.save_typetree(tree)
        bundles.setdefault(src["bundle"], []).append((src, obj, tree))
    directory = export_folder(path.parent / "Экспорт", "Quests")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        stage = Path(tmp) / "bundle"
        for relative, group in bundles.items():
            out = stage / relative
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(group[0][1].assets_file.parent.save("lz4"))
            bundle, = UnityPy.load(out.read_bytes()).files.values()
            members = list(bundle.files.values())
            for src, _, expected in group:
                if members[src["member"]].objects[int(src["pathID"])].read_typetree() != expected:
                    raise ValueError(tr("Экспортированная таблица не совпала с проектом.", "The exported table differs from the project."))
        stage.rename(target)
    return dict(path=str(target), bundles=sorted(bundles), total=len(doc["quests"]))

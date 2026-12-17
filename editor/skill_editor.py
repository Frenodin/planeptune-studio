"""Editable DbSkill parameters and a reversible project for the indexed PC build."""
import json
import math
import os
import struct
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from catalog import GameAssets
from catalog_names import LOCALIZED, ORIGINAL
from editor_text import tr
from skill_unlocks import UnlockTable, assignable
from stand import BUILD, MANAGER, PROJECTS, export_folder, project_document

SKILL_ATLAS = "Assets/Project/AppData/Game/Interface/Icon/icon_skill.spriteatlas"
SLOTS = [f"unusual_id_[{i}]" for i in range(10)]
# Indices are DefDatabase enum values in build 11797782. Labels are shared by the card and the editor.
CHOICES = {
    "type": ("Быстрое комбо|Силовое комбо|Пробивающее комбо|Спецнавык|EXE Drive|Эффект предмета|Цепочка",
             "Rush combo|Power combo|Break combo|Special skill|EXE Drive|Item effect|Chain"),
    "skill_effect_": ("Атака|Лечение|Воскрешение|Наложение состояний|Особый эффект", "Attack|Heal|Revive|Apply status|Special effect"),
    "skill_effect_target_": ("На себя|Союзник|Противник|Поле", "Self|Ally|Enemy|Field"),
    "skill_effect_range_": ("Одна цель|В области|Все цели", "One target|Area|All targets"),
    "skill_power_type_": ("По формуле|Фиксированная величина|Процент", "Calculated|Fixed amount|Percentage"),
    "attack_type_": ("Физическая|Магическая", "Physical|Magical"),
    "attribute_type_": ("Без стихии|Огонь|Вода|Ветер|Земля|Свет|Тьма", "None|Fire|Water|Wind|Earth|Light|Dark"),
    "skill_rank_": ("F|E|D|C|B|A|S", "F|E|D|C|B|A|S"),
    "skill_range_": ("Ближняя|Средняя|Дальняя", "Short|Medium|Long"),
}
FIELDS = [
    ("skill_power_", "Сила навыка", "Skill power"), ("break_power_", "Сила пробития", "Break power"),
    ("hit_count_", "Число попаданий", "Hit count"), ("cost_", "Стоимость AP", "AP cost"),
    ("skill_effect_", "Эффект", "Effect"), ("skill_effect_target_", "Цель", "Target"),
    ("skill_effect_range_", "Охват целей", "Target range"), ("skill_power_type_", "Расчёт силы", "Power calculation"),
    ("attack_type_", "Тип атаки", "Attack type"), ("attribute_type_", "Стихия", "Element"),
    ("attribute_power_", "Сила стихии", "Element power"), ("skill_rank_", "Ранг", "Rank"),
    ("skill_range_", "Дистанция", "Distance"), ("scope_", "Радиус (scope)", "Radius (scope)"),
    ("combo_feature_power_", "Сила бонуса комбо", "Combo bonus power"),
]
KEYS = {key for key, _, _ in FIELDS}
SIGNED = {"attribute_power_", "combo_feature_power_"}


def project_file():
    return Path(os.environ.get("SVS_EDITOR_SKILL_PROJECT") or project_document(PROJECTS, "Skills", "Навыки", ".svsskills.json"))


def document(path):
    if not path.exists():
        return dict(format=2, build=BUILD, skills={}, assignments={})
    doc = json.loads(path.read_text("utf-8-sig"))
    if not isinstance(doc, dict) or doc.get("format") not in (1, 2) or doc.get("build") != BUILD or not isinstance(doc.get("skills"), dict):
        raise ValueError(tr("Неизвестный формат проекта навыков.", "Unrecognized skill project format."))
    if doc["format"] == 1:
        doc.setdefault("assignments", {})
    if not isinstance(doc.get("assignments"), dict):
        raise ValueError(tr("Неверная таблица назначений.", "Invalid skill assignments."))
    return doc


def native_values(row):
    return {**{k: row[k] for k, _, _ in FIELDS}, **dict(zip(SLOTS, row["unusual_id_"], strict=True))}


def checked_values(row, changes, status_ids):
    if not isinstance(changes, dict):
        raise ValueError(tr("Ожидался набор параметров навыка.", "Expected skill parameters."))
    original = native_values(row)
    result = {}
    for k, v in changes.items():
        valid = type(v) is int
        if k in SLOTS:
            valid = valid and (v == 0 or v in status_ids)
        elif k in CHOICES and k in KEYS:
            valid = valid and 0 <= v < len(CHOICES[k][0].split("|"))
        elif k == "scope_":
            valid = type(v) in (float, int) and 0 <= v <= 3.4028234663852886e38 and math.isfinite(v)
            if valid:
                v, = struct.unpack("<f", struct.pack("<f", v))
        elif k in SIGNED:
            valid = valid and -(2**31) <= v < 2**31
        elif k in KEYS:
            valid = valid and (1 if k == "hit_count_" else 0) <= v < 2**32
        else:
            valid = False
        if not valid:
            raise ValueError(tr("Недопустимый параметр навыка", "Invalid skill parameter") + " · " + k)
        if v != original[k]:
            result[k] = v
    return result


def add_skills(assets, catalog):
    from item_catalog import item_icons
    source, rows = assets.rows("DbSkill")
    ru = {r["id_"]: r["jpText_"].strip() for r in assets.rows(LOCALIZED[:-6])[1]}
    original = {r["id_"]: r for r in assets.rows(ORIGINAL[:-6])[1]}
    def texts(key):
        row = original.get(key, {})
        return ru.get(key, ""), row.get("enText_", "").strip(), row.get("jpText_", "").strip()

    states = {}
    for row in assets.rows("DbUnusual")[1]:
        name, en, jp = texts(row["name_id_"])
        states[row["id_"]] = dict(id=row["id_"], ru=name or jp, en=en or jp, power=row["power_"],
                                  duration=row["time_"], interval=row["interval_"])
    unlocks = UnlockTable(assets)
    catalog["heroLevelCaps"] = {str(hero): max(levels) for hero, levels in unlocks.levels.items()}
    try:
        doc = document(project_file())
    except (OSError, ValueError) as error:
        doc = dict(skills={}, assignments={})
        catalog["skillProjectError"] = str(error)
    catalog["skillChoices"] = {k: [dict(id=i, ru=r, en=e) for i, (r, e) in enumerate(zip(ru_names.split("|"), en_names.split("|"), strict=True))]
                               for k, (ru_names, en_names) in CHOICES.items()}
    catalog["skillChoices"]["status"] = [dict(id=0, ru="Без состояния", en="No status"), *states.values()]
    catalog["skillFields"] = [dict(key=k, ru=r, en=e, choices=k if k in CHOICES else None) for k, r, e in FIELDS]
    for idx, row in enumerate(rows):
        number = row["id_"]
        ru_name, en, jp = texts(row["name_id_"])
        internal = row["extend"]["UniqueName_"]
        fallback = internal or row["action_name_"] or f"DbSkill #{number}"
        description, description_en, _ = texts(row["description_id_"])
        stock = unlocks.grants(row, {})
        try:
            edits = checked_values(row, doc["skills"].get(str(number), {}), states)
            effective = unlocks.grants(row, doc["assignments"].get(str(number), {}))
        except ValueError as error:
            edits = {}
            effective = stock
            catalog["skillProjectError"] = str(error)
        skill = dict(type=row["skill_type_"], icon=row["icon_name_"], nameId=row["name_id_"], descriptionId=row["description_id_"],
                     description=description, descriptionEn=description_en, values=native_values(row), edits=edits,
                     unlocks=effective, nativeUnlocks=stock, assignable=assignable(row), action=row["action_name_"], vfx=row["target_effect_name_"],
                     direction=row["base_direction_no_"], hddDirection=row["trans_direction_no_"])
        catalog["records"].append(dict(id=number, kind="exe" if skill["type"] == 4 else "skill", name=ru_name or jp or fallback,
                                       en=en or jp or fallback, jp=jp, aliases=list(dict.fromkeys(filter(None, (ru_name, en, jp, internal, fallback, skill["action"])))),
                                       source=source, rowIndex=idx, skill=skill))
    catalog["skillIcons"] = item_icons(assets, {r["icon_name_"] for r in rows if r["icon_name_"]}, SKILL_ATLAS, 72)[1]


def skill_rows(assets):
    return {r["id_"]: r for r in assets.rows("DbSkill")[1]}


def snapshot(assets, path, number):
    row = skill_rows(assets)[number]
    doc = document(path)
    edits = checked_values(row, doc["skills"].get(str(number), {}), {r["id_"] for r in assets.rows("DbUnusual")[1]})
    return skill_result(path, doc, row, edits, UnlockTable(assets))


def skill_result(path, doc, row, edits, table):
    delta = table.checked(row, doc["assignments"].get(str(row["id_"]), {}))
    return dict(edits=edits, assignments=delta, unlocks=table.grants(row, delta), path=str(path),
                total=len(doc["skills"].keys() | doc["assignments"].keys()))


def save_skill(assets, path, number, request):
    from editor import atomic
    import msvcrt
    row = skill_rows(assets)[number]
    states = {r["id_"] for r in assets.rows("DbUnusual")[1]}
    edits = checked_values(row, request["edits"], states)
    table = UnlockTable(assets)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        try:
            doc = document(path)
            changes = doc["skills"]
            if request["expected"] != checked_values(row, changes.get(str(number), {}), states):
                raise ValueError(tr("Навык изменён в другом окне. Откройте его заново.", "Skill changed in another window. Reopen it."))
            if "assignments" in request:
                assignments = doc["assignments"]
                expected = table.checked(row, assignments.get(str(number), {}))
                if request.get("expectedAssignments") != expected:
                    raise ValueError(tr("Назначения уже изменены. Откройте навык заново.", "Assignments have changed. Reopen the skill."))
                delta = table.checked(row, request["assignments"])
                table.grants(row, delta)
                if delta:
                    assignments[str(number)] = delta
                else:
                    assignments.pop(str(number), None)
            doc["format"] = 2
            if edits:
                changes[str(number)] = edits
            else:
                changes.pop(str(number), None)
            atomic(path, json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8"))
            return skill_result(path, doc, row, edits, table)
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def assignment_bindings(table, rows, assignments):
    bindings = []
    for key, changes in assignments.items():
        skill = rows[int(key)]
        for grant in table.grants(skill, changes):
            hero = grant["hero"]
            if hero in table.by_skill[skill["id_"]]:
                continue
            originals = [number for number, owners in table.by_skill.items() if hero in owners and
                         rows[number]["action_name_"] == skill["action_name_"] and rows[number]["skill_type_"] == skill["skill_type_"]]
            if originals:
                bindings.append(dict(hero=hero, skill=skill["id_"], unlock=grant["id"], exe=skill["skill_type_"]==4,
                                     originals=sorted(originals)))
    return bindings


def export_skills(assets, path, bin_dir=MANAGER/"gui/bin"):
    import UnityPy
    doc = document(path)
    changes, assignments = doc["skills"], doc["assignments"]
    if not (changes or assignments):
        raise ValueError(tr("Сначала сохраните правки навыка.", "Save skill edits first."))
    states = {r["id_"] for r in assets.rows("DbUnusual")[1]}
    reader = GameAssets(assets.game, assets.db)
    source, obj = reader.asset("DbSkill.asset", "MonoBehaviour")
    tree = obj.read_typetree()
    verify = {int(source["pathID"]): tree}
    rows = {r["id_"]: r for r in tree["datas_"]}
    for key, fields in changes.items():
        if not key.isdecimal() or str(int(key)) != key or int(key) not in rows:
            raise ValueError("DbSkill #" + key)
        row = rows[int(key)]
        for field, value in checked_values(row, fields, states).items():
            if field in SLOTS:
                row["unusual_id_"][SLOTS.index(field)] = value
            else:
                row[field] = value
    if changes:
        obj.save_typetree(tree)
    bindings = []
    if assignments:
        unlock_source, unlock_obj = reader.asset("DbUnlock.asset", "MonoBehaviour")
        if unlock_obj.assets_file is not obj.assets_file:
            raise ValueError("DbSkill / DbUnlock · " + BUILD)
        unlock_tree = unlock_obj.read_typetree()
        table = UnlockTable(assets)
        table.apply(unlock_tree, rows, assignments)
        bindings = assignment_bindings(table, rows, assignments)
        unlock_obj.save_typetree(unlock_tree)
        verify[int(unlock_source["pathID"])] = unlock_tree
    directory = export_folder(path.parent / "Экспорт", "Skills")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        stage = Path(tmp) / "bundle"
        out = stage / source["bundle"]
        out.parent.mkdir(parents=True)
        out.write_bytes(obj.assets_file.parent.save("lz4"))
        outer, = UnityPy.load(out.read_bytes()).files.values()
        member = list(outer.files.values())[source["member"]]
        if any(member.objects[pid].read_typetree() != expected for pid, expected in verify.items()):
            raise ValueError(tr("Экспортированная таблица навыков не совпала с проектом.", "Exported skill table does not match the project."))
        if bindings:
            plugin = stage / "BepInEx/plugins/StudioSkillAssignments"
            plugin.mkdir(parents=True)
            (plugin / "assignments.json").write_text(json.dumps(bindings, indent=2), "utf-8")
            dll = "StudioSkillAssignments.dll"
            (plugin / dll).write_bytes((bin_dir / "Editor" / dll).read_bytes())
        stage.rename(target)
    return dict(path=str(target), bundle=source["bundle"], adapter=bool(bindings), total=len(changes.keys() | assignments.keys()))

"""Resolve the three display names through each native actor's StrDatabase name_id_."""
from collections import defaultdict

from editor_text import tr

# In the indexed Russian PC build the applied translation occupies jpText_ in
# the effective patch 107. The English language table retains both original texts.
LOCALIZED = "Assets/Project/AppData/Patch/107/Game/Database/Data/Object/StrDatabase.asset"
ORIGINAL = "Assets/Project/AppData/Patch/101/Language/EN/Game/Database/Data/Object/StrDatabase.asset"


def _strings(assets, path, required_ids):
    _, obj = assets.asset(path, "MonoBehaviour")
    strings = {}
    for row in obj.read_typetree()["datas_"]:
        key = row["id_"]
        if key in required_ids:
            if key in strings:
                raise ValueError(tr(f"В таблице {path} повторяется ID имени {key}",
                                    f"Duplicate name ID {key} in {path}"))
            strings[key] = row
    missing = required_ids - strings.keys()
    if missing:
        raise ValueError(tr(f"В таблице {path} отсутствуют ID имён: {sorted(missing)}",
                            f"Missing name IDs in {path}: {sorted(missing)}"))
    return strings


def load_names(assets, heroes, enemies):
    required_ids = {row["name_id_"] for rows in (heroes, enemies) for row in rows}
    localized = _strings(assets, LOCALIZED, required_ids)
    original = _strings(assets, ORIGINAL, required_ids)
    result = {}
    for kind, rows in (("hero", heroes), ("enemy", enemies)):
        for row in rows:
            key = row["name_id_"]
            name = localized[key]["jpText_"].strip()
            jp = original[key]["jpText_"].strip()
            en = original[key]["enText_"].strip()
            if not (name and jp and en):
                raise ValueError(tr(f"Пустое имя в StrDatabase для записи {key}",
                                    f"Empty name for record {key} in StrDatabase"))
            internal_name = row["extend"]["UniqueName_"].strip()
            aliases = list(dict.fromkeys(value for value in (name, jp, en, internal_name) if value))
            result[kind, row["id_"]] = dict(name=name, jp=jp, en=en, aliases=aliases)
    return result


def load_skill_labels(assets, hero_ids, attack_names):
    # In this build each playable character owns the DbSkill block hero ID × 1000.
    # Variants can share a motion. Only show a name if every matching row agrees.
    commands = {motion: key for key, motion in attack_names.items()}
    candidates = defaultdict(set)
    for row in assets.rows("DbSkill")[1]:
        hero = row["id_"] // 1000
        command = commands.get(row["action_name_"])
        if hero in hero_ids and command is not None:
            candidates[hero, command].add(row["name_id_"])
    unique = {key: next(iter(names)) for key, names in candidates.items() if len(names) == 1 and 0 not in names}
    ids = set(unique.values())
    localized = _strings(assets, LOCALIZED, ids)
    original = _strings(assets, ORIGINAL, ids)
    result = {hero: ({}, {}) for hero in hero_ids}
    for (hero, command), key in unique.items():
        ru, en = result[hero]
        ru[command] = localized[key]["jpText_"].strip()
        en[command] = original[key]["enText_"].strip()
    return result


def search_records(assets):
    """Names and game IDs only. Never expose a partially populated editable card."""
    from item_catalog import item_names, item_tables
    from quest_catalog import names, TABLES, QUEST_TEXT, JP_QUEST, ORDER_TEXT, JP_ORDER
    for (kind,number),labels in assets.names.items():
        yield dict(id=number,kind=kind,**labels)
    localized={r["id_"]:r for r in assets.rows(LOCALIZED[:-6])[1]}
    original={r["id_"]:r for r in assets.rows(ORIGINAL[:-6])[1]}
    def label(kind,row,ru,en,jp,*aliases):
        return dict(kind=kind,id=row["id_"],name=ru,en=en,jp=jp,
                    aliases=list(dict.fromkeys(filter(None,aliases))))
    for _,rows in item_tables(assets):
        for row in rows:
            category=row["category_"]
            kind="weapon" if category==1 else "gear" if category in (2,3,4,5) else "item"
            ru,en,jp=item_names(row["name_id_"],localized,original)
            ext=row["extend"]
            yield label(kind,row,ru,en,jp,ru,en,jp,ext["UniqueName_"],ext["SubComment_"] if not row["name_id_"] else "")
    for row in assets.rows("DbSkill")[1]:
        name=row["name_id_"]
        ru=localized.get(name,{}).get("jpText_","").strip()
        en=original.get(name,{}).get("enText_","").strip()
        jp=original.get(name,{}).get("jpText_","").strip()
        internal=row["extend"]["UniqueName_"]
        action=row["action_name_"]
        fallback=internal or action or f"DbSkill #{row['id_']}"
        yield label("exe" if row["skill_type_"]==4 else "skill",row,ru or jp or fallback,
                    en or jp or fallback,jp,ru,en,jp,internal,fallback,action)
    titles=names(assets,QUEST_TEXT,JP_QUEST)
    orders=names(assets,ORDER_TEXT,JP_ORDER)
    for table in TABLES:
        order=table=="DbTweetOrder"
        for row in assets.rows(table)[1]:
            key=row["title_id_" if order else "name_id_"]
            ru,en,jp=(orders if order else titles).get(key,("","",""))
            ru=ru or f"Квест #{row['id_']}"
            en=en or f"Quest #{row['id_']}"
            yield label("quest",row,ru,en,jp,ru,en,jp,row["extend"]["UniqueName_"])

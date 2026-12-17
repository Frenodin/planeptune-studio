"""Inventory cards and foreign keys from the PC game's item and gameplay tables."""
import base64
import io
import json
from pathlib import PurePosixPath

from catalog_names import LOCALIZED, ORIGINAL
from locations import named_locations

BASE_ITEMS = "Assets/Project/AppData/Game/Database/Data/Object/DbItem"
ICON_ATLAS = "Assets/Project/AppData/Game/Interface/Icon/icon_global.spriteatlas"


def item_tables(assets):
    yield assets.rows(BASE_ITEMS)
    pattern = "Assets/Project/AppData/Additional/[0-9][0-9][0-9]/Game/Database/Data/Object/DbItem.asset"
    for row in assets.db.execute(assets.query + "a.asset glob ? order by a.asset", ("MonoBehaviour", pattern)):
        if (assets.game / row[1]).is_file():
            yield assets.rows(row[0].removesuffix(".asset"))


def item_icons(assets, keys, atlas_path=ICON_ATLAS, thumbnail=None):
    source, atlas = assets.asset(atlas_path, "SpriteAtlas")
    atlas = atlas.read()
    encoded = {}
    for name, sprite in zip(atlas.m_PackedSpriteNamesToIndex, atlas.m_PackedSprites, strict=True):
        if name in keys:
            with io.BytesIO() as data:
                image = sprite.read().image
                if thumbnail:
                    image.thumbnail((thumbnail, thumbnail))
                image.save(data, "PNG")
                encoded[name] = base64.b64encode(data.getvalue()).decode("ascii")
    return source, encoded


def item_models(row, fittings, models):
    category = row["category_"]
    _, base, color, alternate, alt_color, _ = row["custom_"]
    variants = {}

    def mesh(role, prefix, number, tint):
        key = f"{prefix}{number:04}_{tint:03}"
        if key in models:
            variants[role, key] = dict(models[key], role=role, modelId=number)

    def parts(role, attachment, tint):
        if not attachment:
            return
        fitting = fittings[attachment]
        for part in fitting["parts_"]:
            if part["model_"]:
                mesh(role, "W" if fitting["category_"]==0 else "A", part["model_"], tint)

    if category==1:
        parts("normal", base, color)
        parts("hdd", alternate, alt_color)
    elif category==3:
        mesh("costume", "C", base, color)
        parts("accessory", alternate, alt_color)
    elif category==4:
        parts("accessory", base, color)
    return list(variants.values())


def item_names(name, localized, original):
    title = localized.get(name, {}).get("jpText_", "").strip() if name else ""
    en = original.get(name, {}).get("enText_", "").strip() if name else ""
    jp = original.get(name, {}).get("jpText_", "").strip() if name else ""
    return title or en or "Без названия", en or title or "Unnamed", jp


def add_items(assets, catalog):
    from weapon_portraits import portraits
    weapons = portraits()
    tables = list(item_tables(assets))
    ru = {r["id_"]:r for r in assets.rows(LOCALIZED.removesuffix(".asset"))[1]}
    original = {r["id_"]:r for r in assets.rows(ORIGINAL.removesuffix(".asset"))[1]}
    fittings = {r["id_"]:r for r in assets.rows("DbAttach")[1]}
    items = {}
    effects = {}
    for source, rows in tables:
        for index, row in enumerate(rows):
            number, category = row["id_"], row["category_"]
            if number in items:
                raise ValueError(f"Duplicate DbItem #{number} in {source['asset']}")
            name, desc = row["name_id_"], row["description_id_"]
            title, en, jp = item_names(name, ru, original)
            kind = "weapon" if category==1 else "gear" if category in (2,3,4,5) else "item"
            models = item_models(row, fittings, assets.equipment_models)
            icon = row["icon_name_"]
            aliases = [title, en, jp, row["extend"]["UniqueName_"], row["extend"]["SubComment_"] if not name else ""]
            details = dict(category=category, stock=row["stock_max_"], buy=row["money_buy_"], sell=row["money_sell_"],
                           nameId=name, descriptionId=desc, icon=icon, uses=[], related=[],
                           description=ru.get(desc, {}).get("jpText_", "").strip() if desc else "",
                           descriptionEn=original.get(desc, {}).get("enText_", "").strip() if desc else "",
                           attributes=row["attribute_"]["power_"], data=json.dumps(row, ensure_ascii=False, indent=2))
            record = dict(id=number, kind=kind, rowIndex=index, source=source, name=title,
                          en=en, jp=jp, aliases=list(dict.fromkeys(v for v in aliases if v)),
                          stats={k.rstrip("_"):v for k,v in row["param_"].items()}, item=details,
                          prefab=models[0] if models else None, prefabVariants=models[1:],
                          model=models[0]["modelId"] if models else 0,
                          modelKey=PurePosixPath(models[0]["asset"]).stem if models else "")
            if kind == "weapon" and record["prefab"]:
                record["portrait"] = weapons[record["modelKey"]]
            owner = row["custom_"][0]
            if category in (1,2,3,4) and owner:
                details["related"].append(dict(relation="wearer", target=f"hero/{owner}", field="custom_[0]"))
            if category==0 and owner:
                effects.setdefault(owner, []).append(number)
            items[number] = record

    enemies = {f"enemy/{r['id']}": r for r in catalog["records"] if r["kind"] == "enemy"}
    native, sources = item_references(assets, items, enemies, effects, ru, original)
    catalog["records"].extend(items.values())
    atlas, icons = item_icons(assets, {r["item"]["icon"] for r in items.values()})
    catalog.update(itemAtlas=atlas, itemIcons=icons, referenceRows=native, referenceSources=sources)


def item_references(assets, items, enemies, effects, ru, original):
    records, sources = {}, {}
    referenced = set()

    def use(item_id, target, relation, field, **values):
        if item_id in items:
            edge = dict(relation=relation, field=field, **values)
            items[item_id]["item"]["uses"].append(dict(edge, target=target))
            referenced.add(target)
            if target in enemies and relation in ("drop", "dropRoll"):
                enemies[target].setdefault("drops", []).append(dict(edge, target=f"DbItem/{item_id}"))

    for table, kind in (("DbCharaPlayer","hero"), ("DbCharaEnemy","enemy")):
        for row in assets.rows(table)[1]:
            target = f"{kind}/{row['id_']}"
            for key in ("equip_weapon_", "equip_costume_", "equip_armor_"):
                use(row[key], target, "equipped", key)
            if kind=="enemy":
                for slot, item_id in enumerate(row["drop_decision_item_num_"]):
                    use(item_id, target, "drop", f"drop_decision_item_num_[{slot}]", slot=slot+1)
                for slot,(item_id,ratio) in enumerate(zip(row["drop_lottery_item_num_"],row["drop_lottery_item_ratio_"],strict=True)):
                    use(item_id, target, "dropRoll", f"drop_lottery_item_num_[{slot}]", slot=slot+1, ratio=ratio)

    maps = named_locations(assets, [dict(map=r["id_"],fieldText=r["field_name_id_"],areaText=r["area_name_id_"])
                                    for r in assets.rows("DbDungeon")[1]])
    maps = {m["map"]:m for m in maps}
    tweet_text = assets.rows("Assets/Project/AppData/Patch/101/Language/MULTI/Game/PC/Database/StrTweet")[1]
    orders = {r["id_"]:r for r in tweet_text}
    shop_names = {1:("Магазин предметов","Item shop"),2:("Магазин оружия","Weapon shop"),
                  3:("Магазин аксессуаров","Accessory shop"),4:("Магазин арены","Arena shop")}
    for table in ("DbShop","DbTreasure","DbInfiniteTreasure","DbLottery","DbTweetOrder","DbBattleArena","DbSkill"):
        source, rows = assets.rows(table)
        sources[table] = source
        for index,row in enumerate(rows):
            number = row["id_"]
            target = f"{table}/{number}"
            if table=="DbShop":
                title, en = shop_names.get(row["shop_type_"],("Магазин","Shop"))
                use(row["item_id_"], target, "shop", "item_id_")
            elif table=="DbTreasure":
                dungeon, loc = row["dungeon_id_"], row["locate_"]
                place = maps.get(dungeon, {})
                title = f"{place.get('name') or 'Карта'} #{dungeon} · локатор {loc}"
                en = f"{place.get('en') or 'Map'} #{dungeon} · locator {loc}"
                for slot,(item_id,qty) in enumerate(zip(row["item_id_"],row["item_stock_"],strict=True)):
                    use(item_id, target, "chest", f"item_id_[{slot}]", quantity=qty)
            elif table=="DbInfiniteTreasure":
                floors = f"{row['start_floor_number_']}–{row['end_floor_number_']}"
                title, en = "Этажи "+floors, "Floors "+floors
                use(row["item_id_"], target, "floor", "item_id_")
            elif table=="DbLottery":
                if row["data_type_"]!=0:
                    continue
                group = str(row["group_id_"])
                title, en = "Группа #"+group, "Group #"+group
                use(row["data_"], target, "lottery", "data_", ratio=row["ratio_"],
                    quantity=row["count_min_"], maxQuantity=row["count_max_"])
            elif table=="DbTweetOrder":
                text = orders[row["title_id_"]]
                title, en = text["jpText_"].strip(), text["enText_"].strip()
                if row["order_type_"] in (0,2):
                    objective = row["target_"]
                    use(objective["target_data_"], target, "objective", "target_.target_data_", quantity=objective["target_count_"])
                for slot,award in enumerate(row["reward_"]["reward_item_"]):
                    use(award["item_id_"], target, "orderReward", f"reward_.reward_item_[{slot}].item_id_", quantity=award["count_"])
            elif table=="DbBattleArena":
                battles = ", ".join("#"+str(i) for i in row["battle_id_"] if i)
                title, en = "Бои "+battles, "Battles "+battles
                for slot,award in enumerate(row["reward_"]["reward_item_"]):
                    use(award["item_id_"], target, "arenaReward", f"reward_.reward_item_[{slot}].item_id_", quantity=award["count_"])
            else:
                if number not in effects:
                    continue
                name = row["name_id_"]
                title, en = ru.get(name,{}).get("jpText_",""), original.get(name,{}).get("enText_","")
                for item_id in effects[number]:
                    items[item_id]["item"]["related"].append(dict(target=target, relation="effect", field="custom_[0]"))
                referenced.add(target)
            if target in referenced:
                records[target] = dict(table=table, id=number, rowIndex=index, name=title, en=en,
                                       data=json.dumps(row,ensure_ascii=False,indent=2))
    return records, sources

"""Resolve the selected hero's wearable items and the mounting points specified by DbAttach."""
from pathlib import PurePosixPath

from editor_text import tr
from item_catalog import item_tables


def socket_name(locate):
    # DbModel.LocateID in the installed PC build.
    if locate in (10, 11):
        return "LOC_WR01" if locate == 10 else "LOC_WL01"
    if 12 <= locate <= 26:
        return f"LOC_A{locate - 11:02}"
    if 27 <= locate <= 38:
        return f"LOC_T{locate - 26:02}"
    raise ValueError(f"DbAttach · LocateID {locate}")


def attachment_parts(fittings, models, number, color):
    if not number:
        return []
    fitting = fittings[number]
    prefix = "W" if fitting["category_"] == 0 else "A"
    parts = []
    for part in fitting["parts_"]:
        model = part["model_"]
        if not model:
            continue
        locate = part["locate_"]
        key = f"{prefix}{model:04}_{color:03}"
        if key not in models and locate in (36, 37):
            # The twins' records reserve two processor slots without a published prefab.
            continue
        parts.append(dict(socket=socket_name(locate), asset=models[key]["asset"], model=model, attachment=number))
    return parts


def resolve_outfit(assets, form_asset, hero_id, weapon_id, costume_id, accessory_id, processors):
    heroes = {r["id_"]: r for r in assets.rows("DbCharaPlayer")[1]}
    hero = heroes[hero_id]
    models = assets.equipment_models
    base = f"C{hero['base_model_num_']:04}_{hero['base_color_num_']:03}"
    transformed = f"C{hero['trans_model_num_']:04}_{hero['trans_color_num_']:03}"
    stem = PurePosixPath(form_asset).stem
    if stem not in (base, transformed) or not any(p["asset"] == form_asset for p in assets.character_prefabs.get(stem, ())):
        raise ValueError(tr("Форма не принадлежит выбранному герою.", "This form does not belong to the selected hero."))
    hdd = stem == transformed and transformed != base
    items = {r["id_"]: r for _, rows in item_tables(assets) for r in rows}
    fittings = {r["id_"]: r for r in assets.rows("DbAttach")[1]}

    def item(number, category):
        row = items.get(number)
        if row is None or row["category_"] != category or row["custom_"][0] not in (0, hero_id):
            raise ValueError(tr("Предмет не подходит этому герою или слоту.", "This item does not fit this hero or slot.") + f" #{number}")
        return row["custom_"]

    def add(slot, number, attachment, color):
        parts.extend(dict(p, slot=slot, item=number) for p in attachment_parts(fittings, models, attachment, color))

    parts = []
    costume = item(costume_id, 3)
    normal_body = models[f"C{costume[1]:04}_{costume[2]:03}"]["asset"]
    body = form_asset if hdd or PurePosixPath(normal_body).stem == stem else normal_body
    if hdd and processors:
        add("processor", 0, hero["trans_parts_attach_"], hero["trans_parts_color_"])
    if weapon_id:
        weapon = item(weapon_id, 1)
        offset = 3 if hdd else 1
        add("weapon", weapon_id, weapon[offset], weapon[offset+1])
    if accessory_id == -1:
        if not hdd:
            add("costume", costume_id, costume[3], costume[4])
    elif accessory_id:
        accessory = item(accessory_id, 4)
        add("accessory", accessory_id, accessory[1], accessory[2])
    return dict(body=body, model=int(PurePosixPath(body).stem[1:5]), form="hdd" if hdd else "normal",
                weapon=weapon_id, costume=costume_id, accessory=accessory_id, parts=parts,
                socketReference=normal_body if hdd and accessory_id > 0 else None)

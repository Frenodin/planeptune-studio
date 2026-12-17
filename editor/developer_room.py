"""Exhibits assembled from the installed actor, equipment and attachment tables."""
from catalog_names import LOCALIZED, ORIGINAL, _strings
from item_catalog import BASE_ITEMS
from fitting import attachment_parts
from stand import BUILD

ITEM_TABLE = BASE_ITEMS + ".asset"


def room(assets):
    models = {key: info["asset"] for key, info in assets.equipment_models.items()}
    equipment, obj = assets.asset(ITEM_TABLE, "MonoBehaviour")
    weapons = [r for r in obj.read_typetree()["datas_"] if r["category_"] == 1]
    name_ids = {r["name_id_"] for r in weapons}
    ru, en = _strings(assets, LOCALIZED, name_ids), _strings(assets, ORIGINAL, name_ids)
    attach_source, fittings = assets.rows("DbAttach")
    fittings = {r['id_']: r for r in fittings}
    stands = []

    def mounted(number, color):
        return attachment_parts(fittings, assets.equipment_models, number, color)

    player_source, heroes = assets.rows("DbCharaPlayer")
    for r in heroes:
        hero = r["id_"]
        names = assets.names["hero", hero]
        has_hdd = (r["base_model_num_"], r["base_color_num_"]) != (r["trans_model_num_"], r["trans_color_num_"])
        for form in (("normal", "base"), ("hdd", "trans")) if has_hdd else (("guest", "base"),):
            kind, prefix = form
            asset = models[f"C{r[prefix+'_model_num_']:04}_{r[prefix+'_color_num_']:03}"]
            stands.append(dict(kind=kind, id=hero, name=names["name"], en=names["en"], jp=names["jp"],
                               asset=asset, source=player_source["asset"], owner=hero, defaultWeapon=r["equip_weapon_"],
                               parts=mounted(r["trans_parts_attach_"], r["trans_parts_color_"]) if kind == "hdd" else [],
                               level=r["level_"], hp=r["param_"]["hp_"], scale=r["size_adjust_"]/100))
    for form in [s for s in stands if s["kind"] == "hdd"]:
        for part in form["parts"]:
            suffix = " · " + part["socket"]
            stands.append(dict(kind="part", id=part["model"], owner=form["id"], name=form["name"]+suffix,
                               en=form["en"]+suffix, jp=form["jp"]+suffix, source=attach_source["asset"],
                               attachment=part["attachment"], socket=part["socket"], asset=part["asset"], scale=1))
    enemy_source, enemies = assets.rows("DbCharaEnemy")
    for r in enemies:
        names = assets.names["enemy", r['id_']]
        key = f"C{r['base_model_num_']:04}_{r['base_color_num_']:03}"
        stands.append(dict(kind="enemy", id=r["id_"], name=names["name"], en=names["en"], jp=names["jp"],
                           asset=models[key], source=enemy_source["asset"], level=r["level_"], hp=r["param_"]["hp_"],
                           scale=r["size_adjust_"]/100))
    for r in weapons:
        owner, base, base_color, trans, trans_color, _ = r["custom_"]
        name = r["name_id_"]
        base_parts, trans_parts = mounted(base, base_color), mounted(trans, trans_color)
        stands.append(dict(kind="weapon", id=r["id_"], owner=owner, name=ru[name]["jpText_"].strip(),
                           en=en[name]["enText_"].strip(), jp=en[name]["jpText_"].strip(), source=equipment["asset"],
                           parts=base_parts, transformed=trans_parts, asset=base_parts[0]["asset"], scale=1))
    return dict(build=BUILD, attachmentSource=attach_source["asset"], stands=stands)

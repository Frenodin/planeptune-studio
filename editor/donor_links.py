"""Read the material slots of a single indexed ISM2 without decoding its images."""
import json
from pathlib import Path
import sys


def slots(view):
    surfaces = view.get("surfaces", {})
    return [dict(name=name, triangles=len(indices), images=list(dict.fromkeys(surfaces.get(name, ()))))
            for name, indices in view["parts"].items()]


def read(root, cli, game, archive, name, index):
    from donor_model import ism_layout
    from rebirth_build import open_donor
    if game in (1,2,3,4,5,15,16,17) and (name.partition("#")[0].lower().endswith(".mgp2")
            or "@model/" in name and name.endswith(".mgp2")):
        from donor_battle_parts import slots as indexed_slots
        return indexed_slots(open_donor(dict(game=game, folder=root), Path(cli).parent),archive,name,index)
    if game in (1,2,3,4,5,15,16,17) and "@model/" in name:
        from donor_cl3_children import slots as indexed_slots
        return indexed_slots(open_donor(dict(game=game, folder=root), Path(cli).parent),archive,name,index)
    if game in (6,7,18,19) and not name.startswith("unity/"):
        from donor_unity_prefab import slots as indexed_slots
        return indexed_slots(open_donor(dict(game=game, folder=root), Path(cli).parent),archive,name,index)
    if game==13 or (game in (6,7,18,19) and name.startswith("unity/")):
        if game==13:from donor_ue_preview import slots as indexed_slots
        else:from donor_unity_preview import slots as indexed_slots
        return indexed_slots(open_donor(dict(game=game, folder=root), Path(cli).parent),archive,name,index)
    if game in (8,9,10,11,14):
        if game==11 and name.partition("#")[0].lower().endswith(".exi"):
            from donor_noire_extra import slots as indexed_slots
        elif game==14 and name.partition("#")[0].lower().endswith(".dae"):
            from donor_ps3_assets import slots as indexed_slots
        elif game==14 and "@model/" in name:
            from donor_inner_pssg import slots as indexed_slots
        else:
            from donor_legacy_model import slots as indexed_slots
        return indexed_slots(open_donor(dict(game=game, folder=root), Path(cli).parent),archive,name,index)
    if game in (12,20,21):
        if game==12:from virtual_preview import slots as indexed_slots
        elif game==20:from super_rpg import slots as indexed_slots
        else:from viir import slots as indexed_slots
        return indexed_slots(open_donor(dict(game=game, folder=root), Path(cli).parent),archive,name,index)
    # Two VII attachments retain an asset number after the ISM2 extension.
    numbered=game==4 and name.lower() in (
        "model/attach/t2440/model.ism2a05756", "model/attach/t5210/model.ism2a01116")
    if not numbered and (game not in (1, 2, 3, 4, 5, 15, 16, 17)
                         or not name.split("#")[0].lower().endswith(".ism2")):
        raise ValueError("ISM2")
    source = open_donor(dict(game=game, folder=root), Path(cli).parent)
    return slots(ism_layout(source, archive, name, index)[0])


if __name__ == "__main__":
    root, cli, game, archive, name, index = sys.argv[1:]
    print(json.dumps(read(root, cli, int(game), archive, name, int(index))))

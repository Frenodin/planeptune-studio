"""Neptune in PC Superdimension Neptune VS Sega Hard Girls (571530)."""
from struct import unpack_from
from rebirth_hero import table, unique
from megadimension import tid

SYSTEM = "data/SYSTEM00000.pac"
MODELS = "data/GAME200000.pac"
PORTRAITS = "data/GAME00000.pac"


def equipment(player_data, item_data):
    players, _ = table(player_data, 1528)
    items, strings = table(item_data, 296)
    p = unique(row for row in players if row[14:50].partition(b"\0")[0] == b"Neptune")
    hero = unpack_from("<H", p, 8)[0]
    portrait = unpack_from("<H", p, 60)[0]
    if (hero, portrait) != (2, 2):
        raise ValueError("SHG · Neptune ID")
    forms = {}
    for kind, offset, category, expected in (("normal", 372, 3, 5), ("hdd", 380, 5, 301)):
        item_id = unpack_from("<I", p, offset)[0]
        item = unique(row for row in items if unpack_from("<I", row, 4)[0] == item_id)
        hdd = kind == "hdd"
        model = unpack_from("<H", item, 18 if hdd else 12)[0]
        variant = unpack_from("<H", item, 82 if hdd else 14)[0]
        if (model, variant, unpack_from("<H", item, 160)[0]) != (expected, 1, category):
            raise ValueError("SHG · "+kind+" equipment")
        pos = unpack_from("<I", item, 8)[0]
        label = strings[pos:strings.index(0, pos)].decode("cp932")
        root = f"model/chara/{model:03}/"
        picture = "picture/chara/" + ("trans/" if hdd else "") + f"{portrait:03}.tid"
        forms[kind] = dict(itemId=item_id, item=label, modelId=model, mesh=root+"002.ism2",
                           meshArchive=MODELS, portrait=picture, textureSet=variant,
                           textureRoot=root+f"texture/{variant:03}/")
    return hero, forms


def neptune(source, preview=None):
    records = []
    def load(name, archive):
        record = source.choose(name, archive)
        data = source.read(record)
        records.append(source.provenance(record, data))
        return data

    hero, forms = equipment(load("database/stcharaplayer.gbin", SYSTEM), load("database/stitem.gbin", SYSTEM))
    for kind, form in forms.items():
        mesh = load(form["mesh"], form["meshArchive"])
        if len(mesh)<20 or mesh[:4]!=b"ISM2" or unpack_from("<I", mesh, 16)[0]!=len(mesh):
            raise ValueError("SHG · "+form["mesh"])
        textures = {key:tid(load(form["textureRoot"]+key+".tid", MODELS))
                    for key in ("body_c","face_c","hair_c")}
        picture = tid(load(form["portrait"], PORTRAITS))
        if preview:
            preview(kind, picture, textures)
        form["textures"] = {key:list(image.size) for key,image in textures.items()}
    return dict(format=1, app=source.app, game=source.game, playerId=hero, player="Neptune",
                forms=forms, sources=records)


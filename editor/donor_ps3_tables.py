"""The original PS3 release stores list and text data in STCM2B exports."""
import re
from struct import Struct

from donor_gbin import label, require

# Width in bytes. These tables predate the GBIN field descriptors.
WIDTH = {
    "CHARA":232, "GOODS":36, "WEAPON":96, "GUARD":100, "ACCESSORY":112, "COSTUME":100,
    "ATTACHMENT":72, "ITEM":20, "MATERIAL":20, "COLLECT":16, "SKILL":144, "SKILL_ITEM":88,
    "EFFECT":104, "PROGRESS":76, "INFO_GATHER":60, "EVENT":24, "DRIFT":20, "TOWN":12,
    "WORLD":44, "SHOP_LINEUP":64, "DUNGEON":280, "DUNGEON_MODEL":32, "DUNGEON_LINK":56,
    "DUNGEON_PUT":56, "DUNGEON_SENSE":32, "BATTLE":36, "BATTLE_ENEMY":92,
    "BATTLE_ARRANGE":44, "BATTLE_TUTORIAL":16, "CHARA_MODEL":192, "LVUP_EXP":20,
    "LVUP_STATUS":92, "GALLERY":368, "RADIO":60,
}


def text_rows(data, start, name, encoding):
    # Work in bytes so multi-byte text does not shift the displayed offsets.
    matches = list(re.finditer(rb"(?m)^[ \t]*(\d{8}):", data))
    require(len(matches) <= 50000, "STCM2 text count")
    for i, match in enumerate(matches):
        end = matches[i+1].start() if i+1 < len(matches) else len(data)
        raw = data[match.end():end]
        value = label(re.split(rb";(?=\s*(?:\r?\n|\0|$))", raw, 1)[0], encoding)
        source = data[0 if not i else match.start():end].rstrip(b"\0")
        yield dict(key=str(int(match[1])), kind=name, offset=start+match.start(),
                   text=value or match[1].decode(), fields=label(source, encoding))


def title_index(related):
    result = {}
    if related is not None:
        from donor_stcm import commands
        try:
            for row in commands(related("text/en/main.dat"), game=14, path="text/en/main.dat"):
                if row["kind"].startswith("TEXT_NAME_"):
                    key = (row["kind"][10:], int(row["key"]))
                    result[key] = None if key in result else row["text"]
        except (KeyError, OSError, ValueError):
            return {}
    return result


def records(data, start, name, titles):
    section = name.removeprefix("GD_ROOT_")
    width = WIDTH[section]
    fmt = Struct(">"+str(width//4)+"I")
    require(len(data) % width == 0 and 0 < len(data)//width <= 50000, "STCM2 "+name)
    for i, row in enumerate(fmt.iter_unpack(data)):
        key = row[1] if section in ("WORLD", "DUNGEON_LINK", "GALLERY") else row[0]
        if section == "PROGRESS":
            key = i
        # A few names are shared across records. Preserve both numeric fields.
        title = titles.get((section, row[1])) if key == row[1] else None
        text = title or f"{section}   #{key}"
        fields = [f"{name}   [{i}]   ·   {width} B"]
        if section == "GALLERY":
            filename = label(data[i*width+16:(i+1)*width-4])
            if filename:
                fields.append(filename)
        fields.extend(f"+{4*j:03}   {v}" for j,v in enumerate(row))
        yield dict(key=str(key), kind=name, offset=start+i*width, text=text,
                   fields="\n".join(fields), link="text/en/main.dat" if title else "")

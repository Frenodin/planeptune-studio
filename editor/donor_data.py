"""Read selected game tables and scripts as data only. No command execution."""
import json
from pathlib import Path
import re
import sys

from donor_cl3 import scripts
from donor_gbin import require, table
from donor_stcm import commands


def decode(raw, path, game, *, related=None, paths=None, archive=""):
    raw = bytes(raw)
    if raw[:4] in (b"CL3L", b"CL3B"):
        return scripts(raw, path, game, related=related, archive=archive)
    if raw.startswith(b"STCM2"):
        return commands(raw, path=path, game=game, related=related, archive=archive)
    return table(raw, path, game, related=related, paths=paths, archive=archive)


def stars_data(source, archive, name, index):
    from virtual_stars import MASTER
    match = re.fullmatch(r"(\d{3})/([^#]+)#(0|[1-9]\d*)", name)
    require(match, "Virtual Stars path")
    i, j = int(match[1]), int(match[3])
    actual, items = source.table(i)
    require(actual == archive and 0 <= j < len(items), "Virtual Stars archive")
    ordinal = j
    for p in sorted((source.root/MASTER).glob("GxArchivedFile???.dat")):
        if p.stem[-3:] == match[1]:
            break
        ordinal += len(source.table(int(p.stem[-3:]))[1])
    _, _, kind, _, key, fmt = items[j]
    expected = source.labels.get((i, j), f"{key:08x}-{fmt:08x}.{kind}")
    require(index == ordinal and expected == match[2] and kind in ("gbin", "gstr", "CL3"),
            "Virtual Stars identity")
    return decode(source.read(i, j, kind), name, source.game, archive=archive)


def indexed_data(source, archive, name, index):
    from donor_model import ism_source
    raw, paths, local = ism_source(source, archive, name, index)
    game = source.game
    if game >= 14 and re.search(r"(?:motionportrait|skill)\d*\.gbin#", name, re.I):
        paths = paths.keys() | {key.lower() for key in source.table("GAME2" if game == 17 else "game")}

    def related(key):
        if game == 5 and key.endswith(".gstr"):
            # SHG ships separate archives with the same internal names.
            language = next((tag for tag in ("_CN", "_JP") if tag in archive.upper()), "")
            row = source.choose(key, "data/SYSTEM"+language+"00000.pac")
            require(0 < row.size <= 32 << 20, "GSTR size")
            return source.read(row)
        if game in (15, 16, 17) and key.endswith(".gstr"):
            system = "SYSTEM" if game == 17 else "system"
            records = source.table(system)
            match, = (k for k in records if k.lower() == key)
            require(0 < records[match][-1] <= 32 << 20, "GSTR size")
            return source.read(system, match)
        return local(key)

    return decode(raw, name, game, related=related, paths=paths, archive=archive)


def read(root, cli, game, archive, name, index):
    from rebirth_build import open_donor
    require(1 <= game <= 21, "Source")
    source = open_donor(dict(game=game, folder=root), Path(cli).parent)
    if game in (20,21):
        if game == 20:from super_rpg import data_rows
        else:from viir_data import data_rows
        lines = data_rows(source, archive, name, index)
    elif game == 11 and name.lower().split("#")[0].endswith(".mdl"):
        from noire_mdl import node_rows
        lines = node_rows(source, archive, name)
    elif game == 12 and name.lower().split("#")[0].endswith((".gbin", ".gstr", ".cl3")):
        lines = stars_data(source, archive, name, index)
    elif game == 12:
        from virtual_nodes import node_rows
        lines = node_rows(source, archive, name)
    elif game in (6,7,8,9,10,11,13,18,19):
        from donor_structured import data_rows
        lines = data_rows(source, archive, name, index)
    elif game in (1,2,3,16,17) and name.lower().split("#")[0].endswith(".ism2"):
        from donor_model import ism_source
        from donor_static import node_rows
        lines = node_rows(ism_source(source, archive, name, index)[0])
    else:
        lines = indexed_data(source, archive, name, index)
    size = 0
    records = []
    for row in lines:
        size += len(row["fields"])+len(row["text"])+128
        require(size <= 28 << 20 and len(records) < 50000, "Preview limit")
        records.append(row)
    require(records, "0")
    return records


if __name__ == "__main__":
    root, cli, game, archive, name, index = sys.argv[1:]
    result = json.dumps(read(root, cli, int(game), archive, name, int(index)), ensure_ascii=False)
    require(len(result) <= 32 << 20, "Preview limit")
    print(result)

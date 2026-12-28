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


def indexed_data(source, archive, name, index):
    from donor_model import ism_source
    if source.game in (1,3,5) and re.fullmatch(r"dl[0-9]{2}\.cpk",name,re.I):
        from rebirth import CPK_BASE
        parent=source.choose(name,archive)
        require(parent.index==index and parent.dlc,"DLC container")
        if parent.size==5:
            marker=source.read(parent)
            require(marker.lower()==b"dummy","DLC placeholder")
            return [dict(key="0",kind="DLC",offset=0,text=marker.decode("ascii"),fields="5 B")]
        entries=source.cpk_members.get(archive)
        require(entries and all(r.name.startswith(name.lower()+"/") for r in entries),"DLC CPK")
        return (dict(key=str(r.index),kind="CPK",offset=r.offset,text=r.name,
                     fields=f"#{r.index}   ·   TOC {r.index-CPK_BASE}   ·   0x{r.offset:X}   ·   {r.stored} → {r.size} B")
                for r in entries)
    if source.game==4 and name.lower()=="contents.arc":
        from rebirth import ARC_BASE
        parent=source.choose(name,archive)
        require(parent.index==index and archive in source.arc_members,"VII DLC archive")
        # Offsets and sizes refer to the uncompressed ARC. No member data
        # is needed to list the directory, even for the largest DLCs.
        return (dict(key=str(r.index),kind="ARC2",offset=r.offset,text=r.name,
                     fields=f"#{r.index}   ·   node {r.index-ARC_BASE}   ·   0x{r.offset:X}   ·   {r.size} B")
                for r in source.arc_members[archive])
    raw, paths, local = ism_source(source, archive, name, index)
    game = source.game
    if game==14 and name.partition("#")[0].lower().endswith(".co3"):
        from donor_co3 import Sprite
        return Sprite(raw).rows()
    if game == 4:
        from donor_data_vii import tables
        selected = tables(raw, name)
        if selected is not None:
            return selected
    if game in (1,2,3,4,5,14,15,16,17):
        from donor_legacy_tables import tables
        selected = tables(raw,name,game,source,archive)
        if selected is not None:
            return selected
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
    from donor_ffu import supported as is_font
    classic=game<=5 or game in (15,16,17)
    if classic:
        from donor_ism_diagnostics import supported as is_mesh_data
        from donor_battle_parts import supported as is_effect
        from donor_scope import supported as is_scope
        from donor_auxiliary import matches as is_auxiliary
    if game==14:from donor_ps3_assets import supported as is_ps3_asset
    if game==11:from donor_noire_extra import supported as is_noire_extra
    if game in (12,21):from donor_collision import supported as is_collision
    require(1 <= game <= 22, "Source")
    source = open_donor(dict(game=game, folder=root), Path(cli).parent)
    if game==22:
        from vita_tamsoft import data_rows
        lines=data_rows(source,archive,name,index)
    elif game in (12,21) and is_collision(game,name):
        from donor_collision import Collision
        lines=Collision(source,archive,name,index).rows()
    elif game==21 and name.partition("#")[0].lower().endswith(".collision"):
        from donor_collision import scene_presets
        lines=scene_presets(source,archive,name,index)
    elif is_font(game,name):
        from donor_ffu import font
        lines=font(source,archive,name,index).rows()
    elif game in (6,7,18,19) and name.partition("#")[0].lower().endswith(".cpk"):
        from donor_bank_index import rows
        lines=rows(source,archive,name,index)
    elif classic and is_auxiliary(source,archive,name,index):
        from donor_auxiliary import data_rows
        lines=data_rows(source,archive,name,index)
    elif classic and is_effect(game,name):
        from donor_battle_parts import data_rows
        lines=data_rows(source,archive,name,index)
    elif classic and is_scope(game,name):
        from donor_scope import data_rows
        lines=data_rows(source,archive,name,index)
    elif game==14 and is_ps3_asset(name):
        from donor_ps3_assets import data_rows
        lines=data_rows(source,archive,name,index)
    elif game==11 and is_noire_extra(name):
        from donor_noire_extra import data_rows
        lines=data_rows(source,archive,name,index)
    elif game==11 and name.lower().partition("#")[0].endswith((".env",".mpb",".amb",".ma",".ssa")):
        from donor_legacy_data import indexed
        from donor_legacy_tables import tables
        lines=tables(indexed(source,archive,name,index)[0],name,game,source,archive)
    elif (game in (12,21) and name.lower().endswith((".usm",".xwb",".xsb",".xgs")) or
          game==13 and name.lower().endswith((".acb",".awb",".acf",".usm"))):
        from donor_loose_media import data_rows
        lines=data_rows(source,archive,name,index)
    elif game in (20,21):
        if game == 20:from super_rpg import data_rows
        else:from viir_data import data_rows
        lines = data_rows(source, archive, name, index)
    elif game in (8,9) and re.fullmatch(r"bg/.+\.cat/(?:9#\d+|11#0)",name):
        from donor_legacy_world import data_rows
        lines=data_rows(source,archive,name,index)
    elif game==10 and (name.endswith(".tch") or re.fullmatch(
            r"binary/(?:Placement/(?:Path/[^/]+\.bin|[^/]+\.cat/5#\d+)|FieldModelConnecter(?:Low)?\.bin|"
            r"FieldModelInfo\.bin|Mission/MissionInfo\.bin|Game/(?:PlacementObject\.bin|FieldBarrier\.cat/0#\d+))",name)):
        from donor_legacy_world import data_rows
        lines=data_rows(source,archive,name,index)
    elif game==14 and re.fullmatch(r"3D/(?:Battle|Dungeon)/\d{4}/Edit/\d{2}/(?:(?:Init|Edit)3D\.h|main\.stcm2)#\d+",name):
        from donor_legacy_world import data_rows
        lines=data_rows(source,archive,name,index)
    elif (game==14 and name.lower().split("#")[0].endswith(".pssg") or
          game==11 and name.lower().split("#")[0].endswith(".anm")):
        from donor_legacy_model import data_rows
        lines=data_rows(source,archive,name,index)
    elif game==11 and name.startswith("Model/Map/") and name.partition("#")[0].endswith(".mdl"):
        from donor_legacy_world import data_rows
        lines=data_rows(source,archive,name,index)
    elif game == 11 and name.lower().split("#")[0].endswith(".mdl"):
        from noire_mdl import node_rows
        lines = node_rows(source, archive, name)
    elif game == 12:
        from virtual_stars_data import data_rows
        lines = data_rows(source, archive, name, index)
    elif game in (6,7) and name.lower().endswith(".prefab"):
        from donor_unity_prefab import data_rows
        lines=data_rows(source,archive,name,index)
    elif game in (6,7,18,19) and name.startswith("unity/"):
        from donor_unity_preview import data_rows
        lines=data_rows(source,archive,name,index)
    elif game==13 and name.partition("#")[0].lower().endswith(".ttf"):
        from donor_slate import face
        lines=face(source,archive,name,index).rows()
    elif game==13 and name.startswith("ue4/"):
        from donor_ue_preview import data_rows
        lines=data_rows(source,archive,name,index)
    elif game in (6,7,8,9,10,11,13,18,19):
        from donor_structured import data_rows
        lines = data_rows(source, archive, name, index)
    elif classic and is_mesh_data(game,name):
        from donor_ism_diagnostics import data_rows
        lines=data_rows(source,archive,name,index)
    else:
        lines = indexed_data(source, archive, name, index)
    if game == 1 and re.fullmatch(r"event/script/[0-9]+/main\.cl3", name, re.I):
        from donor_sound_names import dialogue_waves
        lines = dialogue_waves(source.root, lines)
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

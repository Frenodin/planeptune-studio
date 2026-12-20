"""IDs shared by enemy and player models belong to both filters."""
import re
import struct


def enemy_models(source):
    n=source.game
    if n==20:return set()  # Named enemies have their own fighters/enemies/ path.
    if n==21:
        from viir import enemy_models as viir_enemies
        return viir_enemies(source)
    if n in (6,7,18,19):
        if n==18:
            from svs_switch import DB
            env=source.open(DB)
            obj,=[v for k,v in env.container.items() if k.endswith("/DbCharaEnemy.asset")]
            rows=obj.deref().read_typetree()["datas_"]
        elif n==19:
            from unlimited_switch import AA
            rows=source.data(AA+"database_dbcharaenemy__qual_high_assets_all.bundle","DbCharaEnemy")[1]
        else:
            from game_maker_gear import data
            rows=data(source,next(k for k in source.ids if k.endswith("/DbCharaEnemy.asset")))
        return {r[k] for r in rows for k in ("base_model_num_","trans_model_num_") if r.get(k)}
    if n==14:
        from ps3_disc import check,be
        buf=source.read("data","list/main.DAT")
        def table(key,width):
            off=be(buf,buf.index(b"GD_ROOT_"+key+b"\0")+32)
            size=be(buf,off+12)
            check(size%(4*width)==0 and off+16+size<=len(buf),key)
            return struct.iter_unpack(">"+str(width)+"I",buf[off+16:off+16+size])
        models={r[0]:r[51] for r in table(b"CHARA",58)}
        return {models[x] for r in table(b"BATTLE_ENEMY",23) for x in r[6:18] if 0<models.get(x,0)<10000}
    if n==12:
        from rebirth_hero import table
        return {struct.unpack_from("<H",r,6)[0] for j in (6916,6917)
                for r in table(source.read(1,j,"gbin"),360)[0]}
    if n in (8,9,10,11,13):return set()  # dedicated enemy directories
    step,offset={3:(1308,54),4:(208,16),5:(1528,62),15:(1128,50)}.get(n,(1288,50))
    if n<=5:
        files=source.entries
        def read(k):return source.read(files[k][0])
    else:
        archive="SYSTEM" if n==17 else "system"
        files=source.table(archive)
        def read(k):return source.read(archive,k)
    result=set()
    for path in files:
        if not re.fullmatch(r"database(?:_en)?/(?:stcharamonster\d*|dbcharaenemy)\.gbin",path,re.I):continue
        buf=read(path)
        if buf[-64:-60] not in (b"GBNL",b"GBNB"):continue
        end=">" if buf[-64:-60]==b"GBNB" else "<"
        count,width=struct.unpack_from(end+"II",buf,len(buf)-40)
        if width!=step or count*width>len(buf)-64:continue
        result.update(struct.unpack_from(end+"H",buf,k*step+offset)[0] for k in range(count))
    result.discard(0)
    return result


def ism_node_files(source):
    """Small map fragments and verified empty scene records, with archive identity."""
    from donor_static import node_rows
    if source.game in (1,2,3):
        rows = ((e.name,e.archive,e.size,e) for files in source.entries.values() for e in files)
    elif source.game in (16,17):
        arc="game" if source.game==16 else "GAME2"
        rows = ((path+"#"+str(row),source.archives[arc].name,size,path)
                for path,(row,_,_,_,size) in source.table(arc).items())
    else:return
    for key,archive,size,entry in rows:
        empty=size==100 and key.partition("#")[0].lower().endswith(".ism2")
        if not empty and not (100 < size <= 4096 and key.lower().startswith("model/dungeon/map/")
                and re.search(r"/model\d+\.ism2(?:#\d+)?$",key,re.I)):
            continue
        try:
            data = source.read(entry) if source.game<=3 else source.read(arc,entry)
            if list(node_rows(data)):
                yield dict(kind="mapNodes",path=key,archive=archive)
        except (ValueError, KeyError, OSError, struct.error):
            continue


def metadata(source):
    # These are filter hints, never launchable player previews.
    if source.game==11:
        from noire_mdl import node_files
        from donor_legacy_world import map_files
        return list(node_files(source))+[dict(kind="legacyMap",archive=a,id=i) for a,i in sorted(map_files(source))]
    hints=[dict(kind="enemyId",id=i) for i in sorted(enemy_models(source))]
    if source.game in (8,9,10,14):
        from donor_legacy_world import map_files
        hints.extend(dict(kind="legacyMap",archive=a,id=i) for a,i in sorted(map_files(source)))
    if source.game in (8,9,10):
        from donor_legacy_image import pictures
        from donor_legacy_model import node_files
        from donor_legacy_motion import motion_files
        hints.extend(pictures(source))
        hints.extend(dict(kind="legacyMotion",archive=a,id=i) for a,i in sorted(motion_files(source)))
        hints.extend(dict(kind="tmdModel",archive=archive,id=i) for archive,i in sorted(node_files(source)))
    if source.game==12:
        from virtual_nodes import node_files
        hints.extend(node_files(source))
    if source.game in (12,21):
        from gx_sequences import aliases
        hints.extend(aliases(source))
    if source.game in (1,2,3,16,17):
        hints.extend(ism_node_files(source))
    if source.game==13:
        from donor_ue_core import kinds
        seen=set()
        for index,kind,_,_ in kinds(source):
            if (index,kind) not in seen:
                hints.append(dict(kind="ueExport",id=index,title=kind))
                seen.add((index,kind))
    if source.game==14:
        from donor_pssg_channels import motion_files
        hints.extend(dict(kind="legacyMotion",archive=a,id=i) for a,i in sorted(motion_files(source)))
    if source.game in (6,7,19):
        from unity_world_locator import data_sources
        hints.extend(data_sources(source))
    if source.game==19:
        from unlimited_switch import data_files
        hints.extend(data_files(source))
    if source.game in (18,19):
        from switch_gear import tables
        players,items,attachments=tables(source)
        codes=set()
        for row in items.values():
            if row["category_"]==3:
                codes.add(("outfitId",row["custom_"][1]))
        for row in attachments.values():
            if not row["category_"]:continue
            for part in row["parts_"]:
                if not part["model_"]:continue
                threshold=27 if source.game==18 else 29
                kind="processorId" if part["locate_"]>=threshold else "accessoryId"
                codes.add((kind,part["model_"]))
        hints.extend(dict(kind=k,id=i) for k,i in sorted(codes) if i)
    return hints

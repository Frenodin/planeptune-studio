"""Checked GBIN layouts and links. Unnamed columns retain their offsets and original types."""
from collections import Counter
from pathlib import PurePosixPath
import re

from editor_text import tr
from donor_gbin_growth import profile as growth_profile, class_rows, level_rows
from donor_gbin_links import Companions


# Stem, accepted (record width, column count), candidate key column.
# The proposed key must also be unique in the actual table. Some releases
# ship one-row placeholders, translated copies, and separate DLC overlays.
NAMED = {
    "stability": ("ABILITY", 4, ((292, 113), (296, 114), (408, 136), (420, 177))),
    "dbability": ("ABILITY", 0, ((32, 10),)),
    "stavatar": ("ACTOR", 0, ((20, 7), (20, 5))),
    "stavtmsg": ("TEXT", 0, ((72, 28), (76, 29))),
    "stavtermsg": ("TEXT", 0, ((72, 28),)),
    "starea": ("MAP", 2, ((48, 20), (52, 22))),
    "sttown": ("MAP", 0, ((28, 10), (28, 13), (32, 12))),
    "stdungeon": ("MAP", 0, ((7572, 2533), (7576, 2535), (6676, 2310), (2052, 639))),
    "stsqdungeon": ("MAP", 0, ((1076, 666), (1588, 938))),
    "stdungeonobject": ("MAP", 0, ((28, 12),)),
    "stlostplace": ("MAP", 0, ((156, 44), (164, 48))),
    "dbdungeon": ("MAP", 4, ((184, 78),)),
    "dbfacility": ("MAP", 0, ((320, 124),)),
    "dbworld": ("MAP", 0, ((32, 12),)),
    "stblog": ("TEXT", 0, ((56, 14),)),
    "stgallery": ("GALLERY", 4, ((56, 15),)),
    "stmuseum": ("GALLERY", 0, ((8, 2),)),
    "dbgallery": ("GALLERY", 8, ((24, 6),)),
    "stvideo": ("GALLERY", 0, ((20, 5),)),
    "sthelp": ("HELP", 4, ((72, 18), (72, 19), (108, 28))),
    "dbhelp": ("HELP", 0, ((112, 17),)),
    "stnepupedia": ("HELP", 8, ((12, 4),)),
    "dbnepupedia": ("HELP", 16, ((24, 4),)),
    "sthistory": ("CHAPTER", 0, ((24, 9),)),
    "stscenariotitle": ("CHAPTER", 0, ((12, 3),)),
    "dbroot": ("CHAPTER", 0, ((16, 3),)),
    "stdiscitem": ("DISC", 40, ((60, 12),)),
    "dbdisc": ("DISC", 2, ((212, 12),)),
    "stdisccombi": ("DISC", 8, ((16, 6),)),
    "dbdisccombi": ("DISC", 2, ((32, 8),)),
    "stremake": ("RECIPE", 4, ((112, 45),)),
    "dbdevelop": ("RECIPE", 0, ((20, 10),)),
    "stplan": ("RECIPE", 4, ((72, 28),)),
    "stcharachallenge": ("CHALLENGE", None, ((76, 28),)),
    "dbcharachallenge": ("CHALLENGE", None, ((96, 29),)),
    "dbcharainfo": ("ACTOR", 0, ((24, 4),)),
    "dbmobchara": ("ACTOR", 0, ((16, 3),)),
    "dbcharaparts": ("ATTACH", 4, ((144, 50),)),
    "stcharakp": ("ACTOR", 0, ((144, 39),)),
    "dbkpchara": ("ACTOR", 0, ((176, 45),)),
    "stmission": ("CHALLENGE", 12, ((100, 25),)),
    "stleaderskill": ("ABILITY", 0, ((24, 6),)),
    "stformation": ("BATTLE", 0, ((196, 49),)),
    "stbattleai": ("BATTLE", 0, ((28, 7), (36, 9))),
    "dbbattleai": ("BATTLE", 0, ((20, 10),)),
    "dbbattle": ("BATTLE", 0, ((176, 85),)),
    "dbbattleev": ("BATTLE", 0, ((168, 68),)),
    "stskillscope": ("BATTLE", 0, ((32, 16),)),
    "sttreasure": ("TREASURE", 0, ((52, 13),)),
    "dbtreasure": ("TREASURE", 0, ((64, 16),)),
    "stsqitem": ("ITEM", 0, ((40, 16),)),
    "stsqmonster": ("ENEMY", 0, ((40, 19), (44, 22))),
    "stsqskill": ("SKILL", 0, ((28, 16), (28, 19))),
    "stsqadventure": ("TEXT", 0, ((8, 3), (12, 5))),
    "stsqadventureevent": ("TEXT", 0, ((16, 6),)),
    "stsqtext": ("TEXT", 0, ((12, 5),)),
}

# VIIR also supplies named English tables. Match their layouts in other
# language archives, including the columns which actually contain strings.
VIIR = {
    (168, 80): ("ACTOR", 4, (8,)),
    (96, 42): ("ATTACH", 4, (8,)),
    (24, 4): ("ACTOR", 0, (8, 16)),
    (16, 3): ("ACTOR", 0, (8,)),
    (200, 85): ("MAP", 4, (24, 32)),
    (56, 29): ("MAP", 0, (48,)),
    (32, 7): ("GALLERY", 0, (16, 24)),
    (32, 10): ("ROOM", 0, (24,)),
    (152, 55): ("CHAPTER", 0, (8, 136, 144)),
    (240, 81): ("SKILL", 0, (8, 16, 24, 32, 40, 48, 216, 224, 232)),
    (112, 17): ("HELP", 0, (8, 24, 40, 56, 72, 88, 104)),
    (32, 8): ("DISC", 2, (8, 24)),
    (212, 12): ("DISC", 2, ()),
    (32, 12): ("MAP", 0, (8,)),
}


def column_key(db, off):
    if off is None or db.types.get(off) not in (0, 2, 6):
        return None
    if len({db.value(p, off) for p in db.positions()}) == db.count:
        return off


def profile(db, path, game):
    if db.kind not in ("GBNL", "GBNB"):
        return
    stem = PurePosixPath(path.partition("#")[0]).stem
    growth = growth_profile(db, stem, game)
    if growth:
        return growth
    layout = db.stride, len(db.types)
    text_at = tuple(p for p, t in db.types.items() if t == 5)
    title = tr("Название", "Name")
    desc = tr("Описание", "Description")
    model = tr("Модель", "Model")
    category = tr("Категория", "Category")
    key = tr("Ключ записи", "Record key")
    name = re.sub(r"[0-9]+$", "", stem).rstrip("_")
    labels = {}
    if game == 17 and path.startswith("database/adv_old/"):
        if stem == "liboldscenariotitle" and db.stride == 12 and db.types == {0: 0, 4: 5, 8: 5}:
            return "GBIN_CHAPTER", 0, {0: tr("Номер файла", "File number"), 4: title, 8: tr("Подзаголовок", "Subtitle")}
        if re.fullmatch("[0-9]{3}", stem) and db.stride == 36 and db.types == {**dict.fromkeys(range(0, 32, 4), 0), 32: 5}:
            return "GBIN_SCENE", None, {0: tr("Код строки", "Row code"), 32: tr("Текст", "Text")}
    if game in (1, 2, 3, 5, 15, 16, 17) and name in ("stdecision", "stavtdec"):
        if db.stride == 112 and db.types == dict.fromkeys(range(0, 112, 4), 0):
            return "GBIN_DECISION", None, {}
    if (game == 4 and name == "dbattach" or game == 21) and db.stride == 28 and db.types == dict.fromkeys(range(0, 28, 2), 2):
        return "GBIN_ATTACH", 0, {0: tr("Номер привязки", "Attachment reference"),
                                  2: tr("Начало диапазона", "Range start"), 4: tr("Конец диапазона", "Range end")}
    if game == 12 and db.stride == 30 and db.types == dict.fromkeys(range(0, 30, 2), 2):
        return "GBIN_ATTACH", 0, {0: tr("Номер привязки", "Attachment reference"), 8: category}
    if game == 12 and layout == (80, 24) and text_at == (48, 56, 64, 72) and db.types.get(6) == 2:
        kind, ident = "ITEM", 0
        labels = {6: category, 48: title, 72: desc}
    elif game == 12 and layout == (360, 142) and text_at == (336, 344, 352) and db.types.get(6) == 2:
        kind, ident = "ACTOR", 4
        labels = {6: model, 336: title}
    elif game == 21 and layout == (160, 39) and text_at == (8, 16, 152) and db.types.get(32) == 0:
        kind, ident = "ITEM", 2
        labels = {8: title, 32: category, 152: desc}
    elif game == 21 and layout == (32, 7) and text_at == (8,):
        kind, ident, labels = "ROOM", 0, {8: title}
    elif game == 21 and layout == (24, 4) and text_at == (0, 8):
        kind, ident, labels = "HELP", 16, {0: title, 8: desc}
    elif game == 21 and layout in VIIR and text_at == VIIR[layout][2]:
        kind, ident, _ = VIIR[layout]
        if layout == (168, 80):
            if stem == "dbcharaplayer":
                kind = "PLAYER"
            if stem == "dbcharaenemy":
                kind = "ENEMY"
            labels = {8: title, 16: model}
        elif layout == (24, 4):
            labels = {8: title, 16: desc}
        elif layout == (200, 85):
            labels = {32: title}
        elif layout == (32, 7):
            labels = {16: title, 24: tr("Авторы", "Credits")}
        elif text_at:
            labels[text_at[0]] = title
    elif name in NAMED and game in (1, 2, 3, 4, 5, 15, 16, 17):
        kind, ident, sizes = NAMED[name]
        if layout not in sizes or name.startswith("db") != (game == 4):
            return
        if name == "stdungeon" and game == 15:
            labels[20] = title
        elif name == "stdiscitem":
            labels[0] = title
        elif name == "dbdisc":
            labels[4] = title
        elif name in ("stcharachallenge", "dbcharachallenge"):
            labels = {text_at[0]: title, text_at[1]: desc} if len(text_at) >= 2 else {}
        elif name == "stvideo":
            labels[16] = tr("Номер сценария", "Scenario number")
        elif name == "dbdevelop":
            labels[2] = tr("Создаваемый предмет", "Result item")
        elif text_at and name not in ("stavtmsg", "stavtermsg", "stblog", "stdisccombi", "stsqtext"):
            labels[text_at[0]] = title
        if name in ("stability", "dbability", "dbcharainfo", "stnepupedia", "dbnepupedia") and len(text_at) == 2:
            labels[text_at[1]] = desc
    elif (game in (12, 21) and db.kind == "GBNL" and
          re.fullmatch(r"[0-9]{3}/(?:database/)?[0-9a-f]{8}-7acf5987\.gbin#[0-9]+", path)
          and db.count >= 2 and db.types.get(0) == 2):
        # The catalogue has no name for these resources. Expose a measured
        # column index only, without inventing a purpose for the table or its IDs.
        keys = {db.value(p, 0) for p in db.positions()}
        if len(keys) < 2:
            return
        kind = "INDEX" if len(keys) == db.count else "GROUP"
        return "GBIN_" + kind, 0, {0: tr("Значение для поиска", "Search value")}
    else:
        return
    if ident is not None and db.types.get(ident) not in (0, 2, 6):
        return
    ident = column_key(db, ident)
    if ident is not None:
        labels[ident] = key
    for i, off in enumerate(text_at, 1):
        labels.setdefault(off, tr("Текст", "Text") + f" {i}")
    return "GBIN_" + kind, ident, labels


def values(db, pos, omit=None, offsets=None):
    """Show sparse numeric rows without making the user read a row of zeroes first."""
    found = []
    for off in db.types if offsets is None else offsets:
        if off == omit or db.types[off] == 5:
            continue
        value = db.value(pos, off)
        if isinstance(value, (int, float)) and value:
            if isinstance(value, int) and db.types[off] in (0, 2, 6):
                bits = {0: 32, 2: 16, 6: 64}[db.types[off]]
                if value >= 1 << (bits - 1):
                    value = f"{value} ({value - (1 << bits)})"
            found.append(f"+{off:03} = {value}")
    if not found:
        return tr("Других ненулевых чисел нет", "No other nonzero numbers")
    return "   ·   ".join(found[:5]) + (f"   …   ({len(found)})" if len(found) > 5 else "")


def recipe(db, pos, name, companions):
    if name == "dbdevelop":
        refs = [(2, None)] + [(off, off + 2) for off in range(8, 20, 4)]
    elif name == "stremake":
        refs = [(off, off + 2) for off in range(44, 64, 4)]
    else:
        start = 2 if name == "stdisccombi" else 16
        refs = [(off, None) for off in range(start, start + 6, 2)]
    result, info, link = [], [], ""
    for off, qty_at in refs:
        if db.types.get(off) != 2 or (qty_at is not None and db.types.get(qty_at) != 2):
            continue
        number = db.value(pos, off)
        qty = db.value(pos, qty_at) if qty_at is not None else 1
        if not number or not qty:
            continue
        title, path = companions.item(number)
        if not title:
            continue
        if name == "dbdevelop" and off == 2:
            role = tr("Результат", "Result")
        elif qty_at is not None:
            role = tr("Материал", "Material")
        else:
            role = tr("Предмет", "Item")
        caption = f"{role}   ·   #{number} {title}"
        if qty_at is not None:
            caption += f" × {qty}"
        result.append(caption)
        info.append(f"+{off:03}   →   {path}   ·   {caption}")
        link = link or path
    return "\n".join(result), info, link


def details(db, pos, game, kind, info):
    if kind == "GBIN_ITEM":
        if game == 12 and db.value(pos, 6) in (15, 16):
            for off, name in ((20, tr("Модель", "Model")), (22, tr("Расцветка", "Colour")),
                              (24, tr("Персонаж", "Character")), (28, tr("Дополнение", "Extra"))):
                if db.types.get(off) == 2:
                    info.append(f"+{off:03}   ·   {name}   ·   {db.value(pos, off)}")
        if game == 21 and db.value(pos, 32) in (1, 3, 4, 5, 6, 7, 8, 9, 10):
            info.append(f"+039   ·   {tr('Персонаж', 'Character')}   ·   {db.data[pos + 39]}")
            for off, form in ((48, tr("Обычная", "Normal")), (50, "HDD"), (52, "NEXT")):
                if db.types.get(off) == db.types.get(off + 6) == 2:
                    info.append(f"+{off:03} / +{off + 6:03}   ·   {form}   ·   "
                                f"{tr('Модель', 'Model')} {db.value(pos, off)}   ·   "
                                f"{tr('Расцветка', 'Colour')} {db.value(pos, off + 6)}")
    elif kind == "GBIN_ATTACH" and game in (12, 21) and db.stride in (28, 30):
        for off in range(db.stride - 20, db.stride, 4):
            anchor, code = db.value(pos, off), db.value(pos, off + 2)
            if code:
                info.append(f"+{off:03} / +{off + 2:03}   ·   {tr('Точка', 'Socket')} {anchor}   ·   "
                            f"{tr('Модель', 'Model')} {code}")
    elif kind == "GBIN_CHALLENGE" and db.stride in (76, 96):
        start = 12 if db.stride == 76 else 24
        offsets = range(start, start + 32, 4)
        if all(db.types.get(off) == 0 for off in offsets):
            series = [db.value(pos, off) for off in offsets]
            info.append(f"+{start:03}…+{start + 28:03}   ·   " + " → ".join(map(str, series)))


def rows(db, path, game, kind, id_at, labels, folder, archive, paths, related):
    stem = PurePosixPath(path.partition("#")[0]).stem
    name = re.sub(r"[0-9]+$", "", stem).rstrip("_")
    companions = Companions(game, folder, archive, paths, related, db.encoding)
    progress = None
    if kind in ("GBIN_LEVEL", "GBIN_CAP"):
        progress = level_rows(db, kind, stem, game, companions)
    elif kind in ("GBIN_CLASS", "GBIN_CLASS_EXP", "GBIN_CLASS_LEVEL"):
        progress = class_rows(db, kind, stem, companions)
    scene = companions.scene(int(stem)) if kind == "GBIN_SCENE" else None
    counts, visited = {}, Counter()
    if kind in ("GBIN_INDEX", "GBIN_GROUP"):
        counts = Counter(db.value(p, 0) for p in db.positions())
        bounds = min(counts), max(counts)
    group = {"GBIN_ITEM": "item", "GBIN_SKILL": "skill", "GBIN_PLAYER": "player",
             "GBIN_ENEMY": "enemy"}.get(kind, kind)
    for ordinal, pos in enumerate(db.positions()):
        ident = db.value(pos, id_at) if id_at is not None else ordinal
        texts, lines = db.fields(pos, labels)
        title, info, link = "", [], ""
        if progress is not None:
            ident, title, info, link = next(progress)
        elif scene:
            title, link = scene
        elif stem == "liboldscenariotitle":
            link = companions.file(f"{ident:03}.gbin")
        elif game == 1 and name == "stdungeon" and db.stride == 7572 and db.types.get(20) == db.types.get(22) == 2:
            area, section = db.value(pos, 20), db.value(pos, 22)
            target = f"model/dungeon/map/{area:04d}/{section:03d}/col_ground.ism2"
            if area and section and companions._priority(target):
                link = target
        elif game == 1 and name == "sthistory" and db.types.get(20) == 0:
            event = db.value(pos, 20)
            target = f"event/script/{event:04d}/main.cl3"
            if event and companions._priority(target):
                link = target
        elif name == "stvideo" and db.types.get(16) == 0:
            number = db.value(pos, 16)
            other, link = companions.scenario(number)
            if other:
                info.append(f"+016   →   {link}   ·   #{number} {other}")
        elif name in ("stremake", "dbdevelop", "stdisccombi", "dbdisccombi"):
            caption, info, link = recipe(db, pos, name, companions)
            if caption:
                texts.append(caption)
        elif kind == "GBIN_DECISION":
            title = values(db, pos, offsets=range(92, 112, 4))
            info.append("+000…+088   ·   " + values(db, pos, offsets=range(0, 92, 4)))
        elif counts:
            visited[ident] += 1
            info.append(f"+000   ·   {tr('Разных значений', 'Distinct values')} {len(counts)} / {db.count}"
                        f"   ·   {tr('Диапазон', 'Range')} {bounds[0]}…{bounds[1]}")
            if counts[ident] > 1:
                title = f"+000 = {ident}   ·   {visited[ident]} / {counts[ident]}"
        details(db, pos, game, kind, info)
        if not texts and not title:
            texts.append(values(db, pos, id_at))
        if title:
            texts.insert(0, title)
        if link:
            info.append("→ " + link)
        info.append(f"{db.kind}   ·   {tr('Строка', 'Row')} {ordinal}   ·   {db.stride} B   ·   {len(db.types)} T")
        yield dict(key=str(ident), kind=group, offset=pos, text="\n".join(dict.fromkeys(texts)),
                   fields="\n".join(info + lines), link=link)

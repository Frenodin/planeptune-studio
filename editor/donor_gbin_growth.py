"""Level schedules and class tables. Keep the original integers, including 64-bit thresholds."""
import re

from editor_text import tr


def schedule(db, game, cap=False):
    """Match the complete descriptor list. A row number is a level only for known ranges."""
    if db.kind != ("GBNB" if game in (15, 16) else "GBNL"):
        return False
    if game in (4, 21):
        width = 64 if game == 21 else 56
        # VII has four trailing bytes after the last descriptor at +048.
        columns = {0: 6, 8: 6, **dict.fromkeys(range(16, 64 if game == 21 else 52, 4), 0)}
    else:
        width = 180 if game == 15 else 92
        columns = dict.fromkeys(range(0, width, 4), 0)
    if db.stride != width or db.types != columns:
        return False
    if game == 21:
        if db.count != 99 or db.value(db.start, 0) != 0:
            return False
    elif cap:
        if db.count not in (300, 600, 900):
            return False
    elif db.count not in ((98, 998) if game in (1, 17) else (98,)):
        return False
    # In the alternate campaign two schedules start with equal thresholds.
    values = [db.value(p, 0) for p in db.positions()]
    return values[0] < values[-1] and all(a <= b for a, b in zip(values, values[1:]))


def class_table(db):
    return (db.kind == "GBNL" and db.stride == 32
            and db.types == {0: 0, 4: 5, 8: 0, 12: 0, 16: 0, 20: 0, 24: 0, 28: 5})


def class_exp(db):
    return (db.kind == "GBNL" and db.stride == 8 and db.count == 49 and db.types == {0: 0, 4: 0}
            and all(db.value(p, 0) == i for i, p in enumerate(db.positions(), 2)))


def profile(db, stem, game):
    threshold = tr("Порог", "Threshold")
    prefix = "db" if game == 4 else "st"
    if game in (1, 2, 3, 4, 5, 15, 16, 17) and re.fullmatch(prefix + r"charalevelup[0-9]{2}", stem):
        if schedule(db, game):
            return "GBIN_LEVEL", None, {0: threshold}
    if game in (1, 2, 3, 4, 17):
        part = re.fullmatch(prefix + r"lvcap[0-9]{2}0([123])", stem)
        patch = game == 3 and re.fullmatch(r"stlvcappatch[0-9]{2}", stem)
        if ((part and db.count == int(part[1])*300) or (patch and db.count == 900)) and schedule(db, game, True):
            return "GBIN_CAP", None, {0: threshold}
    if game == 21 and schedule(db, game):
        return "GBIN_LEVEL", None, {0: threshold}
    if game == 5 and db.kind == "GBNL":
        level = tr("Уровень класса", "Class level")
        if re.fullmatch(r"stclassheader(?:[0-9]{2})?", stem) and class_table(db):
            return "GBIN_CLASS", 0, {0: "ID", 4: tr("Класс", "Class"), 28: tr("Описание", "Description")}
        if stem == "stclassexp" and class_exp(db):
            return "GBIN_CLASS_EXP", 0, {0: level, 4: tr("Опыт класса", "Class experience")}
        if (re.fullmatch(r"stclassparameter[0-9]{3}", stem) and db.stride == 108 and db.count == 50
                and db.types == dict.fromkeys(range(0, 108, 4), 0)
                and all(db.value(p, 0) == i for i, p in enumerate(db.positions(), 1))):
            return "GBIN_CLASS_LEVEL", 0, {0: level}


def level_rows(db, kind, stem, game, companions):
    """The first VIIR record includes level one. Classic schedules begin with the move to level two."""
    cap = kind == "GBIN_CAP"
    first = 100 if cap else 1 if game == 21 else 2
    last = first + db.count - 1
    owner = link = ""
    if game != 21:
        code = int(re.search("[0-9]{2}", stem)[0])
        prefix = "db" if game == 4 else "st"
        owner, link = companions.actor(prefix + "charaplayer", code)
        if not owner:
            owner = tr("Серия", "Series") + f" {code:02}"
        if cap:
            base = companions.file(prefix + f"charalevelup{code:02}.gbin")
            sibling = companions.read(base)
            if (sibling and schedule(sibling, game) and sibling.count == 98
                    and sibling.value(sibling.start + 97*sibling.stride, 0) < db.value(db.start, 0)):
                link = base
    level = tr("Уровень", "Level")
    threshold = tr("Порог", "Threshold")
    change = tr("Разница с предыдущей строкой", "Change from previous row")
    origin = tr("Уровень по позиции в таблице", "Level by position in the table")
    previous = None
    for ordinal, pos in enumerate(db.positions()):
        current = db.value(pos, 0)
        key = ordinal + first
        text = f"{level} {key}   ·   {threshold} {current}"
        info = [f"{origin}   ·   {first}–{last}"]
        if previous is not None:
            delta = current - previous
            text += f"   ·   Δ {delta:+d}" if delta else "   ·   Δ 0"
            info.append(f"{change}   ·   {current} − {previous} = {delta}")
        if owner:
            text += "   ·   " + owner
        yield key, text, info, link
        previous = current


def class_rows(db, kind, stem, companions):
    owner = link = ""
    exp = {}
    if kind == "GBIN_CLASS_LEVEL":
        code = int(stem[-3:])
        owner, link = companions.class_name(code)
        if not owner:
            owner = tr("Класс", "Class") + f" #{code}"
        path = companions.file("stclassexp.gbin")
        sibling = companions.read(path)
        if sibling and class_exp(sibling):
            exp = {sibling.value(p, 0): sibling.value(p, 4) for p in sibling.positions()}
    level = tr("Уровень класса", "Class level")
    experience = tr("Опыт класса", "Class experience")
    for pos in db.positions():
        key = db.value(pos, 0)
        info = []
        text = f"{level} {key}"
        if kind == "GBIN_CLASS":
            text = ""
            link = companions.file(f"stclassparameter{key:03}.gbin")
        elif kind == "GBIN_CLASS_EXP":
            text += f"   ·   {experience} {db.value(pos, 4)}"
        else:
            text = owner + "   ·   " + text
            if key in exp:
                text += f"   ·   {experience} {exp[key]}"
                info.append(f"stClassExp.gbin   ·   #{key}   ·   +004 = {exp[key]}")
        yield key, text, info, link

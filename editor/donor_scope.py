"""SCOPE and SD_H marker tables next to ISM2 motion clips.

A CL3 directory pairs the motion and its numbered table by order and name.
Separate VII leftovers must not bind to a different base or battle clip.
"""
import math
import re
import struct

from donor_data_vii import _LAYOUT
from donor_gbin import require
from donor_structured import record
from editor_text import tr


_GAMES = (1, 2, 3, 4, 5, 15, 16, 17)
_TAGS = {**_LAYOUT, 0: "HH", 9: "HHII"}
_MAGIC = (b"SD_H1.00", b"SD_H\xff\xff\xff\xff")
_LIMIT = 2 << 20


def supported(game, name):
    if game not in _GAMES:
        return False
    if "@data/" in name:
        return name.endswith(".bin")
    path = name.partition("#")[0].lower()
    if game == 4:
        return bool(re.fullmatch(r"model/chara2?/[^/]+/motion/(?:[^/]+/)*[^/]+\.bin", path))
    return game in (1, 15, 16, 17) and "/scope/" in path and path.endswith(".bin")


def clip_number(data, files, number):
    """Return a directory index. Check both the name and the packing order."""
    from donor_cl3_children import _kind
    if not 0 < number < len(files):
        return None
    item, clip = files[number], files[number-1]
    key = re.fullmatch(r"(s?)([0-9]{3})\.bin", item.name.lower())
    if not key or not 12 <= item.length <= _LIMIT:
        return None
    expected = ("m" if key[1] else "") + key[2] + ".ism2"
    header = data[item.offset:item.offset+8]
    if header not in _MAGIC and (key[1] or item.length != 652 or header[:4] == b"SD_H"):
        return None
    if clip.name.lower() == expected and _kind(data, clip) == "ISM2_MOTION":
        return number-1
    # Weapon packages store two complete parallel lists rather than
    # alternating clip and table. Validate every name in the two lists.
    half, odd = divmod(len(files), 2)
    if (odd or half not in (2, 4, 14) or number < half or key[1] or header not in _MAGIC
            or files[number-half].name.lower() != expected):
        return None
    names = [m.name.lower() for m in files[:half]]
    if (len(set(names)) == half and all(re.fullmatch(r"[0-9]{3}\.ism2", n) for n in names)
            and all(files[half+j].name.lower() == n[:-5]+".bin" for j, n in enumerate(names))
            and _kind(data, files[number-half]) == "ISM2_MOTION"):
        return number-half
    return None


def _fixed(size):
    require(size in (396, 428, 652), "SCOPE size")
    # Keep the byte prefix of every original mk2 ID. The short 428-byte
    # variant has four 16-bit pairs instead of twenty HHff slots at 412.
    sections = [(1, 0, 1), (2, 4, 9), (3, 76, 8), (5, 108, 8)]
    if size > 396:
        sections.extend([(6, 396, 4), (7, 412, 20) if size == 652 else (None, 412, 4)])
    for tag, pos, count in sections:
        yield tag, pos, count, struct.Struct(">"+_TAGS.get(tag, "HH")), 0


def _sections(raw):
    require(12 <= len(raw) <= _LIMIT and raw[:8] in _MAGIC, "SD_H")
    order = ">" if raw[8] == 0 else "<"
    count, = struct.unpack_from(order+"I", raw, 8)
    start = 12+8*count
    require(count <= len(_TAGS) and start <= len(raw), "SD_H sections")
    if not count:
        require(start == len(raw), "SD_H empty directory")
        return
    headers = list(struct.iter_unpack(order+"II", raw[12:start]))
    require(headers[0][1] == start and len({k for k, _ in headers}) == count, "SD_H directory")
    total = 1
    for j, (tag, pos) in enumerate(headers):
        end = headers[j+1][1] if j+1 < count else len(raw)
        require(tag in _TAGS and pos+4 <= end <= len(raw), "SD_H section")
        n, = struct.unpack_from(order+"I", raw, pos)
        pos += 4
        layout = struct.Struct(order+_TAGS[tag])
        tail = end-pos-n*layout.size
        # These writers leave zero padding or old values after the declared
        # last entry. Never count them as markers, even if they look valid.
        padded = (raw[:8] == _MAGIC[0] and (tag, tail) in ((1, 36), (2, 16))
                  and not any(raw[end-tail:end]))
        remainder = (raw[:8] == _MAGIC[1] and (tag, tail) in ((1, 28), (1, 92), (9, 40), (9, 12)))
        # Two weapon tables in ReVerse share the same 60 trailing bytes,
        # despite declaring different numbers of records in section 1.
        weapon = (raw[:8] == _MAGIC[1] and count == tag == 1 and n in (1, 2) and tail == 60
                  and raw[end-60:end-44] == struct.pack("<4I", 6, 68, 2, 76))
        require(tail == 0 or n == 1 and (padded or remainder) or weapon, "SD_H records")
        total += n + bool(tail)
        require(total <= 50000, "SD_H row limit")
        yield tag, pos, n, layout, tail


def _labels(tag, fixed):
    mark = tr("Метка", "Marker")
    code = tr("Код", "Code")
    value = tr("Значение", "Value")
    first = tr("Метка 1", "Marker 1")
    second = tr("Метка 2", "Marker 2")
    if tag == 5:
        return first, second, tr("Имя 1", "Name 1"), tr("Имя 2", "Name 2")
    if tag in (6, 7):
        pair = (code, mark) if fixed else (mark, code)
        return pair if tag == 6 else (*pair, value+" 1", value+" 2")
    if tag == 2:
        return mark, value+" 1", value+" 2"
    if tag == 9:
        return mark, value+" 1", value+" 2", value+" 3"
    if tag == 10:
        return (mark,)
    if tag == 1 or tag == 3 and fixed:
        return first, second
    if tag == 3:
        return mark, value
    return value+" 1", value+" 2"


def _entries(raw, sections, fixed):
    for tag, start, count, layout, tail in sections:
        labels = _labels(tag, fixed)
        prefix = start if fixed else tag
        for j in range(count):
            pos = start+j*layout.size
            key = f"{prefix}.{j}"
            values = []
            for v in layout.unpack_from(raw, pos):
                if isinstance(v, bytes):
                    v = v.split(b"\0", 1)[0].decode("ascii")
                    require(v.isprintable(), "SCOPE name")
                if isinstance(v, float):
                    require(math.isfinite(v), "SCOPE number")
                values.append(v)
            group = "SCOPE" if fixed else "SD_H"
            details = [f"{group}   #{key}   ·   0x{pos:X}   ·   {layout.format}"]
            details.extend(f"[{i}]   {labels[i]}   {v}" for i, v in enumerate(values))
            title = "   ".join(map(str, values))
            if fixed and (not any(values) or values in ([65535, 0], [65535, 0, -1.0, -1.0])):
                group = "SCOPE_SLOT"
                details = [details[0], tr("Нулевая строка" if not any(values) else "Заполнитель 0xFFFF",
                                          "All-zero slot" if not any(values) else "0xFFFF placeholder")]
            elif tag == 5 and any(values[2:]):
                group = "SCOPE_NAMES"
                title = f"{values[0]} … {values[1]}   ·   {values[2]} → {values[3]}"
                details.append(tr("Имена точек модели. Файл оружия здесь не указан.",
                                  "Model point names. No weapon file is specified here."))
            elif tag in (6, 7):
                title = "   ·   ".join(f"{lab} {v}" for lab, v in zip(labels[:2], values))
                if tag == 7:
                    title += f"   ·   {values[2]} / {values[3]}"
            yield record(key, group, pos, title, "\n".join(details))
        if tail:
            pos = start+count*layout.size
            yield record(f"{prefix}.extra", "SCOPE_EXTRA", pos,
                         tr("После записей блока", "After the section records")+f" {prefix}   ·   {tail} B",
                         tr("Эти байты не входят в заявленное число строк.",
                            "These bytes are outside the declared record count.")+"\n"+raw[pos:pos+tail].hex(" "))


def _companion(source, archive, name, paths, raw):
    """Resolve a sibling in this archive. Never use a base-game fallback."""
    from donor_model import ism_source
    from donor_cl3 import directory
    if source.game == 4:
        # A loose sNNN can have the same number as a different table in
        # base.cl3 and battle.cl3. There is no shared identifier beyond NNN.
        return None
    path = name.partition("#")[0].lower()
    if not re.fullmatch(r"model/chara/[0-9]+/scope/[0-9]{3}\.bin", path):
        return None
    candidate = path.replace("/scope/", "/motion/")[:-4]+(".ism2" if source.game == 15 else ".cl3")
    if source.game <= 5:
        matches = [r for r in paths.get(candidate, ()) if r.archive == archive]
        if len(matches) != 1:
            return None
        target, index = matches[0].name, matches[0].index
    else:
        if candidate not in paths:
            return None
        key, = (k for k, p in source.archives.items() if p.name == archive)
        actual = paths[candidate]
        row, index, *_ = source.table(key)[actual]
        target = f"{actual}#{row}"
    data = ism_source(source, archive, target, index)[0]
    if source.game == 15:
        return target, index, "motion.ism2", data, tr(
            "Номер и папка персонажа совпадают. В SCOPE нет прямой ссылки на клип.",
            "The number and character directory match. SCOPE has no direct clip reference.")
    files, _ = directory(data, source.game)
    leaf = path.rsplit("/", 1)[-1]
    pairs = [j for j, f in enumerate(files) if f.name.lower() == leaf and f.length == len(raw)
             and clip_number(data, files, j) == j-1 and data[f.offset:f.offset+f.length] == raw]
    if len(pairs) != 1:
        return None
    j = pairs[0]-1
    clip = files[j]
    return (target+f"@model/{j}.ism2", index, clip.name,
            memoryview(data)[clip.offset:clip.offset+clip.length],
            tr("Таблица совпадает с одноимённой записью в CL3 побайтно.",
               "The identically named CL3 entry matches this table byte for byte."))


def _info(header, details, archive, companion):
    from rebirth_motion import motion
    target, index, key, clip, reason = companion
    _, _, tracks, step, duration = motion(clip, True)
    frames = max(1, round(duration/step))
    require(0 < tracks <= 1024 and .008 <= step <= 1 and 0 < duration <= 60 and frames <= 3600,
            "SCOPE motion timing")
    leaf = target.partition("#")[0].rsplit("/", 1)[-1] if key == "motion.ism2" else key
    text = f"{header}   ·   {leaf}   ·   {frames} "+tr("кадр.", "frames")
    details.extend([reason, f"{archive}   ·   #{index}   ·   {target}",
                    tr("Дорожек ISM2", "ISM2 tracks")+f"   {tracks}   ·   {1/step:.4g} Hz   ·   {duration:.6g} s"])
    return dict(record(key, "SCOPE_CLIP", 0, text, "\n".join(details), target),
                mediaArchive=archive, mediaIndex=index)


def data_rows(source, archive, name, index):
    from donor_model import ism_source
    from donor_cl3_children import select
    require(supported(source.game, name), "SCOPE path")
    nested = "@data/" in name
    if nested:
        parent, prefix, data, files, _, item = select(source, archive, name, index, "@data/", ".bin")
        number = files.index(item)
        partner = clip_number(data, files, number)
        require(partner is not None, "CL3 SCOPE pair")
        clip = files[partner]
        raw = data[item.offset:item.offset+item.length]
        table = item.name
        relation = (tr("Соседние записи CL3 с одним номером", "Adjacent CL3 entries with the same number")
                    if partner == number-1 else
                    tr("Совпадают номер и позиция в двух списках CL3", "Matching number and position in two CL3 lists"))
        companion = (parent+f"@model/{prefix}{partner}.ism2", index, clip.name,
                     memoryview(data)[clip.offset:clip.offset+clip.length],
                     relation+f"   ·   #{prefix}{partner} {clip.name}   /   #{prefix}{number} {item.name}")
    else:
        raw, paths, _ = ism_source(source, archive, name, index)
        table = name
    fixed = source.game == 15 if not nested else raw[:4] != b"SD_H"
    sections = list(_fixed(len(raw)) if fixed else _sections(raw))
    header = "SCOPE" if fixed else "SD_H 1.00" if raw[:8] == _MAGIC[0] else "SD_H FF FF FF FF"
    details = [f"{table}   ·   {len(raw)} B"]
    if sections:
        details.append(tr("Число строк по блокам", "Records per section")+"   ·   "+"   ".join(
            f"{pos if fixed else tag} × {count}" for tag, pos, count, _, _ in sections))
        details.append(tr("Метки показаны в единицах таблицы. Они могут отличаться от номеров кадров.",
                          "Markers use the table’s own units. They can differ from clip frame numbers."))
    else:
        details.append(tr("В заголовке указано 0 блоков. В таблице нет меток.",
                          "The header declares 0 sections. The table contains no markers."))
    info = None
    try:
        if not nested:
            companion = _companion(source, archive, name, paths, raw)
        if companion:
            info = _info(header, details, archive, companion)
        elif source.game == 4:
            details.append(tr("У отдельной таблицы VII нет прямой ссылки на клип. В base и battle номера повторяются.",
                              "This loose VII table has no direct clip reference. Numbers recur in base and battle."))
        else:
            details.append(tr("В этом архиве нет подтверждённой пары в папке движений персонажа.",
                              "No matching clip was confirmed in this character’s motion directory in the same archive."))
    except (ValueError, KeyError, OSError, struct.error):
        details.append(tr("Не удалось проверить соседний клип.", "Could not verify the adjacent clip."))
    yield info or record("info", "SCOPE_INFO", 0, header+"   ·   "+table, "\n".join(details))
    yield from _entries(raw, sections, fixed)

"""Gx motion IK and interpolation tables from the same CSH resource address.

The CSH includes a base pose at index zero. Settings ID 2 denotes the
first playable clip, CSH[1]. Group indices are zero-based and are never
treated as clip IDs. The MPK and skeleton checks are shared with charts.
"""
from collections import defaultdict
import re
import struct

from donor_gbin import require
from donor_structured import record
from editor_text import tr
from gx_object_data import Reader, TYPES, show


_TOOLS = {"tik": (0x6C84982E, "GxResMotionIKTool"), "tip": (0x8281A136, "GxResMotionInterpolationTool")}
# Source and destination of each transition: direct clip or filter.
_GROUPS = {1: (False, False), 2: (True, True), 3: (True, False), 4: (False, True)}


def _related(source, i, address, kinds):
    for kind in kinds:
        j = source.find(i, kind, address)
        if j is not None:
            name = source.name(i, j)
            title = kind.upper()+f"   ·   #{source.starts[i]+j}"
            yield record(kind, "GX_RELATED", 0, title,
                         tr("Общий адрес в архиве", "Shared archive address")+f"   ·   0x{address:08X}\n{name}", name)


def _tool(source, i, kind, raw, address):
    from gx_extra_data import xml_rows
    from virtual_stars_data import lines
    expected = _TOOLS[kind][1]
    require(len(raw) <= 4 << 20, "Gx tool size")
    # Keep the original numbered XML lines available, including documents
    # whose class declaration contains no child settings.
    parsed = xml_rows(raw, expected)
    yield from lines(raw, kind.upper())
    if len(parsed) == 1:
        yield record("tool", "GX_TOOL", 0, expected,
                     tr("В XML указан только класс. Связанные ресурсы перечислены по адресу в этом архиве.",
                        "The XML declares the class only. Related resources share its address in this archive."))
    kinds = ("mik", "csh") if kind == "tik" else ("mip", "csh", "msqp")
    yield from _related(source, i, address, kinds)


class MotionSet:
    def __init__(self, source, i, address, need_bones):
        self.bones, self.rig, self.actor = [], "", ""
        self.clips = {}
        self.address = address
        self.archive = source.archives[i]
        self.path = ""
        csh = source.find(i, "csh", address)
        if csh is None:
            return
        matches = [j for (owner, j), entry in source.groups.items() if owner == i and entry[0] == csh]
        if len(matches) != 1:
            return
        from gx_motion_channels import clip_names, directory, members, skeleton
        j = matches[0]
        try:
            raw = source.read(i, j, "mpk")
            n, header, end, spans = directory(raw)
            tag, names = clip_names(source, i, j, len(spans))
            require(names and len(names) == len(spans)+1, "Gx CSH count")
            choices = {}
            count = 0
            for key, (span, start, stop) in members(spans, names):
                count += 1
                require(count <= 4096, "Gx clip limit")
                # A long clip opens at its first section. The chart selector
                # contains every subsequent section of the same motion.
                if start == 0:
                    slot = len(choices)+1
                    choices[slot+1] = (names[slot], key, span[2], stop)
            require(len(choices) == len(spans) and choices, "Gx MPK clips")
            self.path = source.name(i, j)
            self.index = source.starts[i]+j
            self.actor = tag
            self.clips = choices
            if need_bones:
                bones, path = skeleton(source, i, j, tag, raw, n, header, end)
                # Cross-archive character models may have an unregistered
                # alias. The archive and resource ID still identify the MDL.
                match = re.fullmatch(r"([0-9]{3})/[^#]+#([0-9]+)", path)
                if match:
                    owner, item = map(int, match.groups())
                    self.rig = f"{source.archives[owner]}   ·   #{source.starts[owner]+item}"
                    self.bones = bones
        except (ValueError, KeyError, OSError, struct.error):
            # Damage to an optional MPK or model must not hide the source
            # settings. Only already verified names and links can be used.
            return

    def summary(self, row, kind):
        name = tr("Обратная кинематика", "Inverse kinematics") if kind == "mik" else tr(
            "Переходы между движениями", "Motion interpolation")
        row["text"] = f"{kind.upper()}   ·   {name}"+(f"   ·   {self.actor}" if self.actor else "")
        lines = [f"0x{self.address:08X}   ·   {self.archive}"]
        if self.path:
            lines += [f"MPK   #{self.index}   ·   {self.path}",
                      tr("Клипов", "Clips")+f"   {len(self.clips)}",
                      tr("ID 2 соответствует первому движению в CSH. Нулевая строка CSH хранит исходную позу.",
                         "ID 2 selects the first CSH motion. CSH row zero stores the base pose.")]
        else:
            lines.append(tr("В этом архиве нет подтверждённой пары CSH и MPK. Показаны исходные ID.",
                            "No matching CSH and MPK were verified in this archive. The original IDs are shown."))
        if self.rig:
            lines.append(tr("Скелет модели", "Model skeleton")+"   ·   "+self.rig)
        row["fields"] = "\n".join(lines)+"\n\n"+row["fields"]

    def bone(self, role, number):
        # The identifier is a numeric suffix in the model name. Skeleton
        # array positions and MPK channel numbers use different indices.
        pattern = re.compile(r"(?:^|_)"+role+rf"(?:_[0-9]+)?_{number:03}(?:_G[0-9]+)?$", re.I)
        matches = [(j, name) for j, name in enumerate(self.bones) if pattern.search(name)]
        if len(matches) != 1:
            return f"ID {number}", tr("Имя кости не подтверждено", "Unverified joint name")
        j, name = matches[0]
        return name, f"ID {number}   ·   MDL [{j}]   ·   MPK [{j+2}]\n{self.rig}"

    def label(self, value):
        if value == 0xCDCDCDCD:
            return tr("Заполнитель", "Placeholder")+" 0xCDCDCDCD"
        if value not in self.clips:
            return f"ID {value}   ·   "+(tr("вне списка клипов", "outside clip list") if self.clips
                                         else tr("нет пары CSH и MPK", "no CSH and MPK match"))
        return f"ID {value}   ·   {self.clips[value][0]}"

    def link(self, row, value):
        row["text"] = self.label(value)
        if value not in self.clips:
            row["kind"] = "GX_UNMATCHED"
            return
        _, key, frames, first = self.clips[value]
        row.update(kind="GX_MOTION", clipName=key, link=self.path, mediaIndex=self.index, mediaArchive=self.archive)
        line = f"CSH [{value-1}]   ·   MPK #{self.index}   ·   {frames} "+tr("кадр.", "frames")
        if first < frames:
            line += "\n"+tr("Откроется первая часть", "Opens at the first section")+f"   ·   1–{first}"
        row["fields"] = f"{line}\n{self.path}\n\n"+row["fields"]


def _ik(rows, reader, group):
    feet = len(reader.feet)
    for row, values in zip(rows[1:1+feet], reader.feet):
        slot, flag, bone, x, mode, y, z = values
        title, location = group.bone("foot", bone)
        row.update(kind="GX_FOOT", text=title,
                   fields=location+"\n"+tr("Слот", "Slot")+f"   {slot}   ·   "+
                   tr("Флаги", "Flags")+f"   {flag} / {mode}\n"+
                   tr("Параметры", "Parameters")+"   "+show((x, y, z))+"\n\n"+row["fields"])
    for row, (slot, number, value) in zip(rows[1+feet:-1], reader.motion_values):
        row["fields"] = (tr("Слот", "Slot")+f"   {slot}   ·   "+tr("Значение IK", "IK value")+
                         f"   {value:.9g}\n\n"+row["fields"])
        group.link(row, number)
    row = rows[-1]
    bone, mode, *values = reader.center
    title, location = group.bone("center", bone)
    row.update(kind="GX_CENTER", text=title, fields=location+"\n"+tr("Флаг", "Flag")+f"   {mode}\n"+
               tr("Параметры", "Parameters")+"   "+show(values)+"\n\n"+row["fields"])
    return rows


def _interpolation(rows, reader, group):
    refs = defaultdict(list)

    def label(row, value, is_group):
        if is_group:
            name = (reader.filters[value][0] if 0 <= value < len(reader.filters)
                    else tr("вне списка", "outside group list"))
            return tr("Группа", "Group")+f" [{value}]   {name}"
        refs[value].append((row["key"], row["offset"]))
        return group.label(value)

    for row, transition in zip(rows[1:], reader.transitions):
        kind, a, b, x, flag, y = transition
        row["kind"] = "GX_TRANSITION"
        if (kind, a, b) == (0, -1, -1):
            row["text"] = tr("Общий переход", "Default transition")
        elif kind in _GROUPS:
            left, right = _GROUPS[kind]
            row["text"] = label(row, a, left)+"   →   "+label(row, b, right)
        row["fields"] = (tr("Тип", "Type")+f"   {kind}   ·   "+tr("Флаг", "Flag")+f"   {flag}\n"+
                         tr("Параметры", "Parameters")+"   "+show((x, y))+"\n\n"+row["fields"])
    # Bound expanded labels as well as binary object counts. A damaged
    # table can repeat a long CSH string thousands of times.
    total = sum(len(ids) for name, ids in reader.filters)
    require(total <= 16000, "Gx interpolation group limit")
    for j, (row, (name, ids)) in enumerate(zip(rows[1+len(reader.transitions):], reader.filters)):
        values = [label(row, x, False) for x in ids]
        row.update(kind="GX_FILTER", text=f"[{j}]   {name}   ·   {len(ids)}",
                   fields="\n".join(values)+"\n\n"+row["fields"])
    for value, locations in sorted(refs.items()):
        title = tr("Строки с этим ID", "Rows using this ID")
        details = title+"   "+", ".join("#"+k for k in dict.fromkeys(k for k, _ in locations))
        row = record("clip."+str(value), "GX_MOTION", locations[0][1], "", details)
        group.link(row, value)
        rows.append(row)
    return rows


def data_rows(source, i, j, kind, raw):
    entry = source.table(i)[1][j]
    address, fmt = entry[-2:]
    require(source.game in (12, 21) and kind == entry[2], "Gx motion settings")
    if kind in _TOOLS:
        require(fmt == _TOOLS[kind][0], "Gx XML type")
        return _tool(source, i, kind, raw, address)
    require(kind in ("mik", "mip") and fmt == TYPES[kind], "Gx motion object")
    reader = Reader(raw, kind, source.game)
    rows = reader.read()
    group = MotionSet(source, i, address, kind == "mik")
    group.summary(rows[0], kind)
    if kind == "mik":
        _ik(rows, reader, group)
        related = ("csh", "mip", "tik")
    else:
        _interpolation(rows, reader, group)
        related = ("csh", "mik", "tip")
    rows.extend(_related(source, i, address, related))
    return rows

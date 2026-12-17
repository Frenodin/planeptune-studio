"""Read-only, two-language review of the loaded scene, including unsaved text."""
from collections import Counter, defaultdict, deque
import math
import re
import struct
import unicodedata

from dialogue_editor import load_scene
from editor_text import tr
from quest_catalog import _MARKER

# PC 11797782. TALK/000 and TALK/001 BODY rects, name field, TextMain size,
# WipeTalk/Message/Text. Cinema uses the dialogue frame as an estimate.
def frame(op, english, style):
    if op == "WIPE_TALK":
        return 910, 135, 50, 494, 36
    width, height = (2180, 450) if style else (2200, 390)
    return width, height, 80 if english else 90, 850, 70


def font_metrics(raw):
    # TMP Standard.asset 1.1.0, serialized Glyph and Character tables.
    def u(pos):
        return struct.unpack_from("<I", raw, pos)[0]

    def f(pos):
        return struct.unpack_from("<f", raw, pos)[0]

    if raw[64:69] != b"1.1.0" or not 1 <= u(164) <= 1024:
        raise ValueError("Standard.asset")
    point = u(164)
    end = 236 + 48 * u(232)
    if not 236 < end < len(raw) - 4 or end + 4 + 16 * u(end) > len(raw):
        raise ValueError("TMP tables")
    advance = {u(i): f(i + 20) * f(i + 40) / point for i in range(236, end, 48)}
    metrics = {chr(u(j + 4)): advance[u(j + 8)] * f(j + 12)
               for j in range(end + 4, end + 4 + u(end) * 16, 16)}
    if not metrics or any(not 0 <= v < 16 for v in metrics.values()):
        raise ValueError("TMP metrics")
    return metrics


def widths(assets, english):
    code = "EN" if english else "JP"
    try:
        path = f"Assets/Project/AppData/Language/{code}/Game/Interface/Common/Fonts/Standard.asset"
        _, obj = assets.asset(path, "MonoBehaviour")
        return font_metrics(obj.get_raw_data())
    except (ValueError, KeyError, OSError, IndexError, OverflowError, struct.error):
        return {}


# Include physical line breaks after game escape normalization. Preserve order and
# multiplicity even for repeated variables, tags and button placeholders.
TOKEN = re.compile(_MARKER.pattern + r"|\n|\{[A-Za-z_][\w.:]*\}|\\[A-Za-z]+\[[^\]\n]*\]")


def tokens(value):
    return [t if t != "\n" else r"\n" for t in TOKEN.findall(value)]


def control_issues(original, text):
    before, after = tokens(original), tokens(text)
    if before == after:
        return []
    lost = list((Counter(before) - Counter(after)).elements())
    extra = list((Counter(after) - Counter(before)).elements())
    problems = []
    if lost:
        problems.append(tr("Потеряны", "Missing") + " · " + " ".join(lost))
    if extra:
        problems.append(tr("Добавлены", "Added") + " · " + " ".join(extra))
    return problems or [tr("Изменён порядок маркеров", "Marker order changed")]


def measure(line, text, english, style, metrics):
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\\n", "\n")
    op = line["op"]
    width, height, size, name_width, name_size = frame(op, english, style)
    issues = control_issues(line["original"], text)
    unknown = set()
    if not text.strip():
        issues.append(tr("Пустая реплика", "Empty dialogue"))
    if any(ord(c) < 32 and c not in "\n\t" for c in text):
        issues.append(tr("Недопустимый управляющий символ", "Invalid control character"))
    # Keep substitutions visible. Runtime values can be wider than their labels.
    plain = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    plain = re.sub(r"</?[A-Za-z][^<>\n]*>", "", plain)
    dynamic = any(token != r"\n" for token in tokens(text))

    def length(value, em):
        units = 0.0
        for char in value:
            if char in metrics:
                units += metrics[char]
            elif char == "\t":
                units += 4 * metrics.get(" ", .32)
            elif not unicodedata.combining(char):
                unknown.add(char)
                units += 1 if unicodedata.east_asian_width(char) in ("W", "F") else .6
        return units * em

    sizes = [length(part, size) for part in plain.split("\n")]
    name = length(line["speaker"], name_size)
    # The scene player consumes explicit rows. Flag long single rows even if
    # a particular platform might try to wrap or shrink them.
    failures = [f"{i+1} ({math.ceil(v)}/{width})" for i, v in enumerate(sizes) if v > width]
    if failures:
        issues.append("LEN · " + tr("Ширина строк ", "Row widths ") + ", ".join(failures))
    if len(sizes) * size > height:
        issues.append("LEN · " + tr("Строк ", "Rows ") + f"{len(sizes)}/{height//size}")
    if name > name_width:
        issues.append("LEN · " + tr("Имя ", "Name ") + f"{math.ceil(name)}/{name_width}")
    warnings = []
    if not metrics:
        warnings.append(tr("Шрифт недоступен", "Font unavailable"))
    elif unknown:
        warnings.append(tr("Вне Standard", "Outside Standard") + " · " + " ".join(sorted(unknown)[:16]))
    if dynamic or op == "CINEMA_SUBTITLES":
        warnings.append(tr("Проверьте в игре", "Check in game"))
    return dict(speaker=line["speaker"], text=text, plain=plain, original=line["original"],
                voice=line["voice"], line=line["line"], scriptLine=line["scriptLine"], op=op,
                issues=issues, warnings=warnings, widths=sizes, width=width, height=height, size=size,
                nameWidth=name_width, nameSize=name_size, nameLength=name)


def pair_lines(active, other):
    """Match voices first. Never substitute a different voice after an insertion."""
    def identity(row):
        return row["op"], row["voice"].strip()

    by_voice = defaultdict(deque)
    by_line = {}
    for j, row in enumerate(other):
        op, voice = identity(row)
        if voice and voice != "0":
            by_voice[op, voice].append(j)
        else:
            by_line[op, row["line"]] = j
    used = set()
    for row in active:
        op, voice = identity(row)
        if voice and voice != "0":
            queue = by_voice[op, voice]
            j = queue.popleft() if queue else None
        else:
            j = by_line.get((op, row["line"]))
        if j is not None:
            used.add(j)
        yield row, other[j] if j is not None else None
    for j, row in enumerate(other):
        if j not in used:
            yield None, row


def inspect_layout(assets, project, quest, english, request):
    current = load_scene(assets, project, quest, english)
    if (request["asset"] != current["source"]["asset"] or request["script"] != current["script"]):
        raise ValueError(tr("Сцена изменилась. Откройте её заново.", "Scene changed. Reopen it."))
    style = request["style"]
    if style not in (0, 1):
        raise ValueError("TALK")
    drafts = request["drafts"]
    if set(drafts) != {str(line["line"]) for line in current["lines"]}:
        raise ValueError("Scene lines")
    warning = ""
    try:
        peer = load_scene(assets, project, quest, not english)
        if peer["id"] != current["id"]:
            raise ValueError("Scene ID")
        others = peer["lines"]
    except (OSError, ValueError, KeyError) as err:
        warning = str(err)
        others = []
    fonts = {en: widths(assets, en) for en in (False, True)}
    backdrop = 0
    backgrounds = {}
    for i, command in enumerate(current["script"].splitlines(), 1):
        row = command.split(current["delimiter"])
        if row[0] in ("eBG_CREATE", "eBG_CHANGE", "eBG_DELETE"):
            backdrop = int(row[3]) if row[0] != "eBG_DELETE" and len(row)>3 and row[3].isdigit() else 0
        backgrounds[i] = backdrop
    pairs = []
    for line, other in pair_lines(current["lines"], others):
        here = measure(line, drafts[str(line["line"])], english, style, fonts[english]) if line else None
        there = measure(other, other["text"], not english, style, fonts[not english]) if other else None
        pairs.append(dict(ru=there if english else here, en=here if english else there,
                          bg=backgrounds.get(line["scriptLine"], 0) if line else 0))
    return dict(rows=pairs, warning=warning, ruGlyphs=len(fonts[False]), enGlyphs=len(fonts[True]))

"""Editable native command blocks ending at a stable dialogue or end-of-scene row."""
import re
from difflib import SequenceMatcher

from editor_text import tr


# Argument counts in the scenario files of PC build 11797782, after trailing delimiters.
# Dialogue records and the scene boundaries retain their original identities.
_ANCHORS = {"eTALK_SET_ALL", "CINEMA_SUBTITLES", "eEND"}
_SHAPES = {
    (0,): "eRUN eTALK_CLOSE eTALK_RESET_NAME eUI_SELECT_OPEN eWAIT_WORK CINEMA_READY",
    (1,): ("eFADE_END eFADE_START ePARAM_SCENE_TIME_ZONE ePARAM_SCREEN_MODE eROUTE_JUMP eROUTE_LABEL "
           "eEFFECT_END eSHAKE_STOP eSOUND_BGM_PLAY eSOUND_BGM_STOP eTALK_SETUP eTALK_SET_FACE "
           "eTALK_SET_NAME eTALK_SET_TEXT eUI_SELECT_SETUP eWAIT_TIME CINEMA_PLAY "
           "DATABASE_SET_WORLD_MAP_TYPE DATABASE_UNLOCK_GALLERY_BGM ENDING UI_HELP"),
    (2,): ("eBG_DELETE eCHARA_SET_EXPR eEFFECT_DELETE eEFFECT_PLAY eSTILL_DELETE eSTILL_READY "
           "DATABASE_ADD_GLOBAL_INT DATABASE_DUNGEON_CLOSE DATABASE_DUNGEON_OPEN DATABASE_GLOBAL_INT_SET "
           "DATABASE_PARTY_OUT DATABASE_SET_CHARA_VOICE_OFF DATABASE_SET_PARTY_PARTNER"),
    (3,): "eCHARA_SET_ALPHA DATABASE_ITEM_ADD DATABASE_PARTY_IN DATABASE_SET_CHARA_INFO DATABASE_SET_RESEARCHER DATABASE_SYSTEM_FLAG_SET",
    (4,): "eBG_CHANGE eBG_SET_SCALE eCHARA_SET_OFFSET eCHARA_SET_SCALE eSTILL_SET_SCALE",
    (5,): "eBG_SET_POS eEFFECT_SET_POS eSHAKE_ALL eSHAKE_ALL_Y eSOUND_SE_PLAY eSTILL_SET_POS",
    (6,): "eSHAKE_BG eSHAKE_CHARA eSHAKE_CHARA_Y eSOUND_SE_STOP",
    (7,): "eCHARA_CREATE eEFFECT_CREATE",
    (1, 2): "eCHARA_SET_ORDER",
    (1, 6): "eSHAKE_CHARA_X",
    (2, 3): "eCHARA_ANIMATION eCHARA_DELETE eTALK_SET_VOICE",
    (2, 5): "eCHARA_SET_POSE",
    (2, 6): "eUI_SELECT_SET_ANSWER",
    (3, 4): "eBG_CREATE eSTILL_CREATE",
    (3, 4, 5): "eCHARA_ADD_POS",
    (4, 6): "eFADE_SETUP",
    (5, 6): "eCHARA_SET_POS",
    (7, 8): "eCHARA_SET_IN_POS",
}
_COUNTS = {name: counts for counts, names in _SHAPES.items() for name in names.split()}
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_TEXT_FIELDS = {"eTALK_SET_NAME": (1,), "eTALK_SET_TEXT": (1,), "eUI_SELECT_SET_ANSWER": (2, 3, 4, 5, 6),
                "eSOUND_SE_PLAY": (5,), "eSOUND_SE_STOP": (5,), "eEFFECT_PLAY": (2,),
                "eFADE_SETUP": (1,), "eCHARA_SET_EXPR": (2,), "DATABASE_DUNGEON_OPEN": (1,)}


def block_text(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def validate_command(body, delimiter, line):
    fields = body.rstrip(delimiter).split(delimiter)
    op, args = fields[0], fields[1:]
    problem = None
    if op not in _COUNTS:
        problem = tr("Неизвестная или служебная команда", "Unknown or reserved command")
    elif len(args) not in _COUNTS[op]:
        problem = tr("Ожидается параметров", "Expected argument count") + " " + "/".join(map(str, _COUNTS[op]))
    elif any(ord(c) < 32 or c == "\ufeff" for c in body):
        problem = tr("Недопустимый управляющий символ", "Invalid control character")
    else:
        for i, value in enumerate(args, 1):
            if i in _TEXT_FIELDS.get(op, ()):
                continue
            if (not _NUMBER.fullmatch(value) or not abs(float(value)) <= 3.40282347e38 or
                    (op.startswith("DATABASE_") and not re.fullmatch(r"[+-]?[0-9]+", value))):
                problem = tr("Неверное число в параметре", "Invalid number in argument") + " " + str(i)
                break
        if op == "eWAIT_TIME" and not problem and float(args[0]) < 0:
            problem = tr("Длительность паузы должна быть неотрицательной", "Pause duration must be nonnegative")
    if problem:
        raise ValueError(f"{tr('Строка блока', 'Block line')} {line} · {op} · {problem}")


def changed_records(original, replacement, delimiter, newline):
    """Keep the original line endings for every copied record, including mixed-EOL files."""
    bodies = [record.rstrip("\r\n") for record in original]
    new = replacement.split("\n") if replacement else []
    records = []
    for tag, a, b, x, y in SequenceMatcher(None, bodies, new, autojunk=False).get_opcodes():
        if tag == "equal":
            records.extend(original[a:b])
        else:
            for index in range(x, y):
                validate_command(new[index], delimiter, index + 1)
                records.append(new[index] + newline)
    return records


def apply_commands(records, delimiter, edits):
    """Return the script records, editable blocks and physical rows of their final anchors."""
    blocks, targets = [], {}
    if not records or records[0].partition(delimiter)[0] != "eSTART":
        if edits:
            raise ValueError(tr("Этот ресурс не содержит команд сценария.", "This resource has no scenario commands."))
        return records, blocks, targets
    out = [records[0]]
    start = 1
    newline = records[0][len(records[0].rstrip("\r\n")):] or "\r\n"
    for index in range(1, len(records)):
        op = records[index].rstrip("\r\n").partition(delimiter)[0]
        if op not in _ANCHORS:
            continue
        anchor = index + 1
        original = records[start:index]
        baseline = "\n".join(record.rstrip("\r\n") for record in original)
        text = edits.get(str(anchor), baseline)
        if text != baseline:
            out.extend(changed_records(original, text, delimiter, newline))
        else:
            out.extend(original)
        out.append(records[index])
        targets[anchor] = len(out)
        blocks.append(dict(anchor=anchor, scriptLine=len(out), target=op, original=baseline, text=text))
        start = index + 1
    out.extend(records[start:])
    if edits.keys() - {str(anchor) for anchor in targets}:
        raise ValueError(tr("В проекте указан отсутствующий блок команд.", "The project references a missing command block."))
    return out, blocks, targets

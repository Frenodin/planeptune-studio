"""Indexed children of CL3 effects and skill packages in the ISM2 releases.

Member names are display labels. Addresses use the validated archive ID,
the original CL3 path (including any CPK row), then one or two directory
indices. In VII different models may share links or repeat filenames.
"""
import re
import struct
from donor_gbin import require
from donor_cl3 import directory, members


GAMES = (1, 2, 3, 4, 5, 15, 16, 17)
IMAGES = (".tid", ".dds", ".bmp", ".png", ".jpg", ".jpeg")
_NUMBER = r"(?:0|[1-9][0-9]{0,4})"
_KEY = re.compile(_NUMBER + r"(?:\." + _NUMBER + r")?")


def _kind(raw, member):
    """Distinguish meshes from the many namesake ISM2 motion files."""
    name = member.name.lower()
    start = member.offset
    header = raw[start:start+min(4, member.length)]
    if name.endswith(".mgp2") and header == b"MGP2" and member.length >= 1584:
        return "MGP2_MODEL"
    if name.endswith(".cwd") and header in (b"CWDL", b"CWDB") and member.length >= 2780:
        return "CWD_DATA"
    if name.endswith(".ti") and header[:3] in (b"TIL", b"TIB") and member.length >= 296:
        return "TI_DATA"
    if not name.endswith(".ism2") or member.length < 40:
        return "CL3"
    if header != b"ISM2":
        return "CL3"
    order = ">" if int.from_bytes(raw[start+16:start+20], "big") == member.length else "<"
    length, count = struct.unpack_from(order+"2I", raw, start+16)
    if length != member.length or not 1 <= count <= 64 or 32+8*count > length:
        return "CL3"
    sections = dict(struct.iter_unpack(order+"2I", raw[start+32:start+32+8*count]))
    if len(sections) != count:
        return "CL3"
    if {3, 11, 33} <= sections.keys():
        tag, kind = 11, "ISM2_MODEL"
    elif sections.keys() == {33, 52}:
        tag, kind = 52, "ISM2_MOTION"
    else:
        return "CL3"
    pos = sections[tag]
    if (32+8*count <= pos <= length-12 and
            struct.unpack_from(order+"I", raw, start+pos)[0] == tag and
            struct.unpack_from(order+"I", raw, start+pos+8)[0] > 0):
        return kind
    return "CL3"


def _entry(raw, files, item, row):
    if item.name.lower().endswith(".bin"):
        from donor_scope import clip_number
        if clip_number(raw, files, int(row["key"])) is not None:
            return "SCOPE_DATA"
    return _kind(raw, item)


def rows(raw, files, links, game):
    """Keep the original file rows. Expand one more directory for nested FX."""
    require(game in GAMES, "CL3 source")
    for item, row in zip(files, members(raw, files, links)):
        row["kind"] = _entry(raw, files, item, row)
        yield row
        if not item.name.lower().endswith(".cl3") or not item.length:
            continue
        chunk = raw[item.offset:item.offset+item.length]
        sub, edges = directory(chunk, game)
        for child, line in zip(sub, members(chunk, sub, edges)):
            line["kind"] = _entry(chunk, sub, child, line)
            line["key"] = row["key"]+"."+line["key"]
            line["text"] = item.name+" / "+line["text"]
            line["offset"] += item.offset
            line["fields"] = f"CL3   #{line['key']}   ·   0x{line['offset']:X}\n"+line["fields"]
            yield line


def select(source, archive, name, index, marker, suffix=""):
    """Read the selected member and its containing directory, never a sibling by name."""
    from donor_model import ism_source
    parent, sep, label = name.rpartition(marker)
    require(source.game in GAMES and sep and label.endswith(suffix), "CL3 child")
    key = label.removesuffix(suffix)
    require(_KEY.fullmatch(key) and "@" not in parent, "CL3 member index")
    path, sep, ordinal = parent.partition("#")
    require(path.lower().endswith(".cl3") and
            (not sep if source.game <= 5 else re.fullmatch(r"0|[1-9][0-9]{0,8}", ordinal)),
            "CL3 source path")
    data = ism_source(source, archive, parent, index)[0]
    catalog, links = directory(data, source.game)
    prefix, dot, last = key.rpartition(".")
    if dot:
        require(int(prefix) < len(catalog), "CL3 directory index")
        container = catalog[int(prefix)]
        require(container.name.lower().endswith(".cl3") and container.length, "CL3 child directory")
        data = data[container.offset:container.offset+container.length]
        catalog, links = directory(data, source.game)
    number = int(last)
    require(number < len(catalog), "CL3 child index")
    return parent, prefix+dot, data, catalog, links, catalog[number]


def _layout(source, archive, name, index):
    from donor_static import rigid
    parent, prefix, data, files, links, item = select(source, archive, name, index, "@model/", ".ism2")
    require(_kind(data, item) == "ISM2_MODEL", "CL3 ISM2 geometry")
    raw = data[item.offset:item.offset+item.length]
    view = rigid(raw, ps3=int.from_bytes(raw[16:20], "big")==len(raw), bind_pose=True, preview=True)
    require(len(view["parts"]) <= 256, "CL3 material limit")
    images = {}
    for _, target, _ in links[item.first:item.first+item.count]:
        ref = files[target]
        if not ref.name.lower().endswith(IMAGES):
            continue
        leaf = ref.name.lower()
        number = images.setdefault(leaf, target)
        require(number == target, "Ambiguous CL3 texture link")
    return view, parent+"@image/"+prefix, data, files, images


def slots(source, archive, name, index):
    from donor_links import slots as describe
    view, _, _, _, _ = _layout(source, archive, name, index)
    return describe(view)


def describe(source, archive, name, index, member=None):
    """Open one clip by row ID, including collections with duplicate filenames."""
    from motion_channels import describe as curves
    _, _, data, _, _, item = select(source, archive, name, index, "@model/", ".ism2")
    require(member in (None, item.name) and _kind(data, item) == "ISM2_MOTION", "CL3 ISM2 motion")
    result = curves(data[item.offset:item.offset+item.length])
    return dict(result, members=[item.name], member=item.name)


def model(source, archive, name, index):
    """Resolve colours and optional maps strictly within this model's FILE_LINK slice."""
    from classic_world import png
    from donor_cl3_image import effect
    from donor_ism_materials import _constant, _maps, _safe, _tid
    from donor_model import pack
    from donor_validation import classify, issue

    view, prefix, data, files, targets = _layout(source, archive, name, index)

    def link(key, role, original=None):
        return dict(path=prefix+str(targets[key]), archive=archive, index=index,
                    game=source.game, role=role, original=original)

    images, bindings, maps, issues = {}, {}, {}, []
    for slot in view["parts"]:
        colour = _constant(view, slot, images)
        if colour:
            bindings[slot] = colour
            continue
        refs = view.get("diffuseSamplers", {}).get(slot, ())
        leaves = [_tid(ref) for ref in refs if _safe(ref)]
        key = next((leaf for leaf in leaves if leaf in targets), None)
        if key is None:
            missing = leaves[0] if leaves else slot
            bindings[slot] = "missing/"+missing
            issues.append(issue("missing", slot, missing))
            continue
        bindings[slot] = key
        surfaces = view.get("surfaces", {}).get(slot, ())
        maps[slot] = _maps(link, key, surfaces, targets.__contains__, {})
        if key in images:
            continue
        item = files[targets[key]]
        raw = data[item.offset:item.offset+item.length]
        try:
            images[key] = png(effect(raw, source.game, item.name, 0, {}))
        except (ValueError, KeyError, IndexError, OSError, struct.error) as error:
            issues.append(issue(classify(raw, source.game, error), slot, key))
    result = pack([(name, view, bindings)], images)
    for part in result["meshes"][0]["parts"]:
        if part["sourcePart"] in maps:
            part["sourceMaps"] = maps[part["sourcePart"]]
    if issues:
        result["textureIssues"] = issues[:64]
    for field in ("skippedTriangles", "recoveredVertices"):
        if view.get(field):
            result[field] = view[field]
    return result

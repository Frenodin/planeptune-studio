"""Bounded Tamsoft catalogues. Names are metadata, never file-system instructions."""
from collections import Counter
import io
from itertools import islice
from types import SimpleNamespace
from action_u import directory, require, words


def cat_directory(stream, size):
    """The existing parser recognizes an exact 284-byte Ninja Wars placeholder."""
    stream.seek(0)
    entries = list(islice(directory(stream, size, ninja=True), 50001))
    require(len(entries) <= 50000 and (entries or size == 284), "CAT size")
    if not entries:
        stream.seek(0)
        head = stream.read(256)
        require(len(head) == 256 and words(head, 8)[0] == 0 and not any(head[28:]), "CAT placeholder")
    # Child paths use tag#slot, so a repeated section kind would alias
    # distinct members in the browser and in a comparison report.
    require(len({(kind, slot) for kind, slot, _, _ in entries}) == len(entries), "CAT duplicate slot")
    return entries


def cat(raw):
    return cat_directory(io.BytesIO(raw), len(raw))


def read_labels(stream, members):
    """Read section 11 only if its labels correspond 1:1 to all previous entries."""
    if len(members) < 2 or members[-1][:2] != (11, 0) or any(t == 11 for t, *_ in members[:-1]):
        return {}
    from donor_action_data import _names
    _, _, pos, size = members[-1]
    count = len(members) - 1
    if size not in (16 + 32*count, 16 + 96*count):
        return {}
    stream.seek(pos)
    raw = stream.read(size)
    if len(raw) != size or words(raw, 0)[0] != count:
        return {}
    try:
        # Keep blank labels in place. Dropping one would shift every subsequent name.
        return {(tag, slot): (name, note)
                for (tag, slot, _, _), (_, name, note) in zip(members[:-1], _names(raw), strict=True)}
    except ValueError:
        # Some games repurpose section numbers. Do not lose the underlying directory.
        return {}


def cat_labels(raw, members):
    return read_labels(io.BytesIO(raw), members)


def unique_paths(names):
    """Resolve paths within the displayed list, never by basename or on disk."""
    seen = {}
    for path in names:
        key = path.lower().replace("\\", "/")
        if "#" in key or any(p in ("", ".", "..") or ":" in p for p in key.split("/")):
            continue
        for alias in {key, key.removeprefix("romdata/")}:
            if alias in seen:
                seen[alias] = []
            else:
                seen[alias] = [path]
    return SimpleNamespace(_structured_paths=seen)


def table(raw, ext, names=()):
    from donor_action_data import filenames, dlc_info
    if ext == ".fnm":
        # Validate all group spans before materializing any rows. An empty
        # group is valid, an entirely empty table cannot be displayed.
        require(len(raw) <= 12 << 20, "FNM size")
        groups, version, width, slot = words(raw, 0, 4)
        require(0 < groups <= 64 and (version, width, slot) == (0, 32, 64), "FNM layout")
        end = 16
        for _ in range(groups):
            count, = words(raw, end + width)
            end += width + 4 + count * (4 * width + 3 * slot + 4)
            require(end <= len(raw), "FNM group bounds")
        require(end == len(raw), "FNM trailing data")
        rows = list(filenames(raw, unique_paths(names)))
    else:
        require(ext == ".ifo" and len(raw) <= 2 << 20, "IFO size")
        # dlc_info repeats the full ID list in each description. Limit
        # expansion even for a small table with two large counts.
        ids, _, descriptions, _ = words(raw, 0, 4)
        require(ids * descriptions <= 65536, "IFO expanded ID count")
        rows = list(dlc_info(raw))
    require(0 < len(rows) <= 50000, "table count")
    return rows


def cat_rows(source, row, raw):
    from donor_structured import fields, record
    members = cat(raw)
    labels = cat_labels(raw, members)
    counts = Counter(r.name.lower() for r in source.assets)
    children = {}
    for child in source.assets:
        slot = child.details.get("CAT")
        if (slot and "/" in slot and child.archive == row.archive and child.path == row.path
                and child.name.startswith(row.name + "/") and counts[child.name.lower()] == 1):
            children[slot] = child.name if slot not in children else None
    for tag, slot, offset, length in members:
        key = f"{tag}/{slot}"
        name, note = labels.get((tag, slot), ("", ""))
        details = dict(size=length, offset=offset)
        if name:
            details["name"] = name
        if note:
            details["note"] = note
        yield record(key, "CAT", offset, name or note or f"{tag} · #{slot}", fields(details), children.get(key))

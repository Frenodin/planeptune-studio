"""Stored sound references in SYSTEM. The 16-byte identifiers are opaque."""
from collections import defaultdict
from struct import error, iter_unpack, unpack

from donor_gbin import require
from donor_structured import fields, record


_INDEX, _LIST, _NAMES = "sehashindex.dat", "sehashlist.dat", "wavnamelist.dat"


def _tables(index, listing, names):
    require(len(index) == 131072 and 0 < len(listing) <= 18*12000 and not len(listing)%18
            and 0 < len(names) <= 64*12000 and not len(names)%64, "SE table sizes")
    titles = []
    for (raw,) in iter_unpack("64s", names):
        label, separator, tail = raw.partition(b"\0")
        require(label and separator and not any(tail) and label.decode("ascii").isprintable(), "SE cue name")
        titles.append(label.decode("ascii"))
    items = list(iter_unpack("<16sH", listing))
    starts = [0]*65536
    groups, references = defaultdict(list), defaultdict(list)
    last = -1
    for i, (identifier, wave) in enumerate(items):
        prefix = int.from_bytes(identifier[:2], "big")
        require(prefix >= last and wave < len(titles), "SE list reference")
        if prefix != last:
            starts[prefix] = i
        last = prefix
        groups[prefix].append(i)
        references[wave].append(i)
    # A zero can designate row 0 or an unoccupied slot. The list supplies
    # the first identifier and unambiguously distinguishes those cases.
    require(tuple(starts) == unpack("<65536H", index), "SE prefix index")
    return items, titles, groups, references


def _xact(source):
    if not getattr(source, "root", None):
        return
    from donor_media import bank, banks
    from donor_sound_names import cues
    stem = "sound_s" if source.game <= 3 else "se"
    for archive, path in banks(source.root, source.game):
        if path.stem.casefold() != stem:
            continue
        ids = {i for i, (samples, fmt, _, n, *_) in enumerate(bank(path))
               if samples and n and (fmt >> 5) & 0x3ffff}
        for sheet in sorted(path.parent.glob("*.xsb")):
            if not sheet.resolve(strict=True).is_relative_to(source.root) or sheet.stat().st_size > 16 << 20:
                continue
            for owner, track, title in cues(sheet.read_bytes()):
                if owner == stem and track in ids:
                    yield title, (archive, track, archive, track)


def _disc(directory):
    item = directory.get("sound/se/systemse.acb")
    if item is None:
        return
    from sound_banks import names, table, waves
    raw = directory.read(item, 16 << 20)
    header, = table(raw)
    embedded = waves(raw)
    # The disc media catalog uses the CPK row number rather than its file ID.
    path, number = item.name.rsplit("#", 1)
    for track, labels in names(header).items():
        if track in embedded:
            for title in labels:
                yield title, (path, track, directory.arc, int(number))


def _audio(directory):
    links = defaultdict(set)
    try:
        records = _disc(directory) if directory.game == 17 else _xact(directory.source)
        for title, target in records:
            links[title].add(target)
    except (OSError, ValueError, IndexError, KeyError, error):
        # A missing or unreadable optional bank cannot invalidate the DAT files.
        return {}
    return {title:sorted(targets) for title, targets in links.items()}


def _index_rows(groups, items, titles, link):
    first = 0
    for prefix, rows in groups.items():
        if first < prefix:
            yield _unused(first, prefix)
        names = [titles[items[i][1]] for i in rows]
        data = dict(slot=prefix, first=rows[0], count=len(rows), references=rows, names=names)
        yield record(prefix, "SE_INDEX", 2*prefix, f"{prefix:04X}   ·   "+", ".join(names), fields(data), link)
        first = prefix+1
    if first < 65536:
        yield _unused(first, 65536)


def _unused(start, end):
    return record(start, "SE_UNUSED", start*2, f"{start:04X}–{end-1:04X}   ·   0",
                  fields(dict(first=start, count=end-start, value=0)))


def rows(directory, path):
    files = [directory.get(key) for key in (_INDEX, _LIST, _NAMES)]
    items, titles, groups, refs = _tables(*(directory.read(item, 1 << 20) for item in files))
    if path == _INDEX:
        yield from _index_rows(groups, items, titles, files[1].name)
        return
    links = _audio(directory)
    listing = path == _LIST
    extra = 0
    for i in range(len(items) if listing else len(titles)):
        if listing:
            identifier, wave = items[i]
            data = dict(listIndex=i, identifier=identifier.hex(), slot=int.from_bytes(identifier[:2], "big"))
            kind, offset, target = "SE_LIST", i*18, files[2].name
        else:
            wave = i
            data = dict(listIndices=refs.get(i, []))
            kind, offset, target = "SE_NAME", i*64, files[1].name if i in refs else None
        name = titles[wave]
        data.update(wavNameIndex=wave, name=name)
        key, title = i, f"#{i}   ·   {name}"
        variants = links.get(name, ())
        if len(variants) == 1:
            target, track, archive, ident = variants[0]
            data.update(mediaArchive=archive, mediaIndex=ident, track=track, mediaPath=target)
            kind, key = "SE_WAVE", track
            title += f"   →   {target}  #{track}"
        elif variants:
            data["variants"] = len(variants)
        yield record(key, kind, offset, title, fields(data), target)
        if not listing and len(variants) > 1:
            # A single authored cue may select from many tracks. Present each
            # verified member separately instead of arbitrarily selecting one.
            extra += len(variants)
            require(extra <= 12000, "SE variant count")
            for path_, track, archive, ident in variants:
                details = dict(wavNameIndex=wave, name=name, mediaArchive=archive, mediaIndex=ident,
                               track=track, mediaPath=path_)
                yield record(track, "SE_WAVE", offset, f"{title}   →   {path_}  #{track}", fields(details), path_)

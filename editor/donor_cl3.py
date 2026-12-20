"""Read the CL3 directory and its link graph without loading embedded assets."""
from pathlib import PurePosixPath
import re
from struct import unpack_from
from typing import NamedTuple

from donor_gbin import label, require
from editor_text import tr


class Member(NamedTuple):
    name: str
    offset: int
    length: int
    flags: int
    first: int
    count: int
    recorded: int = 0


def appended_audio(raw, files, tail):
    """ReVerse may leave a stale ACB offset in the original CL3 directory."""
    starts = {tail}
    for member in files:
        if member.offset >= tail and raw[member.offset:member.offset+4] == b"@UTF":
            starts.add(member.offset+member.length)
    for i, member in enumerate(files):
        pos = member.offset
        if pos < tail or raw[pos:pos+4] == b"@UTF":
            continue
        # A replacement must fill a unique, otherwise unclaimed interval,
        # repeat the directory length in its own header and name the same bank.
        ends = {m.offset for m in files if m.offset >= tail and m != member} | {len(raw)}
        stem = PurePosixPath(member.name).stem.encode("cp932")+b"\0"
        matches = [p for p in starts if p+member.length in ends and member.length >= 8
                   and raw[p:p+4] == b"@UTF" and unpack_from(">I", raw, p+4)[0]+8 == member.length
                   and raw.find(stem, p+8, p+member.length) >= 0]
        require(len(matches) == 1, "CL3 ACB replacement")
        files[i] = member._replace(offset=matches[0], recorded=pos)


def directory(raw, game):
    order = "<" if raw[:4] == b"CL3L" else ">"
    require(len(raw) >= 144 and raw[:4] in (b"CL3L", b"CL3B"), "CL3")
    revision, version, sections, offset = unpack_from(order+"4I", raw, 4)
    require(revision == 0 and (version, sections) in ((1,1), (2,2), (3,2)) and offset == 64
            and len(raw) >= offset+80*sections, "CL3 version")
    require(label(raw[64:96]) == "FILE_COLLECTION", "CL3 collection")
    count, size, base = unpack_from(order+"3I", raw, 96)
    end = base+size
    require(0 < count <= 16384 and base >= offset+80*sections and count*560 <= size
            and end <= len(raw), "CL3 directory")
    links = []
    tail = end
    if sections == 2:
        n, length, start = unpack_from(order+"3I", raw, 176)
        # Some short, single-member collections omit the empty link section.
        if any(raw[144:224]):
            require(label(raw[144:176]) == "FILE_LINK" and end <= start <= len(raw)
                    and n <= 100000 and n*32 == length and start+length <= len(raw), "CL3 links")
            tail = start+length
            for pos in range(start, tail, 32):
                flag, target, slot = unpack_from(order+"3I", raw, pos)
                require(target < count, "CL3 link target")
                links.append((flag, target, slot))
    files = []
    for i in range(count):
        pos = base+i*560
        name = label(raw[pos:pos+512])
        flags, off, length, first, n = unpack_from(order+"5I", raw, pos+512)
        start = base+off
        # ReVerse appends replacement ACBs after FILE_LINK without extending
        # FILE_COLLECTION. No other member may alias this region.
        appended = (game == 17 and name.lower().endswith(".acb") and start >= tail
                    and start+length <= len(raw))
        require(name and off >= count*560 and (start+length <= end or appended)
                and first+n <= len(links), "CL3 member")
        files.append(Member(name, start, length, flags, first, n))
    if game == 17 and len(raw) > tail and sections == 2:
        appended_audio(raw, files, tail)
    ranges = sorted((m.offset, m.offset+m.length) for m in files if m.length)
    require(all(a[1] <= b[0] for a,b in zip(ranges, ranges[1:])), "CL3 member overlap")
    cursor = 0
    for member in files:
        if member.count:
            require(member.first == cursor, "CL3 link ranges")
            cursor += member.count
    require(cursor == len(links), "CL3 link count")
    return files, links


def entry_point(files, path, game):
    name = path.split("#")[0].replace("\\", "/").lower()
    code = PurePosixPath(name).parent.name
    candidates = ["main.dat"]
    if game == 14:
        candidates.append(PurePosixPath(name).stem+".dat")
    if game == 4 and re.fullmatch(r"[0-9]{5}", code):
        candidates.extend([code+"_main.dat", code+"main.dat"])
        if name.startswith("skill/"):
            candidates.append("99999_main.dat")
            # Two base VII skills and two DLC skills use other entry numbers.
            alias = {"50304":"50303", "65105":"05105", "41012":"00001", "45107":"00001"}.get(code)
            if alias:
                candidates.append(alias+"_main.dat")
    matches = [i for i,f in enumerate(files) if f.name.lower() in candidates or
               game in (12, 21) and re.fullmatch(r"[\w.-]+_main\.dat", f.name, re.I) or
               game == 21 and re.fullmatch(r"[0-9]{4,5}main\.dat", f.name, re.I)]
    require(len(matches) <= 1, "CL3 duplicate main.DAT")
    if matches:
        return matches[0]
    require(not any(f.name.lower().endswith("main.dat") for f in files), "CL3 · main.DAT")


def members(raw, files, links):
    for i, member in enumerate(files):
        name, pos, length, flags, first, n, recorded = member
        magic = raw[pos:pos+min(length, 8)]
        header = magic[:4].decode("ascii", "backslashreplace")
        if not header.isprintable():
            header = magic.hex(" ")
        lines = [f"CL3   #{i}   ·   {length} B   ·   0x{pos:X}   ·   {header}",
                 f"FILE_COLLECTION   0x{flags:08X}   ·   FILE_LINK   {first} + {n}"]
        if recorded:
            lines.append(tr("В каталоге неверное смещение ACB", "Stale ACB directory offset")
                         +f"   0x{recorded:X}   →   @UTF 0x{pos:X}")
        for index in range(first, first+n):
            flag, target, slot = links[index]
            lines.append(f"[{index}]   {flag}   ·   {slot}   →   #{target}   {files[target].name}")
        yield dict(key=str(i), kind="CL3", offset=pos, text=name, fields="\n".join(lines))


def scripts(raw, path, game, *, related=None, archive=""):
    from donor_stcm import commands
    files, links = directory(raw, game)
    main = entry_point(files, path, game)
    if main is not None:
        member = files[main]
        dat = raw[member.offset:member.offset+member.length]
        dependencies = 0
        for i, row in enumerate(commands(dat, path=path, game=game, related=related, archive=archive)):
            if not i:
                row["fields"] += f"\n\nCL3   #{main}   {member.name}   ·   0x{member.offset:X}   ·   {member.length} B"
            if row["kind"] == "COLLECTION":
                require(dependencies < member.count, "CL3 script links")
                _, target, slot = links[member.first+dependencies]
                row["fields"] += f"\nFILE_LINK   [{slot}]   →   CL3 #{target}   {files[target].name}"
                dependencies += 1
            yield row
        # Early STCM2B (mk2) has no COLLECTION_LINK directory.
        if any(dat[44:48]):
            require(dependencies == member.count, "CL3 script links")
    if main is None or len(files) > 1 or links:
        if game in (1, 2, 3, 4, 5, 15, 16, 17):
            from donor_cl3_children import rows
            yield from rows(raw, files, links, game)
        else:
            yield from members(raw, files, links)
    if game == 14:
        from donor_inner_pssg import rows
        for i, member in enumerate(files):
            start = member.offset
            if member.length >= 8 and raw[start:start+4] == b"PSSG":
                yield from rows(raw[start:start+member.length], i, member.name, start)

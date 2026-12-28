"""Resolve XACT and streamed CRI cue names by wave-bank identity, never by display order."""
from collections import defaultdict
from pathlib import Path
import re
import struct
from donor_streams import check


def sound_waves(b,pos,limit):
    check(0<=pos<=limit-12,"XACT sound offset")
    flags = b[pos]
    n, = struct.unpack_from("<H",b,pos+7)
    check(12<=n<=limit-pos,"XACT sound size")
    if not flags&1:
        yield struct.unpack_from("<HB",b,pos+9)
        return
    count = b[pos+9]
    cursor = pos+10
    if flags&0x0e:
        size, = struct.unpack_from("<H",b,cursor)
        cursor += size
    end = pos+n
    check(count>0 and cursor+9*count<=end,"XACT sound clips")
    starts = [struct.unpack_from("<I",b,cursor+9*j+1)[0] for j in range(count)]+[end]
    check(starts[0]>=cursor+9*count,"XACT event table")
    for start,stop in zip(starts,starts[1:]):
        check(start<stop<=end,"XACT event extent")
        event = b[start:stop]
        if len(event)==17 and event[:2]==b"\x01\x01":
            yield struct.unpack_from("<HB",event,9)
        elif len(event)>=22 and event[:2]==b"\x01\x03":
            # A play-wave event with a weighted list of tracks.
            variants, = struct.unpack_from("<H",event,14)
            check(len(event)==22+variants*5,"XACT event variants")
            for j in range(variants):
                yield struct.unpack_from("<HB",event,22+5*j)


def cues(data):
    if not data.startswith(b"SDBK"):
        check(len(data)>=16,"WSB header")
        pos,n = struct.unpack_from("<II",data)
        check(pos==16 and n<=len(data)-pos,"WSB extent")
        data = data[pos:pos+n]
    check(len(data)>=138 and data.startswith(b"SDBK") and struct.unpack_from("<HH",data,4)==(46,43),
          "XACT sound bank")
    simple,complex_,_,capacity,nw,_,length,sc,cc,names,_,_,_,banks,_,refs,sounds = struct.unpack_from(
        "<HHHHBH11I",data,19)
    count = simple+complex_
    if not count:
        return
    check(count<=capacity and 138<=banks<=banks+64*nw<=sounds<=len(data)
          and (not simple or sounds<=sc<=len(data)-5*simple)
          and (not complex_ or sounds<=cc<=len(data)-15*complex_)
          and refs+6*count<=names<=len(data)-length,"XACT tables")
    owners = [data[k:k+64].split(b"\0",1)[0].decode("ascii").casefold()
              for k in range(banks,banks+64*nw,64)]
    for j in range(count):
        cue = sc+5*j if j<simple else cc+15*(j-simple)
        flag,start = struct.unpack_from("<BI",data,cue)
        if not flag&4:
            continue
        off, = struct.unpack_from("<I",data,refs+6*j)
        check(names<=off<names+length and sounds<=start<min(sc,cc),"XACT cue")
        title = data[off:data.index(b"\0",off,names+length)].decode("cp932")
        if not title.isprintable():
            continue
        for index,bank in sound_waves(data,start,min(sc,cc)):
            check(bank<len(owners),"XACT bank number")
            yield owners[bank],index,title


def labels(root,rows):
    """Return optional display labels. Unknown companion formats leave the audio list intact."""
    banks = defaultdict(set)
    for archive,i,*_ in rows:
        if archive.lower().endswith((".awb",".wwb",".wsb",".xwb")):
            banks[archive].add(i)
    titles = defaultdict(list)
    directories = defaultdict(dict)
    for archive,ids in banks.items():
        path = root/archive
        ext = path.suffix.lower()
        if ext==".awb":
            from sound_banks import names,table
            try:
                pair = path.with_suffix(".acb").resolve(strict=True)
                check(pair.is_relative_to(root) and pair.stat().st_size<=32<<20,"ACB cue sheet")
                sheet, = table(pair.read_bytes())
                for i,words in names(sheet,streaming=True).items():
                    if i in ids:
                        titles[f"{archive}#{i}"].extend(s for s in words if s.isprintable())
            except (OSError,ValueError,KeyError,IndexError,struct.error):
                continue
        else:
            suffix = ".wsb" if ext in (".wwb",".wsb") else ".xsb"
            directories[path.parent,suffix][path.stem.casefold()] = archive
    for (folder,suffix),lookup in directories.items():
        for path in sorted(folder.glob("*"+suffix)):
            try:
                check(path.resolve(strict=True).is_relative_to(root) and path.stat().st_size<=16<<20,"XACT size")
                for bank,i,title in cues(path.read_bytes()):
                    archive = lookup.get(bank)
                    if archive and i in banks[archive]:
                        titles[f"{archive}#{i}"].append(title)
            except (OSError,ValueError,IndexError,struct.error):
                continue
    return {key:" · ".join(dict.fromkeys(names)) for key,names in titles.items() if names}


def dialogue_waves(root, lines):
    """Keep the original dialogue and speaker link, then expose verified XACT cues."""
    from donor_media import bank
    sheet = root / "data/SOUND.xsb"
    audio = root / "data/SOUND.xwb"
    matches = defaultdict(set)
    try:
        if (not all(p.resolve(strict=True).is_relative_to(root) for p in (sheet, audio))
                or sheet.stat().st_size > 16 << 20):
            raise ValueError("XACT source")
        mono = {i for i, (samples, fmt, _, size, *_) in enumerate(bank(audio))
                if samples and size and (fmt >> 2) & 7 == 1 and 8000 <= (fmt >> 5) & 0x3ffff <= 96000}
        for owner, track, title in cues(sheet.read_bytes()):
            if owner == "sound" and track in mono and re.fullmatch(r"[0-9]{8}e?", title):
                matches[title].add(track)
    except (OSError, ValueError, IndexError, struct.error):
        matches.clear()
    for row in lines:
        yield row
        if not row.get("voiceId") or row["kind"] != "dialogue":
            continue
        for suffix in ("", "e"):
            cue = str(row["voiceId"]) + suffix
            ids = matches.get(cue, ())
            if len(ids) != 1:
                continue
            track, = ids
            path = "data/SOUND.xwb"
            yield dict(key=str(track), kind="SE_WAVE", offset=row["offset"]+28,
                       text=f"#{row['key']}   ·   {cue}   →   {path}  #{track}",
                       fields=f"{path}  #{track}\nXACT   {cue}", link=path)


def inferred_roles(game,rows,titles):
    """Search hints for mixed Re;Birth banks. Leave authored cue names intact.

    The XACT category is Default even for music. Re;Birth3 also has short
    mono cues numbered 101 to 114. A numeric title alone is insufficient.
    """
    result = {}
    if game not in (1,2,3):
        return result
    for archive,i,_,seconds,channels,_ in rows:
        bank = archive.casefold()
        if bank not in ("data/sound.xwb","data/sound_e.xwb"):
            continue
        key = f"{archive}#{i}"
        title = titles.get(key,"")
        if (bank=="data/sound.xwb" and channels==2 and seconds>=30 and
                re.fullmatch(r"[0-9]{3}",title)):
            result[key] = "music"
        elif (channels==1 and seconds>0 and
              re.fullmatch(r"[0-9]{7,8}(?:_[ab]|[a-g]?e?)?(?: [0-9]+)?",title)):
            result[key] = "voice"
    return result

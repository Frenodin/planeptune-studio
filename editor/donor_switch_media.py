"""Read the Switch games' sound banks from active Unity bundles, without unpacking them."""
from pathlib import Path
import struct
from donor_streams import Entry,check,switch_end


def candidates(source,only=None):
    prefixes = (("cinema_exedrive_","cinema_trans_","effect__","event_scenario_","event_sound_","sound_")
                if source.game==18 else
                ("effect_se_","event_adv_sound_","event_scenario_","exe_drive_","system_sound_","trans_"))
    for name in source.files:
        if only is not None and name!=only:
            continue
        if name.endswith(".bundle") and Path(name).name.lower().startswith(prefixes):
            yield name


def bundles(source,only=None):
    names = list(candidates(source,only))
    if not names:
        return
    if source.game==19 or source.loose:
        root = source.root if source.game==19 else source.path
        for name in names:
            path = (source.files[name] if source.game==19 else root/name).resolve(strict=True)
            check(path.is_relative_to(root) and 0<path.stat().st_size<=256<<20,"Unity audio bundle")
            yield name,str(path)
        return
    # In a packed installation, adjacent bundles may share a compressed block.
    # Retain only the remainder of that block before advancing the stream.
    with source.stream() as stream:
        end = 0
        tail = b""
        for name in sorted(names,key=source.files.get):
            pos,n = source.files[name]
            check(0<n<=256<<20 and pos>=end-len(tail),"Switch bundle size")
            stop = switch_end(source,pos+n)
            start = max(pos,end)
            parts = [tail[pos-end:]] if pos<end else []
            while start<stop:
                edge = switch_end(source,min(start+(8<<20),stop))
                parts.append(source.read(stream,start,edge-start))
                start = edge
            raw = b"".join(parts)
            check(len(raw)==stop-pos,"Switch bundle range")
            end,tail = stop,raw[n:]
            yield name,raw[:n]


def named(raw):
    if len(raw)<16:
        return
    n, = struct.unpack_from("<I",raw)
    if not (4<n<=512 and raw[n:4+n].lower()==b".acb"):
        return
    name = raw[4:4+n].decode("utf8")
    check(name.isprintable() and "/" not in name and "\\" not in name,"Unity sound name")
    offset = 4+((n+3)&~3)
    check(offset+4<=len(raw),"Unity sound header")
    size, = struct.unpack_from("<I",raw,offset)
    pos = offset+4
    check(0<size<=128<<20 and pos+size<=len(raw)<=pos+size+3 and raw.startswith(b"@UTF",pos),"Unity ACB")
    return name,raw[pos:pos+size]


def banks(source,only=None):
    import UnityPy
    from sound_banks import table
    for archive,data in bundles(source,only):
        env = UnityPy.load(data)
        texts = sorted((o for o in env.objects if o.type.name=="TextAsset"),key=lambda o:o.path_id)
        for k,obj in enumerate(texts):
            pair = named(obj.get_raw_data())
            if not pair:
                continue
            fname,blob = pair
            header, = table(blob)
            # A zero-duration timeline marker has no waveform or external
            # stream. Preserve its source bundle without creating a dead clip.
            if not header.get("AwbFile") and not header.get("WaveformTable"):
                cues = table(header.get("CueTable"))
                if all(c.get("Length")==0 and c.get("NumRelatedWaveforms")==0 for c in cues):
                    continue
            yield Entry(archive,fname,k,len(blob),None,0,"switch-acb"),blob


def entries(source):
    for entry,_ in banks(source):
        yield entry


def selected(source,archive,name,index):
    for entry,blob in banks(source,archive):
        if entry.index==index and entry.name==name:
            return blob
    raise ValueError("Switch audio ID")

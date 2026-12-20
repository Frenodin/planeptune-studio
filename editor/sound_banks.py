"""Read the in-memory AWB waves of an indexed Unity ACB bank. No extraction of whole bundles."""
import struct
from studio_media import tr
from cri_tables import utf


def table(blob):
    # ACB uses a version in the upper half of the UTF row-offset word.
    if not blob:
        return []
    payload = blob[:8]+bytes(2)+blob[10:]
    # Some single-row ACF / ACB Header revisions count fewer bytes in the
    # stride than the fields actually occupy. The string table immediately
    # follows the true row. Accept only the observed layouts.
    if len(payload)>=32 and payload.startswith(b"@UTF"):
        size,start,strings,binary,title,cols,stride,count=struct.unpack_from(">5IHHI",payload,4)
        if (count==1 and strings-start<65536 and (cols,strings-start-stride) in ((64,8),(96,24))
                and 24+5*cols<=start<strings<=binary<=size<=len(payload)-8
                and strings+title+7<=binary and payload.startswith(b"Header\0",8+strings+title)):
            payload=payload[:26]+struct.pack(">H",strings-start)+payload[28:]
    try:
        return utf(payload)
    except UnicodeDecodeError:
        # Older Japanese cue tables in PC releases use Windows-31J.
        # Retry this nested table only. Leave unrelated archive names UTF-8.
        return utf(payload, encoding="cp932")


def names(bank,*,streaming=False):
    result={}
    waves=table(bank.get("WaveformTable"))
    cues=table(bank.get("CueTable"))
    tracks=table(bank.get("TrackTable"))
    sequences=table(bank.get("SequenceTable"))
    events=table(bank.get("TrackEventTable") or bank.get("CommandTable"))
    synth=table(bank.get("SynthTable"))
    def resolve(kind,i,depth=0):
        if depth>8:return
        if kind==1:
            w=waves[i]
            code=w.get("StreamAwbId" if streaming else "MemoryAwbId",w.get("Id",-1))
            if code not in (-1,65535):yield code
        if kind==2:
            for ref,n in struct.iter_unpack(">HH",synth[i]["ReferenceItems"]):
                yield from resolve(ref,n,depth+1)
        if kind==3:
            for idx, in struct.iter_unpack(">H",sequences[i]["TrackIndex"]):
                cmd=events[tracks[idx]["EventIndex"]]["Command"]
                p=0
                while p+3<=len(cmd):
                    code,length=struct.unpack_from(">HB",cmd,p)
                    if code in (2000,2003) and length>=4:
                        ref,n=struct.unpack_from(">HH",cmd,p+3)
                        yield from resolve(ref,n,depth+1)
                    p+=3+length
    for cue in table(bank.get("CueNameTable")):
        try:
            row=cues[cue["CueIndex"]]
            for i in resolve(row["ReferenceType"],row["ReferenceIndex"]):
                result.setdefault(i,[]).append(cue["CueName"])
        except (IndexError,KeyError,struct.error):
            continue
    return result


def read(a,asset):
    if not asset.endswith(".acb.bytes"):raise ValueError("ACB")
    obj=a.asset(asset,"TextAsset")[1]
    raw=obj.get_raw_data()
    return waves(raw)


def waves(raw):
    start=raw.index(b"@UTF")
    bank=table(raw[start:])[0]
    awb=bank["AwbFile"]
    if awb.startswith(b"CPK "):
        h=table(awb[16:])[0]
        offset,align=h["ContentOffset"],h["Align"]
        info=table(awb[h["ItocOffset"]+16:])[0]
        entries=table(info["DataL"])+table(info["DataH"])
        result={}
        ids=names(bank)
        if not align or len(entries)!=h["Files"]:raise ValueError("CPK / ITOC")
        for r in sorted(entries,key=lambda r:r["ID"]):
            ident=r["ID"]
            end=offset+r["FileSize"]
            if ident in result or not offset<end<=len(awb):raise ValueError("CPK wave")
            result[ident]=(" · ".join(dict.fromkeys(ids.get(ident,[]))) or f"AWB #{ident}",awb[offset:end])
            offset=(end+align-1)//align*align
        return result
    if len(awb)<16 or not awb.startswith(b"AFS2"):raise ValueError(tr("Нет встроенных звуков.","No embedded sound."))
    width,id_width=awb[5],awb[6]
    count,align=struct.unpack_from("<IH",awb,8)
    if not 0<count<65536 or not align or width not in (2,4,8) or id_width not in (2,4):raise ValueError("AWB")
    offset=16+count*id_width
    table_end=offset+(count+1)*width
    if table_end>len(awb):raise ValueError("AWB table")
    def number(at,size):return int.from_bytes(awb[at:at+size],"little")
    ids=names(bank)
    result={}
    for i in range(count):
        ident=number(16+i*id_width,id_width)
        begin=number(offset+i*width,width)
        begin=(begin+align-1)//align*align
        end=number(offset+(i+1)*width,width)
        if not table_end<=begin<end<=len(awb) or ident in result:raise ValueError("AWB offset")
        result[ident]=(" · ".join(dict.fromkeys(ids.get(ident,[]))) or f"AWB #{ident}",awb[begin:end])
    return result


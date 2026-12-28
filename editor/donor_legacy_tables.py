"""Legacy PC and console event, animation and configuration tables."""
import math
import re
import struct
from donor_gbin import require


def tables(raw, name, game, source=None, archive=None):
    from donor_data_vii import events, itom
    from viir_data import anm_rows, lip_rows
    original = name
    name = name.partition("#")[0].lower()
    ext = name.rsplit(".",1)[-1]
    if ext == "ssa":
        return ssa(raw, source, archive, original)
    if ext == "ma" and source is not None:
        from donor_ma import Scene
        return Scene(raw, source, archive, original).rows()
    readers = dict(lip=lip_rows, anm=anm_rows, mpb=itom, acf=acf, amb=amb, ma=ma)
    if ext in readers:
        return readers[ext](raw)
    if game in (1,2,3,5) and re.fullmatch(r"(?:ver[0-9]{3}/)?dlc[0-9]{3}\.txt",name):
        return description(raw)
    if game in (2,3,5) and name == "sce_sys/param.sfo":
        return sfo(raw)
    if game in (1,15,16,17) and ext=="bin" and "/scope/" in name:
        return mk2_scope(raw) if game==15 else events(raw)
    if game in (4,11,14) and ext=="env":
        from viir_data import envelope_rows
        # Seven original VII files are filled with zeros and have no audio header.
        if 0 < len(raw) <= 65536 and not any(raw):
            return [record("ENV",0,0,"∅",f"{len(raw)} × 0x00")]
        return envelope_rows(raw)
    return None


def record(kind,key,offset,text,fields):
    return dict(key=str(key),kind=kind,offset=offset,text=text,fields=fields)


def description(raw):
    require(1 <= len(raw) <= 65536 and re.match(rb"[0-9]{3},",raw), "DLC text")
    try:
        raw.decode("utf8")
        codec = "utf-8"
    except UnicodeDecodeError:
        codec = "cp932"
    pos = 0
    for i,line in enumerate(raw.splitlines(keepends=True)):
        text = line.decode(codec).rstrip("\r\n\0")
        yield record("DLC",i,pos,text,f"{codec.upper()}   ·   0x{pos:X}\n{text}")
        pos += len(line)


def sfo(raw):
    require(20 <= len(raw) <= 65536 and raw[:4]==b"\0PSF","SFO")
    version,names,data,n = struct.unpack_from("<4I",raw,4)
    require(version==0x101 and 0<n<=512 and 20+16*n<=names<data<=len(raw),"SFO table")
    for i in range(n):
        pos = 20+16*i
        key,kind,size,span,offset = struct.unpack_from("<HHIII",raw,pos)
        key += names
        offset += data
        end = raw.find(b"\0",key,data)
        require(key<end and size<=span and offset+span<=len(raw),"SFO field")
        name = raw[key:end].decode("ascii")
        if kind==0x404:
            require(size==4,"SFO integer")
            value = str(struct.unpack_from("<I",raw,offset)[0])
        else:
            require(kind==0x204 and size>0 and raw[offset+size-1]==0,"SFO string")
            value = raw[offset:offset+size-1].decode("utf8")
        yield record("SFO",name,offset,value,f"{name}   ·   0x{kind:04X}   ·   {size} B\n{value}")


def acf(raw):
    """Audio settings and named nested @UTF rows. Keep binary fields as sizes."""
    from sound_banks import table
    require(32<=len(raw)<=1<<20 and raw.startswith(b"@UTF"),"ACF")
    def fields(values):
        return "\n".join(f"{key}   {value if not isinstance(value,bytes) else str(len(value))+' B'}"
                         for key,value in values.items())
    header, = table(raw)
    yield record("ACF","Header",0,"Header",fields(header))
    for key,blob in header.items():
        if not isinstance(blob,bytes) or not blob.startswith(b"@UTF"):
            continue
        pos = raw.find(blob)
        require(pos>=0 and len(blob)>=32,"ACF nested table")
        start, = struct.unpack_from(">H",blob,10)
        stride,n = struct.unpack_from(">HI",blob,26)
        require(n<=4096 and 8+start+n*stride<=len(blob),"ACF rows")
        for i,row in enumerate(table(blob)):
            text = next((v for v in row.values() if isinstance(v,str) and v),key)
            yield record("ACF",f"{key}.{i}",pos+8+start+stride*i,text,key+"\n"+fields(row))


def mk2_scope(raw):
    """Fixed-width predecessor of SD_H. All fields are shown in source order."""
    require(len(raw) in (396,428,652),"SCOPE size")
    groups = [(0,"HH",1),(4,"HHf",9),(76,"HH",8),(108,"HH16s16s",8)]
    if len(raw)>396:
        groups += [(396,"HH",4),(412,"HHff",20) if len(raw)==652 else (412,"HH",4)]
    for start,descriptor,n in groups:
        layout = struct.Struct(">"+descriptor)
        for i in range(n):
            pos = start+layout.size*i
            values = []
            for v in layout.unpack_from(raw,pos):
                if isinstance(v,bytes):
                    v = v.split(b"\0",1)[0].decode("ascii")
                    require(v.isprintable(),"SCOPE name")
                if isinstance(v,float):
                    require(math.isfinite(v),"SCOPE number")
                values.append(str(v))
            key = f"{start}.{i}"
            yield record("SCOPE",key,pos,"   ".join(values),
                         f"0x{pos:X}   ·   {layout.format}\n" +
                         "\n".join(f"[{j}]   {v}" for j,v in enumerate(values)))


def amb_samples(raw):
    require(len(raw)>=128 and raw[:4] in (b"BMAM",b"MAMB"),"AMB")
    order = "<" if raw[:4]==b"BMAM" else ">"
    version,rate,channels,a,b,frames = struct.unpack_from(order+"If4I",raw,4)
    require(version==4 and 0<rate<=240 and 6<=channels<=4096 and 1<=frames<=65536
            and 128+channels*frames*4==len(raw),"AMB layout")
    for channel in range(channels):
        pos = 128+channel*frames*4
        # Two signed tracks precede the last four float tracks. Their
        # original 0xFFFFFFFF sentinel is -1, not a floating-point NaN.
        integer = channel-channels in (-6,-5)
        values = struct.unpack_from(order+str(frames)+("i" if integer else "f"),raw,pos)
        require(all(math.isfinite(v) for v in values),"AMB samples")
        yield channel,pos,rate,values,"i32" if integer else "f32"


def amb(raw):
    for channel,pos,rate,values,storage in amb_samples(raw):
        text = f"#{channel}   ·   {len(values)}   ·   {rate:g} Hz   ·   {storage}"
        yield record("AMB",channel,pos,text,
                     text+"\n"+"\n".join(f"[{i}]   {v:.7g}" for i,v in enumerate(values)))


def label(raw):
    name = raw.partition(b"\0")[0]
    try:
        return name.decode("cp932")
    except UnicodeDecodeError:
        return name.decode("utf8")


def ma(raw):
    """Image references and layer directory. Authoring paths are never followed."""
    require(len(raw)>=288 and raw[:8] in (b"MAL0002\0",b"MAL0003\0",b"MAB0001\0",b"MAB0002\0"),"MA")
    order = ">" if raw[2:3]==b"B" else "<"
    files,n,layers,m,nodes,count,config,span = struct.unpack_from(order+"8I",raw,16)
    if raw[:8] == b"MAB0001\0":
        # Version 1 has no intermediate node table.
        nodes,count,config,span = layers,0,0,0
    require(288<=files<=nodes<=layers<=len(raw) and 780*n==nodes-files
            and 0<m<=8192 and layers+180*m<=len(raw)
            and (config==span==0 or config==288 and config+span==files),"MA layout")
    title = raw[:7].decode("ascii")
    yield record("MA","H",0,title,
                 f"{title}\n0x{files:X}   × {n}\n0x{nodes:X}   × {count}\n0x{layers:X}   × {m}")
    for i in range(n):
        pos = files+i*780
        name = label(raw[pos:pos+256]).replace("\\","/").rsplit("/",1)[-1]
        yield record("MA",f"F{i}",pos,name,f"{title}   ·   #{i}   ·   0x{pos:X}\n{name}")
    for i in range(m):
        pos = layers+180*i
        name = label(raw[pos:pos+40])
        pairs = struct.unpack_from(order+"35I",raw,pos+40)
        values = [f"[{j}]   {v}   ·   0x{v:X}" for j,v in enumerate(pairs) if v]
        yield record("MA",f"L{i}",pos,name,f"{name}   ·   #{i}\n"+"\n".join(values))


_STATIC = {b"PART",b"NAME",b"AREA",b"ORGX",b"ORGY",b"TBDT",b"MYID",b"PAID",b"CHID",b"PCID",b"SUCD"}


def sprite_parts(raw):
    require(len(raw)>=32 and raw[:4]==b"SSAD","SSA")
    version,_,frames,_,parts,fps,scale = struct.unpack_from("<7I",raw,4)
    require(version in (0x33200,0x32000,0x40002) and frames<=100000 and 0<parts<=4096
            and 0<fps<=240 and scale>0,"SSA header")
    part = -1
    pos = 32
    while pos<len(raw):
        require(pos+8<=len(raw),"SSA record")
        tag,n = struct.unpack_from("<4sI",raw,pos)
        require(re.fullmatch(rb"[A-Z0-9_]{4}",tag),"SSA tag")
        if tag==b"PART":
            part += 1
        require(0<=part<parts,"SSA part")
        start = pos+8
        params = ()
        if tag not in _STATIC:
            require(start+8<=len(raw),"SSA track")
            params = struct.unpack_from("<II",raw,start)
            start += 8
        require(n<=len(raw)-start,"SSA data")
        yield part,pos,tag.decode("ascii"),params,raw[start:start+n]
        pos = start+n
    require(part+1==parts,"SSA parts")


def ssa(raw, source=None, archive=None, name=None):
    slots = set()
    sprite = False
    for i,(part,pos,tag,params,buf) in enumerate(sprite_parts(raw)):
        if not i:
            frames,_,parts,fps,scale = struct.unpack_from("<5I",raw,12)
            yield record("SSA","H",0,"SSAD",f"{frames}   ·   {fps} Hz   ·   {parts} × PART   ·   {scale}")
        if tag=="PART":
            sprite = buf == bytes(4)
        elif tag=="PCID" and sprite and len(buf)==4:
            slots.add(struct.unpack("<I",buf)[0])
        if tag=="NAME":
            value = label(buf)
        elif tag=="UDAT" and buf:
            from donor_sprite_timeline import events
            value = "\n".join(f"#{frame}   ·   {frame/fps:.6g} s   {text}"
                              for frame,text in events(buf,frames))
        else:
            require(len(buf)%4==0,"SSA integers")
            values=struct.unpack("<"+str(len(buf)//4)+"i",buf)
            if params and len(values)>1 and values[0]>0 and (len(values)-1)%values[0]==0:
                stride = (len(values)-1)//values[0]
                value = "\n".join("   ".join(map(str,values[k:k+stride]))
                                  for k in range(1,len(values),stride))
            else:
                value = "   ".join(map(str,values))
        prefix = "   ".join(map(str,params))
        title = f"#{part}   {tag}"
        yield record("SSA",i,pos,title+("   "+value if tag=="NAME" else ""),
                     f"{title}   ·   0x{pos:X}   {prefix}\n{value}")
    if source is not None and slots:
        from donor_sprite_assets import image_rows
        yield from image_rows(source, archive, name, slots)

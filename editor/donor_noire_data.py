"""Hyperdevotion Noire data viewer for PCK members and free-standing records."""
import math
import re
from struct import iter_unpack, unpack_from

from action_u import words
from donor_gbin import require
from donor_structured import fields, record


def _link(source, key):
    archive = key.split(".pck/")[0]+".pck" if ".pck/" in key else key
    hits = [n for n in source._structured_paths.get(archive,()) if n.lower().split("#")[0] == key]
    return hits[0] if len(hits) == 1 else None


def _config(raw, base, key):
    rows = raw.splitlines(keepends=True)
    expected = (4,) if key.endswith("screen.txt") else (2,2,1,4,1)
    require(len(rows) == len(expected), "Configuration rows")
    p = base
    for i,(line,count) in enumerate(zip(rows,expected)):
        text = line.decode("ascii").strip()
        values = [float(t) for t in re.split(r"[\s,]+",text)]
        require(len(values) == count and all(math.isfinite(x) for x in values), "Configuration values")
        yield record(i,"TXT",p,text,fields(dict(row=i,values=values)))
        p += len(line)


def _glyphs(raw, base):
    size,n = words(raw,0,2)
    require(0 < size <= 4096 and 0 < n <= 50000 and 16+n*20 == len(raw), "Font CODE")
    scale = unpack_from("<ff",raw,8)
    for i,(key,u,v,left,width) in enumerate(iter_unpack("<Iffii",raw[16:])):
        sym = key.to_bytes(4,"big").lstrip(b"\0").decode("utf-8")
        require(len(sym) == 1 and all(math.isfinite(x) for x in (u,v,*scale)), "Glyph")
        code = f"U+{ord(sym):04X}"
        values = dict(index=i,symbol=sym,code=code,utf8=f"{key:X}",uv=(u,v),left=left,width=width,
                      cell=size,scale=scale)
        yield record(code,"Glyph",base+16+i*20,f"{sym}   {code}",fields(values))


def _layers(raw,base):
    require(raw[:1] == b"\xFE", "Layer header")
    p = 0
    while p < len(raw):
        if raw[p] in (0xFD,0xFE):
            section = raw[p]
            p += 1
            require(p < len(raw), "Layer group")
        end = raw.index(0,p+1)
        name = raw[p+1:end].decode("cp932")
        require(name.lower().endswith(".tga"), "Layer name")
        yield record(raw[p],"Layer",base+p,name,fields(dict(group=section,slot=raw[p],name=name)))
        p = end+1


def _pieces(raw, base, key, source):
    require(len(raw) >= 20, "SPTX header")
    flags,w,h,aw,ah,th,n = unpack_from("<6HI",raw,4)
    require(0 < n <= 50000 and len(raw)==20+n*10 and w*h*aw*ah*th > 0, "SPTX entries")
    link = _link(source,key[:-4]+".tex")
    for i,(x,y,u,v,width) in enumerate(iter_unpack("<5H",raw[20:])):
        require(width and x+width <= w and y < h and u+width <= aw and v+th <= ah, "SPTX strip")
        height = min(th,h-y)
        info = dict(canvas=(w,h),atlas=(aw,ah),tileHeight=th,source=(u,v),destination=(x,y),
                    extent=(width,height),flags=flags)
        yield record(i,"SPTX",base+20+i*10,f"({u}, {v}) → ({x}, {y})   ·   {width} × {height}",fields(info),link)


def _map(raw,base,key,source):
    if key.startswith(("mapdata/mapdata_", "mapdata/skillmapdata.")):
        require(len(raw)==112, "MapData")
        for i in range(6):
            vector = unpack_from("<4f",raw,i*16)
            require(all(math.isfinite(x) for x in vector), "Map vector")
            yield record(i,"MapData",base+i*16,f"[{i}]   {vector}",fields(dict(vector=vector)))
        yield record(6,"MapData",base+96,"MapData   [6]",fields(dict(params=unpack_from("<4i",raw,96))))
        return
    grid = key.startswith("mapdata/mapgrid_")
    match = re.fullmatch(r"mapdata/mapgrid_(\d+_\d+)\.bin" if grid else
                         r"model/map/main/map(\d+_\d+)_gridbase\.bin",key)
    width = 4 if grid else 12
    require(match and 0 < len(raw) <= 50000*width and len(raw)%width == 0, "MapGrid")
    name = match[1]
    other = f"model/map/main/map{name}_gridbase.bin" if grid else f"mapdata/mapgrid_{name}.bin"
    link = _link(source,other)
    for i,p in enumerate(range(0,len(raw),width)):
        if grid:
            value, = words(raw,p)
            values = dict(index=i,value=value,bytes=list(raw[p:p+4]))
            title = f"[{i}]   {value:08X}"
        else:
            params = unpack_from("<3i",raw,p)
            values = dict(index=i,params=params)
            title = f"[{i}]   {params}"
        yield record(i,"MapGrid" if grid else "GridBase",base+p,title,fields(values),link)


def noire_rows(raw, base, name, source):
    key = name.lower().split("#")[0]
    if key.endswith(".txt"):
        return _config(raw,base,key)
    if key.endswith(".code"):
        return _glyphs(raw,base)
    if key.endswith("/layername.bin"):
        return _layers(raw,base)
    if key.endswith("/face.uca.bin"):
        require(len(raw) == 84, "UCA")
        head = unpack_from(">3I",raw)
        params = dict(header=head,values=unpack_from(">6f",raw,12),mode=unpack_from(">I",raw,36)[0],
                      factor=unpack_from(">f",raw,40)[0],counts=unpack_from(">4I",raw,44),
                      factors=unpack_from(">6f",raw,60))
        return iter((record(0,"UCA",base,"face.uca",fields(params)),))
    if raw.startswith(b"SPTX"):
        return _pieces(raw,base,key,source)
    if key.startswith(("mapdata/","model/map/")):
        return _map(raw,base,key,source)
    if key == "script/action/w032a.bin" and raw.startswith(b"\0\0K"):
        from donor_noire_script import script
        return script(raw,base,key,source,2)
    require(raw[:4] == b"STSC" and len(raw) >= 16 and words(raw,4,2) == (14,4), "STSC header")
    if "/database" in key:
        from donor_noire_db import database
        return database(raw,base,source)
    from donor_noire_script import script
    return script(raw,base,key,source)

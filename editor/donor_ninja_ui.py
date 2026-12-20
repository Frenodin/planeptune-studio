"""Ninja Wars UI bindings, map placements and variable definitions."""
import json
import re
from struct import unpack_from

from action_u import words
from donor_gbin import label, require
from donor_structured import fields, record


def _csv(raw, base):
    for i, match in enumerate(re.finditer(rb"[^\r\n]+",raw)):
        line = match[0].decode("cp932")
        yield record(i,"CSV",base+match.start(),line.rstrip(",") or line,line)


def _font(raw, base):
    data = json.loads(raw)
    if isinstance(data, dict):
        require(isinstance(data.get("FontSet"),list), "FontSet")
        yield record(0,"JSON",base,"FontSet",fields(data))
        return
    require(isinstance(data,list) and 0 < len(data) <= 50000, "UI font")
    pos = 0
    decoder = json.JSONDecoder()
    text = raw.decode("utf-8")
    for i, item in enumerate(data):
        require(isinstance(item,dict) and ("FontSet" in item or "BodyColor" in item), "UI font set")
        pos = text.index("{",pos)
        at = base+len(text[:pos].encode("utf-8"))
        _, pos = decoder.raw_decode(text,pos)
        title = "FontSet" if "FontSet" in item else "BodyColor"
        yield record(i, "JSON", at, f"{title}  [{i}]", fields(item))


def _menu(raw, base):
    n, = words(raw,0)
    if not n and len(raw)==4:
        yield record(0,"OP",base,"Menu   0","count = 0")
        return
    require(0 < n <= 50000 and 4+164*n <= len(raw), "Menu count")
    p = 4
    for i in range(n):
        pos = p
        event = label(raw[p:p+32])
        op, = words(raw,p+96)
        values = words(raw,p+32,16)
        p += 100
        args = []
        for _ in range(8):
            tag, = words(raw,p)
            require(tag <= 4, "Menu argument")
            size = 32 if tag == 3 else 4
            require(p+4+size <= len(raw), "Menu extent")
            value = label(raw[p+4:p+36]) if tag == 3 else unpack_from("<i",raw,p+4)[0]
            args.append((tag,value))
            p += 4+size
        text = f"{event}   OP {op}   "+"  ".join(str(v) for t,v in args if t)
        yield record(i, "OP", base+pos, text.strip(), fields(dict(event=event,op=op,values=values,args=args)))
    require(p == len(raw), "Menu end")


def _scene(raw, base):
    n, = words(raw,192)
    require(196+32*n+4 <= len(raw), "UI scene")
    for i in range(3):
        at = i*64
        path = label(raw[at:at+64])
        yield record(i,"CAT",base+at,path or f"CAT #{i}",path)
    for i in range(n):
        at = 196+i*32
        path = label(raw[at:at+32])
        yield record(i,"SWAP",base+at,path or f"SWAP #{i}",path)
    p = 196+n*32
    for kind, width in (("UI",140),("UI LINK",96)):
        count, = words(raw,p)
        p += 4
        require(p+count*width <= len(raw), "UI records")
        for i in range(count):
            if width == 140:
                values = dict(name=label(raw[p:p+32]), flags=words(raw,p+32,2),
                              state=label(raw[p+40:p+72]), parent=label(raw[p+72:p+104]),
                              index=words(raw,p+104)[0], node=label(raw[p+108:p+140]))
            else:
                values = dict(name=label(raw[p:p+32]), event=label(raw[p+32:p+64]), target=label(raw[p+64:p+96]))
            yield record(i,kind,base+p,values["name"] or f"{kind} #{i}",fields(values))
            p += width
    require(p == len(raw), "UI scene end")


def _animation_index(raw, base):
    version, n, zero, width = words(raw,0,4)
    start = 8+version*4+n*4
    require(version in (2,3) and words(raw,8,version) == tuple(range(0,version*64,64))
            and 0 < n <= 50000 and start < len(raw), "UI states")
    offsets = words(raw,8+version*4,n)+(len(raw)-start,)
    require(offsets[0] == 0, "UI state offsets")
    for i,(p,end) in enumerate(zip(offsets,offsets[1:])):
        p, end = p+start, end+start
        require(p+32 <= end <= len(raw), "UI state extent")
        name = label(raw[p:p+32])
        values = dict(name=name,bytes=end-p,params=raw[p+32:end].hex(" "))
        yield record(i, "UI STATE", base+p, name or f"#{i}",fields(values))


def placements(raw, base):
    version, a, b, count = words(raw,0,4)
    require((version,a,b) == (1,0,0) and count <= 50000, "Placement")
    if not count:
        require(len(raw) == 16, "Placement end")
        yield record(0,"Placement",base,"Placement   0","count = 0")
        return
    if len(raw) == 16+128*count:
        parts = [(0,count,16,128)]
    else:
        pos = 16+16*count
        parts = []
        for i in range(count):
            n, start, x, y = words(raw,16+i*16,4)
            require(start == pos and pos+n*48 <= len(raw), "Placement path")
            parts.append((i,n,start,48))
            pos += n*48
        require(pos == len(raw), "Placement path end")
    for group,n,pos,width in parts:
        for i in range(n):
            p = pos+i*width
            xyz = unpack_from("<3f",raw,p)
            values = dict(group=group,index=i,position=xyz)
            if width == 128:
                values.update(rotation=unpack_from("<3f",raw,p+12),scale=unpack_from("<3f",raw,p+24))
            values["words"] = words(raw,p,width//4)
            yield record(i, "Placement", base+p, f"[{group}, {i}]   {xyz}",fields(values))


def _variables(raw, base, slot):
    n, = words(raw,0)
    if not n:
        require(len(raw) == 4, "Variable table")
        yield record(0,"VAR",base,"VAR   0","count = 0")
    elif slot == 5:
        # The directory also carries two entries after its declared count.
        require(len(raw)-4-n*36 in (0,72), "Variable directory")
        for i in range((len(raw)-4)//36):
            p = 4+i*36
            mode, = words(raw,p)
            name = label(raw[p+4:p+36])
            yield record(i,"VAR",base+p,name or f"VAR #{i}",fields(dict(mode=mode,name=name,declared=n)))
    else:
        offsets = words(raw,4,n)+(len(raw),)
        require(offsets[0] == 4+4*n, "Variable index")
        for i,(p,q) in enumerate(zip(offsets,offsets[1:])):
            require(p < q <= len(raw), "Variable range")
            end = raw.index(0,p+1,q)
            name = label(raw[p+1:end])
            yield record(i,"VAR",base+p,name or f"VAR #{i}",fields(dict(mode=raw[p],name=name,value=raw[end+1:q].hex(" "))))


def cat_rows(raw, base, name):
    key, slot = name.lower().rsplit("#",1)
    if key.startswith("binary/placement/"):
        yield from placements(raw,base)
    elif int(slot) == 0:
        yield from _csv(raw,base)
    elif key.endswith("_fnt.cat/5"):
        yield from _font(raw,base)
    elif key.endswith("menu_script.cat/5"):
        yield from _menu(raw,base)
    elif key.endswith("ui_script_scene.cat/5"):
        yield from _scene(raw,base)
    elif key.endswith("ui_script_anim.cat/5"):
        yield from _animation_index(raw,base)
    elif key.endswith("script_variable.cat/5"):
        yield from _variables(raw,base,int(slot))
    else:
        raise ValueError("CAT section 5")

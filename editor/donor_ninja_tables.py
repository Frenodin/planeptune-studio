"""Ninja Wars fixed tables, object connections and mission logic.

Rows use their physical offsets. Only declared entries are used for links.
Several retail files have old data past the end of the last table.
"""
from pathlib import PurePosixPath
from struct import unpack_from

from action_u import words
from donor_gbin import label, require
from donor_structured import fields, record
from donor_ninja_data import TextTable, _link
from editor_text import tr


def _text(source):
    if not hasattr(source, "_ninja_text"):
        source._ninja_text = TextTable(source.read("Text/text.ttb"))
    return source._ninja_text


def _payload(buf):
    size = len(buf)
    values = {"bytes":size, "u32":words(buf,0,size//4)}
    if size%4:
        values["tail"] = buf[size//4*4:]
    return values


def _extra(raw, pos):
    if pos < len(raw):
        size = len(raw)-pos
        title = tr("За пределами таблицы", "Past the table")
        yield record("–",title,pos,f"{title}   ·   {size:,} B",fields(dict(start=pos,end=len(raw),bytes=size)))


def _line(source, buf, pos, key, kind, values, names=(), refs=(), link=None):
    """Fixed strings may contain bytes from the previous row after their terminator."""
    parts, texts = [], []
    for off,width in names:
        require(0 <= off < off+width <= len(buf), "String field")
        token = label(buf[off:off+width]).strip()
        values[f"str[{off}]"] = token
        if token:
            parts.append(token)
    for off in refs:
        ident, = words(buf,off)
        if not ident:
            continue
        labels = _text(source).labels(ident)
        values[f"TTB[{off}]"] = f"{ident:08X}"
        if labels:
            texts.append(f"+{off}   {ident:08X}\n"+"\n".join(labels))
            if len(texts) == 1:
                parts.insert(0,labels[0])
    values.update(_payload(buf))
    caption = "   ·   ".join(parts) or f"{kind}   #{key}"
    return record(key,kind,pos,caption,"\n".join([fields(values),*texts]),link)


def _connections(raw, source, effect):
    n, = words(raw,0)
    start = end = 4+12*n
    width = 168 if effect else 116
    require(0 < n <= 50000 and start <= len(raw), "Connection directory")
    for i in range(n):
        pos = 4+i*12
        key,count,off = words(raw,pos,3)
        require(end == start+off and end+count*width <= len(raw), "Connection bounds")
        if not count:
            yield record(key,"LINK",pos,f"[{i}]   {key:08X}   ·   0","count = 0")
        for j in range(count):
            buf = raw[end:end+width]
            name = label(buf[:32])
            role = label(buf[32:64])
            q = 64 if effect else 68
            socket = label(buf[q:q+32])
            info = dict(group=i,entry=j,groupID=key,offset=off,name=name,role=role,socket=socket)
            info.update(_payload(buf))
            link = None if effect else _link(source,f"mdl/tmd/{name}.tmd2")
            yield record(key,"FX" if effect else "LINK",end,
                         f"[{i}, {j}]   {name}   {role}   {socket}".rstrip(),fields(info),link)
            end += width
    yield from _extra(raw,end)


def _flow(raw):
    n, = words(raw,0)
    if not n:
        require(len(raw) == 4, "Flow header")
        yield record(0,"FLOW",0,"Flow   0","count = 0")
        return
    require(n <= 50000, "Flow count")
    offsets = words(raw,4,n+1)
    start = 8+4*n
    require(start <= offsets[0] and offsets[-1] < len(raw) and len(raw)%4 == 0, "Flow header")
    names = [s.decode("utf-8") for s in raw[start:offsets[0]].split(b"\0") if s]
    yield record(0,"FLOW",0,f"Flow   {n}",fields(dict(count=n,names=names,offsets=offsets)))
    for i,(p,end) in enumerate(zip(offsets,offsets[1:]+(len(raw),))):
        require(p%4 == end%4 == 0 and p < end <= len(raw), "Flow block")
        args = unpack_from(f"<{(end-p)//4}i",raw,p)
        yield record(i,"FLOW",p,f"[{i}]   {args[0]}   ·   {end-p} B",fields(dict(args=args)))


# Physical width, string slots, TTB slots, and optional bytes after the table.
_TABLES = {
    "tsclist":(132,((0,64),(64,64)),(),1188),
    "globalvariable":(40,((0,32),),(),0),
    "scriptlist":(8,(),(),0),
    "stringlist":(32,((0,32),),(),0),
    "buff":(28,(),(),0),
    "caption":(144,((8,32),),(0,4),0),
    "charaparam":(248,((152,32),(184,32)),(),328),
    "eachcharaparam":(2368,(),(),0),
    "firstobjectrender":(8,(),(),0),
    "fieldmodelinfo":(116,(),(),0),
    "bgm":(108,((4,32),(36,32),(68,32)),(100,104),0),
    "cg":(108,((4,32),(36,32),(68,32)),(100,104),140),
    "chara":(208,((4,32),(36,32),(68,32)),(196,200,204),0),
    "movie":(132,((4,32),(36,32),(68,32),(100,32)),(),564),
    "dropitem":(24,(),(),0),
    "ninguattack":(28,(),(),0),
    "ninguinfo":(104,(),(),0),
    "ningumot":(44,((4,32),),(),0),
    "placementobject":(404,((4,32),),(),0),
    "tips":(64,((32,32),),(20,24,28),0),
    "posteffectset":(364,(),(),0),
    "sceneposteffectset":(364,(),(),0),
    "townadv":(184,((8,32),(48,32),(88,32),(128,32)),(),0),
    "worldmap":(48,((8,32),),(4,),1072),
    "common":(184,((0,64),(64,64),(148,32)),(180,),0),
    "missioninfo":(616,((12,16),(64,32),(96,32),(580,32)),(52,56),320784),
    "scenario":(184,((0,64),(64,64),(148,32)),(180,),0),
    "keyconfig":(80,(),(),0),
    "collision_cos00":(44,(),(),0),
    "collision_hair00":(44,(),(),0),
    "bustinfo":(1328,(),(),0),
    "chest_data":(4,(),(),0),
    "reijuboard":(65,(),(),0),
    "reijubonus":(162,((126,32),),(118,122),286),
    "reijuexp":(48,(),(),0),
    "reijutype":(74,((34,32),),(6,10,14,18),0),
    "rewardlist1":(72,(),(24,),136),
    "rewardlist2":(72,((40,32),),(24,),5184),
    "rewardlist3":(72,(),(24,),0),
    "outgameskilldata":(120,((40,32),),(12,16,32),0),
    "actionediterfile":(32,((0,32),),(),0),
    "demolist":(152,((0,32),),(),0),
}


def _fixed(raw, name, source):
    stem = PurePosixPath(name).stem
    folder = PurePosixPath(name).parent.name.lower()
    key = folder if folder in ("caption","firstobjectrender") else stem.lower()
    width,names,refs,tail = _TABLES[key]
    n, = words(raw,0)
    count, start = n, 4
    if key == "tips":
        off, = words(raw,4)
        require(off == 4, "Tips")
        start += off
    if key == "ningumot" and (n,len(raw)) == (13,488):
        # The retail table lists 13 but ends after motion 10.
        count = 11
        yield record("–","NinguMot",0,tr("11 записей из 13", "11 of 13 entries"),
                     fields(dict(declared=n,available=count)))
    end = start+count*width
    require(count <= 50000 and len(raw)-end in (0,tail), "BIN table extent")
    if not count:
        yield record(0,stem,0,f"{stem}   0","count = 0")
    for i in range(count):
        p = start+i*width
        buf = raw[p:p+width]
        values = dict(row=i,declared=n)
        role, ident, link = stem,i,None
        if key == "tsclist":
            link = _link(source,label(buf[64:128]))
        elif key in ("missioninfo","townadv"):
            role = "quest"
            ident, = words(buf,0)
            scene = label(buf[64:96]) if key=="missioninfo" else label(buf[8:40])
            if scene:
                link = _link(source,f"binary/Adv/tsc/{scene}.tsc")
        elif key in ("common","scenario","caption"):
            role = "dialogue"
            ident = words(buf,0)[0] if key=="caption" else label(buf[:64]) or i
        elif key == "outgameskilldata":
            role = "skill"
            ident, = words(buf,0)
        elif key == "reijuexp":
            values["factors"] = unpack_from("<10f",buf,8)
        elif key == "reijuboard":
            values["slots"] = unpack_from("<32h",buf)
        elif key in ("rewardlist1","rewardlist2","rewardlist3","worldmap","chara","bgm","cg","movie"):
            ident, = words(buf,0)
        elif key in ("charaparam","collision_cos00"):
            values["f32"] = unpack_from("<10f",buf,16) if key=="charaparam" else unpack_from("<8f",buf,12)
        yield _line(source,buf,p,ident,role,values,names,refs,link)
    yield from _extra(raw,end)


def _items(raw, source, shop):
    tables = (46,46,46,46,404) if shop else (78,88,74,58,58)
    offsets = (22,20,4,2,2)
    codes = (38,48,28,18,18)
    p = 0
    for group,width in enumerate(tables):
        n, = words(raw,p)
        p += 4
        require(n <= 50000 and p+width*n <= len(raw), "Shop or item table")
        for j in range(n):
            buf = raw[p:p+width]
            ident, = unpack_from("<H",buf)
            values = dict(group=group,row=j,id=ident)
            if not shop:
                names = ((codes[group],32),)
                refs = range(offsets[group],codes[group],4)
            elif group < 4:
                names,refs = ((10,32),),()
                values["buy"],values["sell"] = unpack_from("<ii",buf,2)
                values["flags"], = words(buf,42)
            else:
                names,refs = tuple((44+i*32,32) for i in range(10)),()
                values.update(type=unpack_from("<H",buf,2)[0],prices=words(buf,4,10),flags=words(buf,364,10))
            yield _line(source,buf,p,ident,"ShopItem" if shop else "item",values,names,refs)
            p += width
    require(len(raw)-p in ((0,31948) if shop else (0,)), "Item end")
    yield from _extra(raw,p)


def table_rows(raw, name, source):
    key = name.lower()
    if "mission/flow/" in key:
        yield from _flow(raw)
    elif "placement/path/" in key and not key.endswith("/chest_data.bin"):
        from donor_ninja_ui import placements
        yield from placements(raw,0)
    elif key.endswith(("connecter.bin","connecterdlc.bin","connecterlow.bin","minigamemodel.bin")):
        yield from _connections(raw,source,False)
    elif key.endswith(("/effectset.bin","/adveffectset.bin")):
        yield from _connections(raw,source,True)
    elif key.endswith(("/itemlist.bin","/shopitem.bin")):
        yield from _items(raw,source,key.endswith("/shopitem.bin"))
    elif key.endswith("/flaginfo.bin"):
        require(0 < len(raw) <= 16*50000 and len(raw)%16 == 0, "Flag extent")
        for p in range(0,len(raw),16):
            ident,a,b,c = words(raw,p,4)
            yield record(ident,"Flag",p,f"#{ident}   ·   {a}, {b}, {c}",fields(dict(id=ident,flags=(a,b,c))))
    elif key.startswith(("binary/ai/chara","binary/staffroll/","binary/physics/yure_","font/","ui/script/param/")):
        from donor_ninja_aux import auxiliary_rows
        yield from auxiliary_rows(raw,key)
    else:
        yield from _fixed(raw,name,source)

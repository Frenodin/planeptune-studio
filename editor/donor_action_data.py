"""Tamsoft FNM, CAT text, mission, equipment and script records."""
import csv
import io
import re
from struct import unpack_from

from action_u import directory, words
from donor_gbin import label, require
from donor_structured import fields, record
from editor_text import tr


def _link(source, path):
    options = source._structured_paths.get(path.lower(), [])
    if len(options) == 1:
        return options[0]
    matches = [n for n in options if n.endswith(".tmd0#0")]
    if len(matches) == 1:
        return matches[0]
    regular = [n for n in options if n.lower().endswith(("/data#0", "/5#0"))]
    if len(regular) == 1:
        return regular[0]


def filenames(raw, source):
    groups, version, width, slot = words(raw,0,4)
    require(0 < groups <= 64 and (version,width,slot) == (0,32,64), "FNM header")
    p = 16
    for _ in range(groups):
        name = label(raw[p:p+32])
        count, = words(raw,p+32)
        p += 36
        require(name and count <= 50000 and p+count*324 <= len(raw), "FNM group")
        for i in range(count):
            values = [label(raw[p+j:p+j+32]) for j in range(0,128,32)]
            path, alias, title = [label(raw[p+j:p+j+64]) for j in range(128,320,64)]
            number, = words(raw,p+320)
            ident = values[0] or str(i)
            details = fields(dict(index=i, keys=values, path=path, alias=alias, title=title, value=number))
            caption = "  ".join(v for v in (title, path, *values) if v) or f"{name} #{i}"
            yield record(ident, name, p, caption, details, _link(source,path))
            p += 324
    require(p == len(raw), "FNM end")


def dlc_info(raw):
    n, w, m, size = words(raw,0,4)
    require(w == 32 and size == 128 and m > 0 and 16+n*w+m*size == len(raw), "IFO header")
    ids = [label(raw[16+i*w:16+(i+1)*w]) for i in range(n)]
    for i in range(m):
        p = 16+n*w+i*size
        desc = label(raw[p:p+size])
        yield record(i, "DLC", p, desc or f"DLC #{i}", fields(dict(ids=ids, text=desc)))


def _names(raw):
    n, version, width, extra = words(raw,0,4)
    require(version == 0 and width == 32 and extra in (0,64)
            and 0 < n <= 65536 and 16+n*(width+extra) == len(raw), "CAT names")
    for i in range(n):
        p=16+i*width
        q=16+n*width+i*extra
        yield p,label(raw[p:p+width]),label(raw[q:q+extra])


def _directory_rows(raw, base, archive, source):
    """Names are parallel to the catalogue, followed by optional effect notes."""
    members=source._structured_paths[archive.lower()]
    names=list(_names(raw))
    require(len(members)==len(names)+1 and members[-1].endswith("/11#0"),"CAT name count")
    for i,(p,key,extra) in enumerate(names):
        link=members[i]
        section,index=link.rsplit("/",1)[1].split("#")
        kind={"data":"Model" if key.endswith("_MDL") else "Data","texture":"Texture",
              "2":"TMO0","3":"Camera","5":"Script","6":"Material","9":"Data"}.get(section,"TMD0")
        info=dict(index=i,key=key,section=section,slot=int(index),path=link,extra=extra)
        if extra:info["extraOffset"]=base+16+32*len(names)+64*i
        yield record(i,kind,base+p,key or extra or f"CAT #{i}",fields(info),link)


def _cat(source, key):
    if not hasattr(source,"_data_cats"):
        source._data_cats = {}
    if key not in source._data_cats:
        raw = source.read(key)
        parts = {(kind,i):raw[p:p+n] for kind,i,p,n in directory(io.BytesIO(raw),len(raw))}
        source._data_cats[key] = parts
    return source._data_cats[key]


def _roles(source, key):
    cache=getattr(source,"_cat_roles",None)
    if cache is None:cache=source._cat_roles={}
    if key not in cache:
        path=source.path(key)
        with path.open("rb") as f:
            members={(k,i):(p,n) for k,i,p,n in directory(f,path.stat().st_size)}
            start,size=members[11,0]
            require(size<=8<<20,"CAT name size")
            f.seek(start)
            names=list(_names(f.read(size)))
        require(len(names)+1==len(members),"CAT name count")
        cache[key]={j:title for (k,j),(_,title,_) in zip(members,names) if k==9}
    return cache[key]


def _pool(raw):
    count, = words(raw,0)
    require(0 < count <= 50000 and 4+8*count < len(raw), "Text directory")
    entries = [words(raw,4+8*i,2) for i in range(count)]
    require(entries[0][0] == 4+8*count, "Text pool")
    for i,(p,key) in enumerate(entries):
        end = entries[i+1][0] if i+1 < count else len(raw)
        require(p < end <= len(raw) and raw[end-1] == 0, "Text range")
        yield p,key,label(raw[p:end])


def _labels(source):
    if not hasattr(source,"_cat_labels"):
        path = "text/text.cat" if source.game == 8 else "bootstrap/text.cat"
        entries = _cat(source,path)
        lookup = {}
        for i,group in _roles(source,path).items():
            for p,key,name in _pool(entries[9,i]):
                if name:
                    lookup.setdefault(key,{}).setdefault(group, set()).add(name)
        source._cat_labels = lookup
    return source._cat_labels


def subtitles(raw, base):
    n, = words(raw,0)
    require(0 < n <= 50000, "Subtitle count")
    offsets = words(raw,4,2*n)+(len(raw),)
    require(offsets[0] == 4+8*n, "Subtitle table")
    for i in range(n):
        p,q,r = offsets[2*i:2*i+3]
        require(p < q < r <= len(raw) and raw[q-1] == raw[r-1] == 0, "Subtitle range")
        key = label(raw[p:q])
        yield record(key, "dialogue", base+p, label(raw[q:r]) or key, key)


def _csv(raw):
    for i, match in enumerate(re.finditer(rb"[^\r\n]+",raw),1):
        line = match[0].decode("cp932")
        cols, = csv.reader([line])
        yield i,match.start(),line,cols


def _script(raw, base, game, commands):
    text = raw.decode("cp932")
    left = text[:1]
    require(left in ("{","["), "Script delimiter")
    right = "}" if left == "{" else "]"
    parts = re.split("(?<="+re.escape(right)+r")(\s*)(?="+re.escape(left)+")", text.rstrip())
    p = base
    for i,line in enumerate(parts):
        length = len(line.encode("cp932"))
        if i%2 == 0:
            require(line.startswith(left) and line.endswith(right), "Script command")
            op, *args = line[1:-1].split("：")
            symbol = commands.get(op, op)
            kind, key = "OP", str(i//2)
            caption = (symbol+"  "+op if symbol != op else op)+"   "+"  ".join(args)
            if op == "台詞" and len(args) == 5:
                speaker, message, key = (args[1],args[2],args[3]) if game == 8 and left == "{" else args[:3]
                caption = f"{speaker}   {message}".strip()
                kind = "dialogue"
            details = fields(dict(op=op, symbol=symbol, args=args))
            yield record(key or i//2, kind, p, caption.strip() or line, details)
        p += length


def _numbers(data):
    require(len(data)%4 == 0, "Record width")
    return [f"{v:08X}" for v in words(data,0,len(data)//4)]


def _scenario(raw, base, game, kind):
    count, = words(raw,0)
    stride = {"FLAG":40, "EVENT":236, "QUEST":584 if game == 8 else 744, "QUEST_EV":232}[kind]
    require(0 < count <= 50000 and 4+count*stride == len(raw), "Scenario table")
    for p in range(4,len(raw),stride):
        row = raw[p:p+stride]
        key = label(row[4:36] if kind == "FLAG" else row[:20])
        values = dict(id=key)
        if kind == "FLAG":
            values["value"], = words(row,0)
            values["flags"], = words(row,36)
        elif kind == "EVENT":
            values["entries"] = [label(row[j:j+20]) for j in range(36,stride,20)]
        elif kind == "QUEST_EV":
            values["events"] = [label(row[j:j+20]) for j in range(32,stride,20)]
        elif game == 8:
            values.update(title=label(row[20:60]), group=label(row[68:100]),
                          name=label(row[252:316]), description=label(row[320:520]), order=label(row[520:]))
        else:
            values.update(title=label(row[20:60]), description=label(row[432:]))
        values["u32_hex"] = _numbers(row)
        text = "\n".join(filter(None, (values.get("name"), values.get("title"), values.get("description"), key)))
        yield record(key, "quest" if kind == "QUEST" else kind, base+p, text or kind, fields(values))


def _identifiers(values, lookup):
    names = []
    for value in values:
        for group, variants in lookup.get(value,{}).items():
            if len(variants) == 1:
                names.append(f"{group}  {value:08X}  {next(iter(variants))}")
    return list(dict.fromkeys(names))


def _players(raw, base, source, count, lookup):
    offsets = words(raw,16,count)+(len(raw),)
    require(16+4*count <= offsets[0], "Character offsets")
    for i,(p,end) in enumerate(zip(offsets,offsets[1:])):
        require(p < end <= len(raw), "Character extent")
        if source.game == 8:
            _, _, start, levels = words(raw,p,4)
            step, name_at = 20, 16
        else:
            _, start, levels, _, _ = words(raw,p,5)
            step, name_at = 16, 20
        require(0 < levels <= 1000 and name_at+4 <= start and p+start+levels*step <= end, "Levels")
        key, = words(raw,p+name_at)
        names = _identifiers([key],lookup)
        text = names[0] if names else f"CHARA_PARAM  #{i}"
        yield record(i, "player", base+p, text, fields(dict(index=i, levels=levels, header=_numbers(raw[p:p+start]),
                     extra=_numbers(raw[p+start+levels*step:end]))))
        for j in range(levels):
            off = p+start+j*step
            data = unpack_from("<"+str(step//2)+"H",raw,off)
            yield record(i, "Lv", base+off, f"{text}   [{j}]", fields(dict(index=j, u16=data, u32_hex=_numbers(raw[off:off+step]))))


def _parameters(raw, base, kind, slot, source):
    lookup = _labels(source)
    if kind == "GAMESTATUS":
        require(len(raw) in (688,708), "GAMESTATUS")
        for p in range(0,len(raw),4):
            value, = words(raw,p)
            number, = unpack_from("<f",raw,p)
            yield record(p, kind, base+p, f"+0x{p:03X}   {value}", f"0x{value:08X}\nfloat32   {number}")
        return
    n, start, x, y = words(raw,0,4)
    require(0 < n <= 50000 and (start,x,y) == (16,0,0), "Parameters")
    if kind == "CHARA_PARAM":
        yield from _players(raw,base,source,n,lookup)
        return
    if source.game == 8 and slot in (1,4) and kind == "EQUIP_PARAM":
        # The two original tables also carry rows beyond the base count.
        step = 16
    else:
        step = (len(raw)-start)//n
    require(0 < step <= 1024 and (len(raw)-start)%step == 0 and start+n*step <= len(raw), "Equipment")
    for i,p in enumerate(range(start,len(raw),step)):
        vals = words(raw,p,step//4)
        names = _identifiers(vals,lookup)
        title = names[0] if names else f"{kind}  #{i}"
        details = dict(index=i, declared=n, u32=vals, u32_hex=_numbers(raw[p:p+step]))
        yield record(vals[0], kind, base+p, title, "\n".join(names+[fields(details)]))


def action_rows(raw, base, name, source):
    if name.lower().endswith(".gxt"):
        require(len(raw)==16 and words(raw,0,4)==(16,1,16,0), "GXT empty bank")
        yield record(0, "GXT", base, "GXT   ·   0 B",
                     fields(dict(header=16, slot=0, offset=base+16, payload=0)))
        return
    if name.lower().endswith(".fnm"):
        yield from filenames(raw, source)
        return
    if name.lower().endswith(".ifo"):
        yield from dlc_info(raw)
        return
    path, slot = name.rsplit("#",1)
    group, kind = path.rsplit("/",1)
    slot = int(slot)
    from donor_cat_channels import lip, data_rows
    if kind in ("2","3","6") or lip(name):
        yield from data_rows(raw,base,name,source)
    elif kind == "11":
        yield from _directory_rows(raw,base,group,source)
    elif kind=="9" and re.fullmatch(r"adv/[^/]+/[^/]+\.cat",group):
        from donor_motion_portrait import cat_rows
        yield from cat_rows(raw,base,name)
    elif kind=="9" and group.startswith("sfx/"):
        from donor_cat_model import data_rows as effect
        yield from effect(raw,base,name,source)
    elif (kind == "data" and group in ("shader/initLoad.cat", "bootstrap/shader.cat") or
          kind == "9" and group in ("bootstrap/BsmnPxl.cat", "bootstrap/BsmnVtx.cat")):
        from donor_action_shader import data_rows as shader
        role = _roles(source, group)[slot] if kind == "9" else ""
        yield from shader(raw, base, role, name, source)
    elif (kind == "data" and group in ("steam/TouchUiRectData.cat", "touch/TouchUiRectData.cat") or
          kind == "9" and group in ("font/main_font.cat", "bootstrap/main_font.cat", "ui/shop/shop_ui.cat")):
        from donor_action_ui import data_rows as ui
        role = _roles(source, group)[slot] if kind == "9" else ""
        yield from ui(raw, base, role, name, source)
    elif kind == "5":
        table = "script/scenario/script_csv_table.cat"
        if group == table:
            for i,p,line,cols in _csv(raw):
                yield record(cols[0] or i, "CSV", base+p, line, fields(cols))
        else:
            entries = _cat(source, table)
            commands = {v[1]:v[0] for _,_,_,v in _csv(entries[5,0]) if len(v) == 2 and v[1]}
            yield from _script(raw,base,source.game,commands)
    elif group.lower() == "text/jimakudata.cat":
        yield from subtitles(raw,base)
    else:
        require(kind == "9", "CAT entry")
        role = _roles(source,group)[slot]
        from donor_action_parameters import supported, data_rows as parameters
        if role in ("ATTACK", "COMMON_ATK", "ANIME", "AI"):
            from donor_action_combat import data_rows as combat
            yield from combat(raw, base, role, name, source)
        elif supported(role,group):
            yield from parameters(raw, base, role, name, source)
        elif role in ("FLAG","EVENT","QUEST","QUEST_EV"):
            yield from _scenario(raw,base,source.game,role)
        elif group.lower() in ("text/text.cat","bootstrap/text.cat") or role.startswith("ADDTEXT"):
            for p,key,text in _pool(raw):
                yield record(key,role,base+p,text or f"{role}  #{key}", f"{role}\n0x{key:08X}")
        else:
            yield from _parameters(raw,base,role,slot,source)

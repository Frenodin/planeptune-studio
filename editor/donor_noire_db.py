"""Hyperdevotion Noire STSC version 14 databases A/B/C and DLC additions."""
from struct import unpack_from

from action_u import words
from donor_gbin import require
from donor_structured import fields, record


_WIDTH = {
    1:8, 2:64, 5:88, 6:136, 7:16, 9:20, 10:744, 11:6, 12:48, 13:8, 14:8,
    15:8, 16:8, 17:12, 18:16, 19:12, 20:36, 21:56, 22:20, 23:12, 24:76,
    25:16, 26:76, 27:12, 28:276, 70:48, 80:2420, 81:8, 90:876,
}
_POINTERS = {
    1:(0,), 2:(0,8,28), 5:(0,4), 6:(0,4,8,12,16), 7:(0,), 9:(0,4,8),
    10:(*range(0,36,4),*range(76,517,88)), 12:(0,4), 13:(0,), 14:(0,), 15:(0,),
    16:(0,), 17:(0,), 18:(0,), 19:(0,), 21:(0,4), 22:(0,4,8), 23:(0,), 24:(0,),
    25:(0,4), 26:(0,16,28,40,52,64), 27:(0,), 28:(0,*range(36,253,24)),
    90:tuple(k for j in range(31) for k in range(12+j*28,36+j*28,4)),
}
_ID16 = {
    2:4, 5:8, 6:22, 7:6, 9:14, 10:36, 11:2, 12:10, 13:6, 14:6, 15:6, 16:6, 17:8,
    19:6, 20:2, 21:14, 22:18, 23:8, 24:6, 25:10, 26:6, 27:6, 28:8, 90:0,
}
_KINDS = {1:"GSTR",2:"player",5:"Character",6:"item",10:"quest",12:"skill",22:"quest",
          25:"Scenario",28:"enemy",70:"Level",90:"Voice"}


def _links(source):
    if not hasattr(source,"_noire_links"):
        links = {}
        for _,name,*_ in source._structured_catalog:
            path = name.split("#")[0].lower()
            if path.endswith(".mdl"):
                links.setdefault(path.rsplit("/",1)[0],[]).append(name)
            elif "/main/" in path and path.endswith(".bin"):
                links.setdefault(path.rsplit("/",1)[1],[]).append(name)
        source._noire_links = {k:v[0] for k,v in links.items() if len(v)==1}
    return source._noire_links


def _directory(raw):
    p,previous = 14,0
    tables = []
    while p < len(raw) and raw[p] == 0x20:
        require(p+10 <= len(raw), "Database directory")
        key = raw[p+1]
        a,b = words(raw,p+2,2)
        require(key in _WIDTH and previous <= a <= b <= len(raw)
                and (b-a)%_WIDTH[key] == 0 and a%4 == 0, "Database extent")
        previous = b
        tables.append((key,a,b))
        p += 10
    start = tables[0][1] if tables else len(raw)
    require(p < start and raw[p] == 1 and (p+4)&~3 == start and not any(raw[p+1:start]), "Database header")
    return tables


def _level(buf):
    exp,remaining = words(buf,0,2)
    stats = unpack_from("<18H",buf,8)
    ident, = words(buf,44)
    char,level = divmod(ident,256)
    require(0 < level <= 99, "Level")
    return dict(character=char,level=level,exp=exp,nextExp=remaining,HP=stats[0],SP=stats[1],stats=stats[2:])


def database(raw, base, source):
    tables = _directory(raw)
    if not tables:
        yield record(0,"STSC",base+14,"STSC   0","tables = 0")
    for group,(key,a,b) in enumerate(tables):
        end = tables[group+1][1] if group+1 < len(tables) else len(raw)
        width = _WIDTH[key]
        kind = _KINDS.get(key,f"DB {key}")
        if a == b:
            yield record(key,"STSC",base+14+group*10,f"DB {key}   [{group}]   0","count = 0")
        pool = {}
        for i,p in enumerate(range(a,b,width)):
            buf = raw[p:p+width]
            ident = unpack_from("<H",buf,_ID16[key])[0] if key in _ID16 else i
            info = dict(table=key,group=group,row=i,width=width)
            labels = []
            for slot in _POINTERS.get(key,()):
                ptr, = words(buf,slot)
                require(b <= ptr < end and (ptr == b or raw[ptr-1] == 0), "Database string pointer")
                if ptr not in pool:
                    stop = raw.index(0,ptr,end)
                    pool[ptr] = (raw[ptr:stop].decode("cp932"),stop+1)
                text = pool[ptr][0]
                info[f"str[{slot}]@{ptr:X}"] = text
                labels.append(text)
            title = next((v for v in labels if v),f"{kind}   #{ident}")
            link = None
            if key == 5:
                link = _links(source).get(f"model/{labels[1].lower()}.pck")
                info.update(modelID=ident,model=labels[1])
            elif key == 20:
                info.update(factors=unpack_from("<5f",buf,8))
            elif key == 25:
                link = _links(source).get(labels[1].lower()+".bin")
            elif key == 70:
                info.update(_level(buf))
                require(info["level"] == i+1, "Level order")
                ident = info["character"]
                title = f"#{ident}   Lv. {i+1}   ·   HP {info['HP']}   SP {info['SP']}"
            elif key == 80:
                ident, = words(buf,0)
                title = f"DB 80   #{ident}"
            if key != 70:
                info["u16"] = unpack_from(f"<{width//2}H",buf)
            yield record(ident,kind,base+p,title,fields(info),link)
        cursor = b
        for ptr,(_,stop) in sorted(pool.items()):
            require(ptr == cursor, "Database string coverage")
            cursor = stop
        require(0 <= end-cursor <= 15 and not any(raw[cursor:end]), "Database end")

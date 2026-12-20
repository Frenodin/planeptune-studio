"""Ninja Wars font directories, staff roll, secondary motion and AI tables."""
from struct import unpack_from

from action_u import words
from donor_gbin import label, require
from donor_structured import fields, record
from donor_ninja_tables import _extra, _payload


def _font(raw):
    require(len(raw) >= 20, "Font header")
    n,version,x,y,size,mode = unpack_from("<6H",raw)
    pos = 12+32*n
    require(version == 0x8000 and 0 < n <= 50000 and pos+8 <= len(raw), "Font directory")
    for i in range(n):
        p = 12+32*i
        key,l,t,w,h,*tail = unpack_from("<IhhHH4fI",raw,p)
        symbol = key.to_bytes(4,"big").lstrip(b"\0").decode("utf-8")
        require(len(symbol) == 1, "Font code")
        code = f"U+{ord(symbol):04X}"
        values = dict(glyph=i,code=code,symbol=symbol,utf8=f"{key:X}",offset=(l,t),extent=(w,h),
                      uv=tail[:4],page=tail[4],cell=(x,y),size=size,mode=mode)
        yield record(code,"Glyph",p,f"{symbol}   {code}",fields(values))
    count,start = words(raw,pos,2)
    require(start == 8+28*count and pos+start <= len(raw), "Font icons")
    for j in range(count):
        p = pos+8+j*28
        key,type_id,page,*uv = unpack_from("<III4f",raw,p)
        yield record(key,"Icon",p,f"[{j}]   {key:08X}",fields(dict(key=key,type=type_id,page=page,uv=uv)))
    end = pos+start
    if count:
        offset,pages,length = words(raw,end,3)
        require(offset == 12+4*pages and 0 < pages <= 64 and end+length <= len(raw), "Font atlas")
        offsets = words(raw,end+12,pages)+(length-offset,)
        for i,(p,q) in enumerate(zip(offsets,offsets[1:])):
            p,q = p+end+offset,q+end+offset
            require(p+128 <= q <= end+length and raw[p:p+4] == b"DDS ", "Font DDS")
            h,w = words(raw,p+12,2)
            yield record(i,"DDS",p,f"DDS   {w} × {h}",fields(dict(index=i,start=p,bytes=q-p,width=w,height=h)))
        end += length
    yield from _extra(raw,end)


def _staffroll(raw):
    n, = words(raw,0)
    sizes = dict(enumerate(words(raw,4,12)))
    sizes.update({1001:8,1004:4})
    require(0 < n <= 50000 and sizes[0] == 56, "Staffroll header")
    p = 52
    for i in range(n):
        op, = words(raw,p)
        require(op in sizes, "Staffroll opcode")
        end = p+16+sizes[op]
        require(end <= len(raw) and end%4 == 0, "Staffroll extent")
        caption = f"OP {op}   [{i}]"
        values = dict(op=op,args=words(raw,p+4,(end-p)//4-1))
        if not op:
            name = label(raw[p+40:end])
            values["name"] = name
            caption = name or caption
        yield record(i,"OP",p,caption,fields(values))
        p = end
    require(p == len(raw), "Staffroll end")


def _ai(raw):
    require(len(raw) >= 1288 and len(raw)%4 == 0, "AI header")
    for i in range(40):
        p = i*32
        name = label(raw[p:p+32])
        yield record(i,"AI",p,name or f"AI [{i}]",fields(dict(slot=i,name=name)))
    p = 1280
    for width in (72,40):
        n, = words(raw,p)
        p += 4
        require(p+n*width <= len(raw), "AI names")
        for i in range(n):
            name = label(raw[p:p+32])
            if width == 72:
                target = label(raw[p+32:p+64])
                values = dict(source=name,target=target,params=words(raw,p+64,2))
                yield record(i,"AI LINK",p,f"{name} → {target}",fields(values))
            else:
                values = dict(name=name,params=words(raw,p+32,2))
                yield record(i,"AI VAR",p,name or f"[{i}]",fields(values))
            p += width
    count, = words(raw,p)
    require(0 < count <= 1024 and p+4+count*4 <= len(raw), "AI logic")
    # Keep the entire numeric logic stream. Its opcodes have variable widths.
    yield record(0,"AI",p,f"AI   ·   {count}",fields(dict(groups=count,values=words(raw,p+4,(len(raw)-p-4)//4))))


def _physics(raw):
    version,key,n,m,count,a,b = words(raw,0,7)
    require(version == 100 and 28+4*count <= a == 1884 and a+12*n == b
            and b+16*m == len(raw), "Yure header")
    sizes = words(raw,28,count)
    require(sum(sizes) == n, "Yure sizes")
    yield record(key,"Yure",0,f"Yure   {key:08X}",fields(dict(version=version,counts=sizes,
                 parameters=words(raw,28+count*4,(a-28)//4-count))))
    p = a
    for group,size in enumerate(sizes):
        for i in range(size):
            ident,x,y = words(raw,p,3)
            yield record(ident,"Yure",p,f"[{group}, {i}]   {ident:08X}",fields(dict(id=ident,group=group,args=(x,y))))
            p += 12
    for i in range(m):
        p = b+i*16
        values = unpack_from("<8h",raw,p)
        yield record(i,"Yure",p,f"[{i}]   {values}",fields(dict(args=values)))


def _params(raw):
    # Fixed parameter slots. The pair at 36 has three additional values.
    require(len(raw) == 204, "Action parameters")
    for p,end in ((0,12),(12,36),(36,72),*((i,i+24) for i in range(72,192,24)),(192,204)):
        key,n = words(raw,p,2)
        require(n in (1,2), "Action slot")
        values = _payload(raw[p:end])
        values.update(id=key,type=n,params=unpack_from(f"<{(end-p-8)//4}f",raw,p+8))
        yield record(key,"UI",p,f"{key:08X}   ·   {values['params']}",fields(values))


def auxiliary_rows(raw,key):
    if key.startswith("font/"):
        return _font(raw)
    if key.startswith("binary/staffroll/"):
        return _staffroll(raw)
    if key.startswith("binary/ai/chara"):
        return _ai(raw)
    if key.startswith("binary/physics/yure_"):
        return _physics(raw)
    if key == "ui/script/param/action.bin":
        return _params(raw)
    raise ValueError("BIN")

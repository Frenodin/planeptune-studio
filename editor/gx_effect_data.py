"""Read the public SiGfx effect interface. Leave the program payload in the archive."""
import struct
from donor_gbin import require
from editor_text import tr


EFFECT=0x318c2802


def record(kind,key,pos,title,*lines):
    return dict(kind=kind,key=str(key),offset=pos,text=title,fields="\n".join(lines)+f"\n0x{pos:X}")


def directory(stream,size):
    pos=0
    rows=[]

    def read(n):
        nonlocal pos
        require(0<=n<=min(size,1<<20)-pos,"SiGfx directory bounds")
        data=stream.read(n)
        require(len(data)==n,"SiGfx directory extent")
        pos+=n
        return data

    def ints(n):
        return struct.unpack(f"<{n}I",read(4*n))

    def name(empty=False):
        n,=ints(1)
        require((empty or n) and n<=256,"SiGfx name size")
        value=read(n).decode("ascii")
        require(value.isprintable(),"SiGfx name")
        return value

    def permutation(n):
        ids=ints(n)
        require(set(ids)==set(range(n)),"SiGfx order")

    require(read(32)==b"SiGfxShaderEffectPackage"+bytes(8),"SiGfx effect package")
    header=ints(18)
    require(header[:8]==(1,0,0,0,2,0,0,2) and header[8:10] in ((4,3),(5,4)) and
            header[10:13]==(5,0,0),"SiGfx format")
    title=name()
    passes,options=ints(2)
    require(1<=passes<=128 and options<=2048,"SiGfx interface")
    for index in range(passes):
        start=pos
        label=name()
        tag,count=ints(2)
        require(count==options,"SiGfx option count")
        mask=read(count)
        require(set(mask)<={0,1},"SiGfx option mask")
        rows.append(record("FX_PASS",f"P{index}",start,label,
                           f"{title}   ·   0x{tag:08X}",f"[{index}]   ·   "+" ".join(map(str,mask))))
    permutation(passes)
    for index in range(options):
        start=pos
        mode,=ints(1)
        label=name()
        tag,count,default,bits,*flags=ints(8)
        require(mode==0 and count<=2048 and len(rows)+count<=48000,"SiGfx option")
        rows.append(record("FX_OPTION",f"S{index}",start,label,
                           f"[{index}]   ·   0x{tag:08X}   ·   {count}",
                           "  ".join(map(str,(default,bits,*flags)))))
        for k in range(count):
            start=pos
            value=name(True)
            key,code=ints(2)
            rows.append(record("FX_VALUE",f"S{index}.{k}",start,
                               f"{label}   ·   {value or '#'+str(code)}",
                               f"[{index}.{k}]   ·   {code}   ·   0x{key:08X}"))
        permutation(count)
        permutation(count)
    permutation(options)
    require(pos<size,"SiGfx payload extent")
    info=record("SiGfx","H",0,title,"SiGfxShaderEffectPackage",
                f"{passes}   ·   {options}\n{pos} / {size} B",
                tr("Открытый каталог проходов и параметров","Public pass and option directory"))
    return [info,*rows]


def archive_rows(source,i,j,kind):
    arc,table=source.table(i)
    row=table[j]
    start,size,stored=row[:3]
    address,fmt=row[-2:]
    require(kind==stored and source.game in (12,21) and start>0 and size>0,"Gx archive entry")
    if kind=="raw" and fmt==EFFECT:
        with source.path(arc).open("rb") as stream:
            stream.seek(start)
            return directory(stream,size)
    from viir_samples import layout, data_rows
    view = layout(i, kind, address, fmt) if source.game == 21 else None
    if view:
        require(size <= 1 << 20, "VIIR sample table")
        return list(data_rows(source.read(i, j, kind), view))
    # Leave any other system entry unopened.
    require(source.game==21 and (kind,fmt) in (("olf",0x42ee97bd),("key",0x121783d5)),"Gx opaque type")
    return [record("GDAT",j,start,source.name(i,j),f"{arc}   ·   #{j}",
                   f"CSH   ·   {address:08X}   ·   {fmt:08X}",
                   f"0x{start:X}…0x{start+size-1:X}   ·   {size} B",
                   tr("Только запись каталога. Содержимое не читалось.",
                      "Directory entry only. Contents were not read."))]

"""Index named sounds inside DW_PACK, CL3 collections and PS3 global variables."""
from collections import defaultdict
from pathlib import Path
import re
import struct
from donor_streams import Entry,check

BASE = 0x20000000
STEP = 1024
AUDIO = (".acb",".hca",".adx",".wav",".ogg",".mp3",".at9")


def token(parent,member,*,arc=False,cpk=False):
    valid=(131072<=parent<196608 if cpk else 65536<parent<131072 if arc else 0<=parent<65536)
    check(valid and 0<=member<STEP,"Embedded media index")
    return BASE+parent*STEP+member


def child(archive,name,parent,member,filename,length,offset=0):
    path = filename.replace("\\","/").rsplit("/",1)[-1]
    check(path and path.isprintable() and path not in (".",".."),"Audio member name")
    title = f"{name}/{member:03}/{path}"
    pac=archive.lower().endswith(".pac")
    arc=65536<parent<131072 and archive.lower().startswith("dlc/") and pac
    cpk=(parent>=131072 and pac and archive.lower().startswith(("dlc/","dlc_en/","dlc_jp/","dlc_cn/"))
         and re.match(r"^dl[0-9]{2}\.cpk/",name,re.I))
    return Entry(archive,title,token(parent,member,arc=arc,cpk=cpk),length,None,offset,"embedded")


def pac_entries(source):
    """The original XWB list uses its historic six-field rows. These are additions."""
    from donor_streams import MOVIES
    if source.game==4:
        for path in sorted((source.root/"DeluxeSet"/"Soundtrack").rglob("*.mp3")):
            check(path.resolve().is_relative_to(source.root) and path.is_file(),"Soundtrack")
            yield Entry(path.relative_to(source.root).as_posix(),path.name,0,path.stat().st_size,path)
    grouped = defaultdict(list)
    for occurrences in source.entries.values():
        for r in occurrences:
            if not r.size:
                continue
            ext = Path(r.name).suffix.lower()
            if ext in MOVIES or ext in AUDIO:
                yield Entry(r.archive,r.name,r.index,r.size,None,r.offset,"pac")
            elif ext==".cl3":
                grouped[r.archive].append(r)
    for archive,records in grouped.items():
        digest = source.tables[archive]["headerAndTableSha256"]
        path = source.root/archive
        for start in range(0,len(records),128):
            batch = records[start:start+128]
            data = source.run("cl3-index",path,digest,",".join(str(r.index) for r in batch))
            pos = 0
            for record in batch:
                check(pos+4<=len(data),"CL3 batch")
                n, = struct.unpack_from("<I",data,pos)
                pos += 4
                check(144<=n<=len(data)-pos,"CL3 directory length")
                yield from header_rows(archive,record.name,record.index,data[pos:pos+n],record.size)
                pos += n
            check(pos==len(data),"CL3 batch size")


def header_rows(archive,name,parent,data,size):
    from donor_gbin import label
    check(len(data)>=144 and data[:4] in (b"CL3L",b"CL3B") and data[64:80]==b"FILE_COLLECTION\0","CL3")
    order = "<" if data[3]==ord("L") else ">"
    count,length,start = struct.unpack_from(order+"3I",data,96)
    check(0<count<=16384 and 144<=start<=4096 and 560*count<=length<=size-start
          and start+560*count<=len(data),"CL3 table")
    for k in range(count):
        off = start+k*560
        filename = label(data[off:off+512])
        if not filename.lower().endswith(AUDIO):
            continue
        p,n = struct.unpack_from(order+"II",data,off+516)
        check(p>=560*count and p+n<=length,"CL3 audio bounds")
        if n:
            yield child(archive,name,parent,k,filename,n,start+p)


def virtual_entries(source):
    from viir import payload
    for i,archive in source.archives.items():
        table = source.table(i)[1]
        with source.path(archive).open("rb") as stream:
            for j,(pos,length,kind,n,addr,fmt) in enumerate(table):
                if kind!="CL3":
                    continue
                row = pos,length,kind,addr,fmt
                data = payload(stream,row,4096)
                check(len(data)>=144 and data[:4] in (b"CL3L",b"CL3B"),"CL3 header")
                count,_,base = struct.unpack_from("<3I" if data[3]==76 else ">3I",data,96)
                check(0<count<=16384 and 144<=base<=4096,"CL3 extent")
                if base+count*560>len(data):
                    data = payload(stream,row,base+count*560)
                yield from header_rows(archive,source.label(i,j),j,data,n)


def variable_rows(archive,name,index,raw,scripts):
    """Only AHX values named in the typed STCM2 global section are playable."""
    from ahx_voice import END,SYNC
    from donor_stcm import Script
    number = 0
    for start,length in scripts:
        script = raw[start:start+length]
        if b"(c)CRI" not in script or not script.startswith(b"STCM2B"):
            continue
        obj = Script(script,"cp932")
        for p,q,typed in obj.global_ranges():
            if not typed or not script.startswith(b"\x80\x00\x00\x20\x11\x00\x00\x01",p+16):
                continue
            label = obj.symbol(p)
            check(label and script.startswith(SYNC,p+52),"STCM2 AHX")
            end = script.rfind(END,max(p+52,q-len(END)-3),q)
            check(end>=0 and not any(script[end+len(END):q]),"STCM2 AHX trailer")
            size = end+len(END)-p-16
            yield child(archive,name,index,number,label+".ahx",size,start+p+16)
            number += 1


def disc_children(game,archive,name,index,raw):
    from donor_cl3 import directory
    if game==14:
        if name.lower().endswith(".cl3"):
            parts = [(m.offset,m.length) for m in directory(raw,game)[0] if m.name.lower().endswith(".dat")]
        else:
            parts = [(0,len(raw))]
        yield from variable_rows(archive,name,index,raw,parts)
    else:
        for k,m in enumerate(directory(raw,game)[0]):
            if m.length and m.name.lower().endswith(AUDIO):
                yield child(archive,name,index,k,m.name,m.length,m.offset)


def disc_entries(source):
    for arc in source.archives:
        if source.game==14:
            if arc not in ("se","effect"):
                continue
        elif arc.lower() not in ("game","game2","system"):
            continue
        table = source.table(arc)
        paths = [p for p,v in table.items() if v[-1] and p.lower().endswith(".dat" if arc=="se" else ".cl3")]
        for p,raw in source.read_many(arc,paths):
            yield from disc_children(source.game,arc,p,table[p][0],raw)


def selected(source,archive,name,index):
    from donor_cl3 import directory
    limit=131072 if source.game==4 and archive.lower().startswith("dlc/") else 65536
    if source.game in (1,5) and archive in getattr(source,"cpk_members",{}):
        limit=196608
    check(BASE<=index<BASE+limit*STEP,"Embedded media ID")
    parent,sub = divmod(index-BASE,STEP)
    game = source.game
    if game<=5:
        stem = name.rsplit("/",2)[0]
        record = source.choose(stem,archive)
        check(record.index==parent and stem.lower().endswith(".cl3") and 0<record.size<=64<<20,"DW_PACK audio parent")
        data = source.read(record)
    elif game==12:
        i, = (i for i,path in source.archives.items() if path==archive)
        stem = source.label(i,parent)
        data = source.read(i,parent,"CL3")
    else:
        check(14<=game<=17 and archive in source.archives,"Audio archive")
        table = source.table(archive)
        stem, = (key for key,entry in table.items() if entry[0]==parent)
        check(stem.lower().endswith(".dat" if archive=="se" else ".cl3") and 0<table[stem][-1]<=64<<20,
              "CPK audio parent")
        data = source.read(archive,stem)
    if game==14:
        entry, = (r for r in disc_children(game,archive,stem,parent,data) if r.index==index)
    else:
        files,_ = directory(data,game)
        check(sub<len(files) and files[sub].name.lower().endswith(AUDIO),"CL3 member")
        m = files[sub]
        entry = child(archive,stem,parent,sub,m.name,m.length,m.offset)
    check(entry.name==name and 0<entry.size<=64<<20,"Embedded media identity")
    return data[entry.offset:entry.offset+entry.size]

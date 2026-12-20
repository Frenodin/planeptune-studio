"""Switch startup assets, version/config data and managed globalization tables."""
from pathlib import PurePosixPath
import re
from struct import iter_unpack,unpack_from
from xml.etree import ElementTree

from donor_gbin import require
from donor_structured import fields,record
from editor_text import tr


SERIALIZED = frozenset(("Data/Resources/unity default resources","Data/Resources/unity_builtin_extra",
                        "Data/globalgamemanagers","Data/level0"))


def raw_file(source,key):
    require(source.game==18 and key in source.files,"Startup source")
    _,size = source.files[key]
    require(0<size<=64<<20,"Startup file size")
    if source.loose:
        path = (source.path/key).resolve(strict=True)
        require(path.is_relative_to(source.path) and path.stat().st_size==size,"Startup file path")
        return path.read_bytes()
    with source.stream() as stream:
        return source.read(stream,source.files[key][0],size)


def _xml(raw):
    require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw and len(raw)<=8<<20,
            "Unity link XML")
    root = ElementTree.fromstring(raw)
    require(root.tag=="linker","Unity assembly linker")
    seq = 0
    def visit(node,parent=""):
        nonlocal seq
        require(seq<50000,"Unity link elements")
        title = node.get("fullname") or node.get("name") or node.get("signature") or node.tag
        data = dict(parent=parent,tag=node.tag,attributes=node.attrib,children=len(node))
        if (node.text or "").strip():
            data["text"] = node.text
        seq += 1
        yield record(seq,node.tag,0,title,fields(data))
        for sub in node:
            yield from visit(sub,title)
    yield from visit(root)


def _settings(data):
    require(len(data)==64 and data[:4]==b"UNX0" and unpack_from("<I",data,4)==(2,), "Unity NX settings")
    yield record(2,"UNX0",0,"UNX0   v2",tr("14 значений запуска в исходном порядке","14 startup values in serialized order"))
    # The NX build stores positional values without member names.
    for i,(value,) in enumerate(iter_unpack("<I",memoryview(data)[8:])):
        yield record(i,"UNX0",8+4*i,f"[{i}]   {value}",f"uint32   {value}   0x{value:08X}")


def _config(data):
    offset = 0
    for i,line in enumerate(data.splitlines(keepends=True)):
        if line.strip():
            key,sep,value = line.decode("utf-8-sig").strip().partition("=")
            require(sep and key,"Unity boot option")
            yield record(i,"Boot",offset,key,value)
        offset += len(line)


def _values(table,offset,data):
    for start in range(0,len(data),128):
        part = data[start:start+128]
        yield record(start,"Collation",offset+start,f"{table}   [{start} … {start+len(part)-1}]",
                     " ".join(map(str,part)))


def _tailoring(raw,offset):
    require(len(raw)>=11,"Collation tailoring")
    n, = unpack_from("<I",raw,1)
    first = 5+n*13
    require(first+6<=len(raw) and raw[first:first+2]==b"\xff\xff", "Collation tailoring directory")
    length, = unpack_from("<I",raw,first+2)
    require(first+6+2*length==len(raw),"Collation rules")
    for j in range(n):
        pos = 5+13*j
        lcid,start,count,french = unpack_from("<IIIB",raw,pos)
        require(french in (0,1) and start+count<=length,"Collation locale range")
        body = dict(lcid=lcid,start=start,length=count,frenchSort=bool(french))
        body["rules"] = unpack_from("<"+str(count)+"H",raw,first+6+2*start)
        yield record(lcid,"Locale",offset+pos,f"LCID {lcid}   0x{lcid:04X}",fields(body))


def collation(raw):
    require(len(raw)>=8,"Managed resources header")
    first,n = unpack_from("<II",raw)
    offset = first+4
    require(0<n<=128 and offset<=len(raw),"Managed resource directory")
    p = 8
    for _ in range(n):
        require(p+8<=first+4,"Managed resource name")
        size,count = unpack_from("<II",raw,p)
        require(0<count<=256 and p+8+count<=first+4 and 0<size<=len(raw)-offset,
                "Managed resource extent")
        name = raw[p+8:p+8+count].decode("utf8")
        p += 8+count
        part = memoryview(raw)[offset:offset+size]
        require(part[0]==3 and re.fullmatch(r"collation\.[a-zA-Z0-9]+\.bin",name),"Managed collation")
        yield record(name,"Resource",offset,name,f"v3   {size} B")
        code = name.split(".")[1]
        if code=="core":
            pointer = 1
            for table in ("ignorable","category","level1","level2","level3"):
                require(pointer+4<=size,"Collation table header")
                length, = unpack_from("<I",part,pointer)
                pointer += 4
                require(0<length<=size-pointer,"Collation table size")
                yield from _values(table,offset+pointer,part[pointer:pointer+length])
                pointer += length
            require(pointer==size,"Collation table extent")
        elif code=="tailoring":
            yield from _tailoring(part,offset)
        elif code=="cjkKOlv2":
            yield from _values(code,offset+1,part[1:])
        else:
            require(size>=5 and code.startswith("cjk"),"CJK collation table")
            length, = unpack_from("<I",part,1)
            require(5+2*length==size,"CJK collation size")
            for j,label in enumerate(("category","level1")):
                start = 5+length*j
                yield from _values(code+"."+label,offset+start,part[start:start+length])
        offset += size
    require(p==first+4 and offset==len(raw),"Managed resource end")


def _stream_rows(source,archive,key):
    from donor_unity_preview import _catalog
    from UnityPy.enums import TextureFormat
    owner = key.removesuffix(".resS")
    require(owner in source.files and owner.endswith(".assets"),"Unity stream asset")
    index = list(source.files).index(owner)
    catalog = _catalog(source,archive,owner+"#"+str(index),index)
    total = source.files[key][1]
    chunks = []
    for block in catalog.files:
        for obj in block.objects.values():
            if obj.type.name!="Texture2D":
                continue
            tex = obj.read()
            stream = tex.m_StreamData
            if stream and stream.path:
                require(stream.path==PurePosixPath(key).name and stream.size>0
                        and 0<=stream.offset<=total-stream.size,"Unity texture stream range")
                chunks.append((stream.offset,stream.size,obj,tex))
    require(chunks,"Unity stream references")
    end = 0
    for offset,size,obj,tex in sorted(chunks,key=lambda v:v[0]):
        require(end<=offset,"Unity stream overlap")
        label = f"{tex.m_Name}   {tex.m_Width} × {tex.m_Height}"
        info = dict(offset=offset,bytes=size,alignment=offset-end,levels=tex.m_MipCount,
                    format=TextureFormat(tex.m_TextureFormat).name,file=obj.assets_file.name)
        yield record(obj.path_id,"Texture2D",offset,label,fields(info),catalog.path(index,obj))
        end = offset+size
    yield record("resS","Stream",0,key,fields(dict(bytes=total,textures=len(chunks),padding=total-end)),
                 owner+"#"+str(index))


def rows(source,archive,key,index):
    from donor_unity_metadata import PATH,selected
    from donor_unity_preview import _catalog
    name = key+"#"+str(index)
    if key in SERIALIZED or key.endswith(".assets"):
        from donor_unity_resources import inventory
        catalog = _catalog(source,archive,name,index)
        yield from inventory(catalog,index)
        return
    require(source.game==18,"Unity startup source")
    if key==PATH:
        yield from selected(source,archive,name,index).summary(index)
    elif key=="Data/Managed/Resources/mscorlib.dll-resources.dat":
        yield from collation(raw_file(source,key))
    elif key=="Data/StreamingAssets/aa/AddressablesLink/link.xml":
        yield from _xml(raw_file(source,key))
    elif key=="Data/StreamingAssets/MASTER_VERSION":
        version = raw_file(source,key).decode("utf-8-sig")
        require(re.fullmatch(r"\d+\.\d+",version),"Master version")
        yield record(0,"Version",0,"MASTER_VERSION",version)
    elif key=="Data/rawsettings":
        yield from _settings(raw_file(source,key))
    elif key=="Data/boot.config":
        yield from _config(raw_file(source,key))
    elif key.endswith(".assets.resS"):
        yield from _stream_rows(source,archive,key)
    elif key=="Data/StreamingAssets/aa/catalog.json":
        from donor_unity_address import catalog_rows
        yield from catalog_rows(source,raw_file(source,key))
    else:
        raise ValueError("Unity startup file")

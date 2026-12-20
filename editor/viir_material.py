"""Match VIIR MDC slots to their own SSKK colour references and texture rows."""
from collections import defaultdict
import re
from struct import unpack_from
from viir import check
from viir_names import key,qualified,tex_paths


def descriptor(i,data,names):
    check(data[12:23]==b"SSKKArchive","SSKK")
    records = defaultdict(list)
    markers = list(re.finditer(rb"(?:material:|:Material:)([\w./: -]+)",data))
    for k,m in enumerate(markers):
        value = m[0]
        if m.start()>=4 and value.startswith(b"material:"):
            size, = unpack_from("<I",data,m.start()-4)
            if 0<size<=len(value):
                value = value[:size]
        raw = value.decode("ascii").rsplit(":",1)[-1]
        name = raw.rsplit("_mdl_",1)[-1]
        if name not in names:
            continue
        end = markers[k+1].start() if k+1 < len(markers) else len(data)
        records[name].extend(tex_paths(i,data[m.end():end]))
    return records


def bindings(data,defaults=None):
    check(len(data)>=48,"MDC header")
    size,count,params,length = unpack_from("<4I",data)
    check(0 < count <= 256 and 0 < size <= 32768 and 0 < length <= (4<<20)
          and 48+size+52*count+params+length == len(data), "MDC sections")
    names = data[48:48+size].rstrip(b"\0").decode("ascii").split("\0")
    check(len(names)==len(set(names))==count,"MDC labels")
    strings = data[-length:]
    result = {}
    for k,name in enumerate(names):
        start,_,_,_,shader,counts,offset,lengths = unpack_from("<8I",data,48+size+52*k)
        check(0 <= start < size and data.startswith(name.encode()+b"\0",48+start) and shader < length
              and name.isprintable() and len(name)<=128, "MDC slot")
        n = counts>>16
        check(strings.startswith(b"GxShader/",shader) and 1<=n<=256 and 12*n<=lengths
              and offset+28+lengths<=params,"MDC shader")
        block = 48+size+52*count+offset+28
        refs = []
        diffuse = None
        for field in range(n):
            typ,p,label,_ = unpack_from("<HHII",data,block+field*12)
            check(12*n<=p<lengths and label<length,"MDC parameter")
            if typ==15 and strings.startswith(b"gMaterialColor\0",label) and defaults is not None:
                check(p+16<=lengths,"MDC colour")
                rgba = unpack_from("<4f",data,block+p)
                check(all(0<=v<=256 for v in rgba),"MDC colour range")
                defaults[name] = tuple(min(255,round(v*255)) for v in rgba)
            if typ!=32:
                continue
            check(p+12<=lengths,"MDC sampler")
            ident, = unpack_from("<I",data,block+p)
            if ident==0xffffffff:
                continue
            check(ident<length and b"\0" in strings[ident:ident+256],"MDC texture")
            path = strings[ident:strings.index(0,ident)].decode("ascii")
            check(re.fullmatch(r"[\w/. -]+/[\w. -]+",path)
                  and not set(path.split("/")).intersection({"",".",".."}),"MDC path")
            if strings.startswith(b"gColorMapSampler\0",label):
                diffuse = path
            refs.append(path)
        result[name] = diffuse,refs
    return result


def locate(source,i,path,role):
    # Localized C003 and skill meshes can reference common player textures.
    owners = (i,55) if i in (53,63) and path.startswith("MODEL/CHARA/") else (i,)
    for owner in owners:
        j = source.find(owner,"tex",key(path))
        if j is not None:
            source.register(owner)
            return dict(path=source.name(owner,j),archive=source.archives[owner],
                        index=source.starts[owner]+j,role=role,game=21,original=path+".dds")
    return dict(path=path+".tex",role="missing",original=path+".dds")


def materials(source,i,j):
    _,(_,_,kind,address,_) = source.entry(i,j)
    suffix = "x" if kind=="mdlx" else ""
    table = source.find(i,"mdc"+suffix,address)
    check(table is not None, "MDC link")
    defaults = {}
    slots = bindings(source.read(i,table,"mdc"+suffix),defaults)
    extra = {}
    meta = source.find(i,"sskk"+suffix,address)
    if meta is None and not suffix:
        # A few MDLs share their exact material list and source with MDLX.
        other = source.find(i,"mdcx",address)
        if other is not None and bindings(source.read(i,other,"mdcx")).keys()==slots.keys():
            suffix = "x"
            meta = source.find(i,"sskkx",address)
    if meta is not None:
        extra = descriptor(i,source.read(i,meta,"sskk"+suffix),slots)
    result = []
    for name,(color,refs) in slots.items():
        paths = list(dict.fromkeys([qualified(i,p) for p in refs]+extra.get(name,[])))
        if color:
            color = qualified(i,color)
            if source.find(i,"tex",key(color)) is None:
                # The Windows weapon sampler sometimes spells Tex_c with
                # a capital T while SSKK and the CSH directory use tex_c.
                exact = [p for p in paths if p.casefold()==color.casefold()
                         and source.find(i,"tex",key(p)) is not None]
                if len(exact)==1:
                    paths = [p for p in paths if p!=color]
                    color = exact[0]
        else:
            candidates = [p for p in paths if p.lower().endswith("_c") and not p.lower().endswith("_e_c")]
            if len(candidates)==1:
                color = candidates[0]
        if color:
            paths = [color]+[p for p in paths if p!=color]
        refs = [locate(source,i,p,"colour" if p==color else "reference") for p in paths]
        if not color and name in defaults:
            refs.insert(0,dict(role="constant",path=f"gMaterialColor/{i:03}-{j}-{name}",rgba=defaults[name]))
        result.append((name,refs))
    return result


def colour(source,refs):
    if refs and refs[0]["role"]=="constant":
        from PIL import Image
        return Image.new("RGBA",(4,4),refs[0]["rgba"])
    if not refs or refs[0]["role"] != "colour":
        return None
    from viir_image import texture
    ref = refs[0]
    i = int(ref["path"].split("/",1)[0])
    j = ref["index"]-source.starts[i]
    return texture(source.read(i,j,"tex"))


def variant(source,i,refs,number):
    """Outfits can override only part of the default texture set."""
    if number in (0,1):
        return refs
    check(1<number<=999,"texture set")
    result = []
    for ref in refs:
        path = ref.get("original","").removesuffix(".dds")
        alt = path.replace("/TEXTURE/001/",f"/TEXTURE/{number:03}/")
        if alt!=path and source.find(i,"tex",key(alt)) is not None:
            result.append(locate(source,i,alt,ref["role"]))
        else:
            result.append(ref)
    return result

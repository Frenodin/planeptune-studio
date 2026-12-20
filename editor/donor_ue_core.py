"""Index and resolve individual UE4 exports without changing PAK row identity."""
from pathlib import PurePosixPath
import re
from struct import pack, unpack_from

from donor_gbin import require
from donor_ue_data import Package, Properties
from four_go import ARCHIVE

TEXTURES = {"Texture2D","TextureCube","LightMapTexture2D","ShadowMapTexture2D"}
MESHES = {"StaticMesh","SkeletalMesh"}
MATERIALS = {"Material","MaterialInstanceConstant"}
ANIMATIONS = {"AnimSequence","AnimMontage","Skeleton"}
DISPLAY = TEXTURES | MESHES | MATERIALS | ANIMATIONS | {"World"}


def leaf(text):
    return re.sub(r'[\x00-\x1f#\\/:*?"<>|]+', "_", text or "").strip(" .")[:144] or "_"


def virtual(index, number, obj):
    ext = (".png" if obj.kind in TEXTURES else ".mesh" if obj.kind in MESHES
           else ".mat" if obj.kind in MATERIALS else ".anim" if obj.kind in ANIMATIONS else ".asset")
    return f"ue4/{index}/{number}/{leaf(obj.name)}{ext}"


def _header_types(raw, size):
    """Classify cooked PAK exports from the directory alone, without loading bulk data.

    Named previews always use FourGO.read, which validates the full entry and hash.
    """
    require(raw[:8] == b"\xc1\x83\x2a\x9e\xfa\xff\xff\xff" and len(raw) >= 185, "UE4 header")
    version,_,custom = unpack_from("<3i",raw,12)
    require(version in (0,482,498,504,505) and 0 <= custom <= 16, "UE4 version")
    shift = custom*20
    require(shift+185 <= len(raw), "Custom versions")
    start, = unpack_from("<i",raw,shift+24)
    n,at,_,_,ne,exp,ni,imp,deps = unpack_from("<9i",raw,shift+41)
    stride = 68 if version == 482 else 72
    require(0 < n <= 65536 and 0 < ne <= 65536 and 0 <= ni <= 65536
            and 185+shift <= at <= imp and imp+ni*28 == exp and exp+ne*stride == deps
            and deps+ne*4 <= start <= size-4 and deps <= len(raw), "UE4 table extent")
    name_start = at
    names = []
    hashes = 4 if not version or version >= 504 else 0
    def fname(pos):
        nonlocal at
        k,number = unpack_from("<ii",raw,pos)
        require(0 <= k < n and number >= 0, "FName index")
        while len(names) <= k:
            length, = unpack_from("<i",raw,at)
            first = at+4
            stop = first+(length if length>0 else -2*length)
            at = stop+hashes
            require(0 < abs(length) <= 4097 and at <= imp, "FName table")
            names.append((first,stop,length<0))
        first,stop,wide = names[k]
        value = raw[first:stop].decode("utf-16-le" if wide else "utf-8")
        require(value.endswith("\0") and "\0" not in value[:-1], "FName")
        return value[:-1]+(f"_{number-1}" if number else "")
    classes = {0:"Class"}
    for i in range(ne):
        record = exp+i*stride
        cls, = unpack_from("<i",raw,record)
        if cls not in classes:
            require(-ni <= cls <= ne, "Class index")
            classes[cls] = fname(imp+28*(-1-cls)+20 if cls < 0 else exp+(cls-1)*stride+12)
        kind = classes[cls]
        if kind in DISPLAY:
            if kind == "World" and not unpack_from("<i",raw,shift+157)[0]:
                if not any(fname(imp+28*j+8) in MESHES for j in range(ni)):
                    kind = "WorldData"
            if kind == "AnimMontage" and raw.find(b"\x0f\0\0\0SequenceLength\0",name_start,imp)<0:
                kind = "AnimMontageData"
            yield kind,i+1,fname(record+12)


def kinds(source):
    """Yield (original row, UE class, one-based export number, object name)."""
    if hasattr(source,"_ue_kinds"):
        yield from source._ue_kinds
        return
    results = []
    with source.pak.open("rb") as stream:
        for path,(index,pos,size,digest) in source.rows.items():
            if not path.lower().endswith((".uasset",".umap")):
                continue
            require(185 <= size <= 576 << 20, "Package size")
            stream.seek(pos)
            header = stream.read(53+min(4096,size))
            require(header[:53] == pack("<QQQI20sBI",0,size,size,0,digest,0,0), "PAK directory")
            raw = header[53:]
            count, = unpack_from("<i",raw,20)
            require(0 <= count <= 16 and 77+20*count <= len(raw), "Package versions")
            stop, = unpack_from("<i",raw,73+20*count)
            require(185 <= stop <= min(size,32 << 20), "UE4 directory size")
            if stop > len(raw):
                raw += stream.read(stop-len(raw))
            for kind,number,name in _header_types(raw,size):
                value = index,kind,number,name
                results.append(value)
                yield value
    source._ue_kinds = results


def path_for(source, index):
    if not hasattr(source,"_ue_paths"):
        source._ue_paths = {i:path for path,(i,*_) in source.rows.items()}
    require(type(index) is int and index in source._ue_paths, "4GO index")
    return source._ue_paths[index]


def reference(source, value):
    """Resolve an object reference to a PAK key using its original case."""
    path = value.split(".",1)[0]
    if path.startswith("/Game/"):
        path = path[6:]
    elif path.startswith("/Engine/"):
        path = "Engine/Content/"+path[8:]
    else:
        return None
    if not hasattr(source,"_ue_filenames"):
        source._ue_filenames = {p.lower():p for p in source.rows}
    return source._ue_filenames.get(path.lower()+".uasset") or source._ue_filenames.get(path.lower()+".umap")


def native(pkg, obj):
    end = obj.offset+obj.size
    props,p = Properties(pkg).parse(obj.offset,end)
    require(p+4 <= end, "UE4 object GUID")
    guid, = unpack_from("<I",pkg.raw,p)
    p += 4+guid*16
    require(guid <= 1 and p <= end, "UE4 native data")
    return props,p


def read_package(source, path):
    return Package(source.read(path))


def select(source, archive, name, index, allowed=None):
    """Validate original and nested names against the selected PAK package."""
    path = path_for(source,index)
    original = path+"#"+str(index)
    require(archive == ARCHIVE and path.lower().endswith((".uasset",".umap"))
            and (name == original or name.startswith(f"ue4/{index}/")), "4GO selection")
    current = getattr(source,"_ue_selected",None)
    if current is None or current[0] != path:
        source._ue_selected = None
        current = path,read_package(source,path)
        source._ue_selected = current
    pkg = current[1]
    if name != original:
        number = int(name.split("/")[2])
        require(1 <= number <= len(pkg.exports), "UE4 export index")
        obj = pkg.entry(number)
        require(allowed is None or obj.kind in allowed, "UE4 export class")
        if name != virtual(index,number,obj):
            from donor_ue_world import choice
            choice(pkg,index,number,name)
        return pkg,obj,number
    if allowed is None:
        return pkg,None,0
    candidates = [(n,obj) for n,obj in enumerate(pkg.exports,1) if obj.kind in allowed]
    if len(candidates)>1:
        stem = PurePosixPath(path).stem.lower()
        candidates = [(n,obj) for n,obj in candidates if obj.name.lower() == stem]
    require(len(candidates)==1, "Select a UE4 export")
    number,obj = candidates[0]
    return pkg,obj,number


def entries(source, archive, name, index):
    pkg,obj,_ = select(source,archive,name,index)
    require(obj is None, "4GO catalog row")
    for number,entry in enumerate(pkg.exports,1):
        yield index,virtual(index,number,entry),archive,entry.size,entry.offset,0
    from donor_ue_world import choices
    for extra in choices(pkg,index).values():
        entry = pkg.entry(extra.number)
        yield index,extra.name,archive,entry.size,entry.offset,0

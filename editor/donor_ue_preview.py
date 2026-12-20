"""Read-only viewer of 4 Goddesses Online PAK and standalone UE4 exports."""
from collections import Counter
import json
import os
from pathlib import Path
import stat
import sys

from donor_gbin import require
from donor_structured import fields, record
from donor_ue_core import TEXTURES, entries as _pak_entries, kinds, leaf, select as _pak_select, virtual
from donor_ue_texture import Texture
from four_go import ARCHIVE, CONTENT


def _loose_package(source,archive,index):
    """Resolve the catalog identity before opening a file. Never use a virtual object path as a filename."""
    from donor_ue_data import Package
    require(type(index) is int and index >= len(source.rows) and archive.startswith(CONTENT)
            and archive.lower().endswith(".uasset") and not any(c in archive for c in "\0\t\r\n\\:#")
            and all(part not in ("",".","..") for part in archive.split("/")), "4GO external archive")
    if not hasattr(source,"_loose_data"):
        source._loose_data = {i:(name,size) for i,name,a,size,*_ in source.index() if a==name}
    require(index in source._loose_data,"4GO external index")
    key,size = source._loose_data[index]
    require(key==archive and 0 < size <= 32<<20, "4GO external identity")
    path = source.root/key
    require(path.resolve(strict=True)==path and path.is_relative_to(source.root/CONTENT),
            "4GO external path")
    with path.open("rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_size==size, "4GO external size")
        raw = stream.read(size+1)
        require(len(raw)==size, "4GO external length")
    pkg = Package(raw)
    for obj in pkg.exports:
        require(obj.kind and not obj.kind.startswith("#") and len(obj.kind)<=4096 and
                not any(c in obj.kind for c in "\r\n\t"), "4GO external class")
    return pkg


def select(source,archive,name,index,allowed=None):
    if archive==ARCHIVE:
        return _pak_select(source,archive,name,index,allowed)
    require(type(index) is int and index>=0, "4GO external index")
    root = name==archive
    parts = name.split("/")
    if not root:
        require(len(parts)==4 and parts[:2]==["ue4",str(index)] and 0<len(parts[2])<=5
                and parts[2].isascii() and parts[2].isdigit(), "4GO external export")
    # A --serve session keeps one immutable package for its #DATA and #LOCATE requests.
    cached = getattr(source,"_ue_external",None)
    if root or cached is None or cached[:2]!=(index,archive):
        source._ue_external = None
        cached = index,archive,_loose_package(source,archive,index)
        source._ue_external = cached
    pkg = cached[2]
    if root:
        if allowed is None:
            return pkg,None,0
        matches = [(i,obj) for i,obj in enumerate(pkg.exports,1) if obj.kind in allowed]
        require(len(matches)==1, "Select a UE4 export")
        number,obj = matches[0]
    else:
        number = int(parts[2])
        require(1<=number<=len(pkg.exports), "4GO external export index")
        obj = pkg.entry(number)
        require(name==virtual(index,number,obj) and (allowed is None or obj.kind in allowed),
                "4GO external object")
    return pkg,obj,number


def entries(source,archive,name,index):
    if archive==ARCHIVE:
        yield from _pak_entries(source,archive,name,index)
        return
    pkg,obj,_ = select(source,archive,name,index)
    require(obj is None, "4GO catalog row")
    for number,entry in enumerate(pkg.exports,1):
        yield index,virtual(index,number,entry),archive,entry.size,entry.offset,0


def image(source,archive,name,index,level=0,info=None,layer=0):
    pkg,obj,_ = select(source,archive,name,index,TEXTURES)
    return Texture(pkg,obj).decode(level,layer,info)


def data_rows(source,archive,name,index):
    from donor_ue_data import _data_rows, _properties, ue_rows
    if name.startswith(f"ue4/{index}/registry/"):
        from donor_ue_registry import selected
        yield from selected(source,archive,name,index).rows(name)
        return
    if name.partition("#")[0].endswith("/AssetRegistry.bin"):
        yield from ue_rows(source,archive,name,index)
        return
    pkg,obj,number = select(source,archive,name,index)
    if obj is None:
        yield from ue_rows(source,archive,name,index)
        return
    info = [f"Export #{number}   ·   {obj.size} B",pkg.path(number),"Class   "+pkg.path(obj.class_id)]
    info.extend(_properties(pkg,obj))
    yield record(number,obj.kind,obj.offset,obj.name,"\n".join(info),pkg.link(obj.class_id,source))
    for ident in obj.dependencies:
        entry = pkg.entry(ident)
        if entry:
            link = virtual(index,ident,entry) if ident>0 else pkg.link(ident,source)
            yield record(ident,entry.kind,entry.position,entry.name,pkg.path(ident),link)
    if obj.kind=="DataTable":
        yield from _data_rows(source,pkg,obj)
    if obj.kind in TEXTURES:
        texture = Texture(pkg,obj)
        for i,mip in enumerate(texture.levels):
            details = fields(dict(level=i,first=texture.first,faces=texture.faces,**vars(mip)))
            yield record(i,texture.codec,mip.offset,f"{mip.width} × {mip.height}",details)


def slots(source,archive,name,index):
    from donor_ue_model import slots as describe
    return describe(source,archive,name,index)


def embedded_model(source,archive,name,index,*,include_rig=False):
    from donor_ue_model import embedded_model as preview
    return preview(source,archive,name,index,include_rig=include_rig)


def _detail(source,archive,index,query):
    parts = query.split("\t")
    require(len(parts) in (2,3) and parts[1].startswith("ue4/"), "4GO request")
    op,name = parts[:2]
    args = source,archive,name,index
    if op=="#LOCATE":
        _,obj,_ = select(*args)
        require(obj is not None, "4GO object")
        return obj.kind
    if op=="#DATA":
        return list(data_rows(*args))
    if op=="#MODEL":
        return embedded_model(*args)
    if op=="#SLOTS":
        return slots(*args)
    if op=="#IMAGE" and len(parts)==3 and parts[2] in ("96","512"):
        from donor_image import thumbnail
        size = int(parts[2])
        pkg,obj,_ = select(*args,TEXTURES)
        texture = Texture(pkg,obj)
        return dict(png=thumbnail(texture.decode(texture.fit(size)),size))
    raise ValueError("4GO request")


def serve(source,archive,name,index,commands,output):
    if name.partition("#")[0].endswith("/AssetRegistry.bin"):
        from donor_ue_registry import selected
        selected(source,archive,name,index).serve(commands,output)
        return
    pkg,obj,_ = select(source,archive,name,index)
    require(obj is None, "4GO catalog row")
    from donor_ue_world import choices
    extras = choices(pkg,index)
    totals = Counter(o.kind for o in pkg.exports)
    totals.update(e.kind for e in extras.values())
    for kind,n in sorted(totals.items()):
        print("#TYPE",kind,n,sep="\t",file=output)
    print("#END",file=output,flush=True)
    for command in commands:
        try:
            if isinstance(command,bytes):
                command = command.decode("utf8")
            query = command.rstrip("\r\n")
            require(0 < len(query) <= 4096, "4GO request size")
            if query.startswith("#"):
                value = _detail(source,archive,index,query)
                print(json.dumps(value,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=output)
            else:
                require(query in totals, "4GO object type")
                for number,entry in enumerate(pkg.exports,1):
                    if entry.kind == query:
                        print(index,virtual(index,number,entry),archive,entry.size,entry.offset,0,sep="\t",file=output)
                for extra in extras.values():
                    if extra.kind == query:
                        entry = pkg.entry(extra.number)
                        print(index,extra.name,archive,entry.size,entry.offset,0,sep="\t",file=output)
        except Exception as error:
            print("#ERROR",leaf(str(error) or type(error).__name__),sep="\t",file=output)
        print("#END",file=output,flush=True)


if __name__=="__main__":
    from rebirth_build import open_donor
    argv = sys.argv[1:]
    interactive = "--serve" in argv
    if interactive:
        argv.remove("--serve")
    root,cli,game,archive,name,index = argv
    sys.stdout.reconfigure(encoding="utf-8",errors="strict")
    source = open_donor(dict(game=int(game),folder=root),Path(cli).parent)
    if interactive:
        serve(source,archive,name,int(index),sys.stdin.buffer,sys.stdout)
    elif name.partition("#")[0].endswith("/AssetRegistry.bin"):
        from donor_ue_registry import selected
        for row in selected(source,archive,name,int(index)).entries():
            print(*row,sep="\t")
    else:
        for row in entries(source,archive,name,int(index)):
            print(*row,sep="\t")

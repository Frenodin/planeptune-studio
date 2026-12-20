"""Read the actual CPK directory and route audio/video members by their table ID."""
from pathlib import Path
from donor_gbin import require
from donor_streams import cpk_directory,switch_cpk,AUDIO,MOVIES


def directory(source,archive,name,index):
    require(type(index) is int and index>=0 and name.partition("#")[0].lower().endswith(".cpk"),"CPK selection")
    if source.game in (6,7):
        tail = index-len(source.names)
        require(0<=tail<len(source.extra),"CPK ID")
        path,_,label=source.extra[tail]
        require(label==name and archive==path.relative_to(source.root).as_posix(),"CPK address")
        path=source.path(path)
    else:
        require(source.game in (18,19) and index<len(source.files),"CPK source")
        key=list(source.files)[index]
        require(name==key+"#"+str(index),"CPK path")
        if source.game==18:
            require(archive==("RomFS v0" if source.loose else "RomFS"),"CPK archive")
            pos,size=source.files[key]
            if not source.loose:
                return switch_cpk(source,pos,size,cpk_directory)
            path=(source.path/key).resolve(strict=True)
            require(path.is_relative_to(source.path) and path.stat().st_size==size,"CPK file")
        else:
            require(source.label(key)==archive,"CPK layer")
            path=source.files[key].resolve(strict=True)
            require(path.is_relative_to(source.root),"CPK root")
    with path.open("rb") as stream:
        def part(pos,size):
            stream.seek(pos)
            return stream.read(size)
        return list(cpk_directory(part,path.stat().st_size))


def rows(source,archive,name,index):
    for key,member,start,n,decoded in directory(source,archive,name,index):
        ext=Path(member).suffix.lower()
        playable=bool(n and n==decoded and ext in AUDIO|MOVIES.keys())
        yield dict(key=str(key),kind="CPK",text=member,offset=start,
                   fields=f"TOC #{key}   ·   {ext[1:].upper()}\n0x{start:X}   ·   {n} → {decoded} B",
                   track=key if playable else None)

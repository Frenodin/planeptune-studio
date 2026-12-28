"""Index local media without extracting a whole archive. No paths from the UI are opened."""
from pathlib import Path
import struct
import bisect
import re
import hashlib
import tempfile
from dataclasses import dataclass

MOVIES={".usm":b"CRID",".wmv":b"\x30\x26\xb2\x75",".movie":b"\x30\x26\xb2\x75",
        ".mp4":b"ftyp",".sfd":b"\0\0\1\xba",".pam":b"PAMF"}
AUDIO={".wav",".ogg",".mp3",".hca",".adx",".ahx",".acb"}
LIMIT=128<<20


def check(ok,message):
    if not ok:raise ValueError(message)


@dataclass
class Entry:
    archive:str
    name:str
    index:int
    size:int
    path:object
    offset:int=0
    method:str="file"

    def record(self):
        ext=Path(self.name).suffix.lower()
        tag=(self.archive+"/"+self.name).lower()
        # A battle or event folder also holds effects. Keep explicit sound
        # effects out of the voice filter even under those folders.
        if ext in MOVIES:
            kind="video"
        elif any(k in tag for k in ("bgm","jingle","ost/","soundtrack")):
            kind="music"
        elif ext==".acb" and (
                self.archive.lower().endswith(".pac") and
                (re.search(r"/model/chara2?/[^/]+/sound/",tag) or
                 ".cl3/" in tag and ("/event/script/" in tag or "/model/" in tag))
                or self.archive.lower().endswith(".dat") and
                (".cl3/" in tag or "/cl3/" in tag)):
            # A character's movement bank, or a scene effect such as
            # bird_voice.acb, is not evidence of spoken dialogue.
            kind="audio"
        elif (self.archive.lower()=="se" or any(k in tag for k in (
                "/se/","/event/effect/","/battle/parts/","/battle/trans","/event/sound/",
                "/event_sound_","/event_adv_sound_","/skill/","_se.acb"))):
            kind="audio"
        elif (any(k in tag for k in ("voice","chara","event","adv.","adven.","battle","radio","skit"))
                or re.search(r"/[ng]\d+(en)?\.(wwb|acb)",tag)):
            kind="voice"
        else:
            kind="audio"
        return [self.archive,self.index,self.size,self.name,kind]


def awb(f,size):
    head=f.read(16)
    check(head[:4]==b"AFS2","AWB")
    w,i=head[5:7]
    n,align=struct.unpack_from("<IH",head,8)
    check(0<n<65536 and w in (2,4,8) and i in (2,4) and align>0,"AFS2 header")
    info=f.read(n*i+(n+1)*w)
    check(len(info)==n*i+(n+1)*w,"AFS2 table")
    def at(pos,width):return int.from_bytes(info[pos:pos+width],"little")
    used=set()
    for j in range(n):
        code=at(j*i,i)
        start=(at(n*i+j*w,w)+align-1)//align*align
        end=at(n*i+(j+1)*w,w)
        check(code not in used and len(info)+16<=start<end<=size,"AFS2 offsets")
        used.add(code)
        yield code,start,end-start


def cpk_directory(read,size):
    from sound_banks import utf
    def chunk(pos,magic):
        check(0<=pos<=size-16,"CPK offset")
        header=read(pos,16)
        n=struct.unpack_from("<Q",header,8)[0]
        check(header[:4]==magic and 0<n<=min(24<<20,size-pos-16),"CPK header")
        return utf(read(pos+16,n))
    h,=chunk(0,b"CPK ")
    base=min(h["ContentOffset"],h["TocOffset"])
    for i,r in enumerate(chunk(h["TocOffset"],b"TOC ")):
        name="/".join(k for k in (r.get("DirName"),r["FileName"]) if k)
        start,n=base+r["FileOffset"],r["FileSize"]
        check(0<=start<=start+n<=size,"CPK entry")
        yield i,name,start,n,r["ExtractSize"]


def cpk(read,size):
    for i,name,start,n,decoded in cpk_directory(read,size):
        if n and n==decoded and Path(name).suffix.lower() in AUDIO|MOVIES.keys():
            yield i,name,start,n


def switch_cpk(s,lo,size,reader=cpk):
    """Read each physical block once from a forward-only stream."""
    with s.stream() as f:
        begin=-1
        cache=b""
        def part(off,n):
            nonlocal begin,cache
            pos=lo+off
            if not (begin<=pos and pos+n<=begin+len(cache)):
                check(pos>=begin,"CPK offset order")
                tail=cache[pos-begin:] if begin>=0 and pos<begin+len(cache) else b""
                begin=pos
                end=switch_end(s,pos+n)
                cache=tail+s.read(f,pos+len(tail),end-pos-len(tail))
            return cache[pos-begin:pos-begin+n]
        return list(reader(part,size))


def from_disc(s,k):
    for name,(i,_,pos,n,size) in s.table(k).items():
        if size and Path(name).suffix.lower() in AUDIO|MOVIES.keys():
            yield Entry(k,name,i,size,s.archives[k],pos,"file" if n==size else "disc")


def entries(s,root,g,only=None):
    if g==22:
        yield from s.media(only)
        return
    if g==20:
        from super_rpg import media
        yield from media(s,only)
        return
    if g in range(14,18):
        for k in s.archives:
            if k.lower() in ("movie","sound","game","game2","system") and (only is None or k==only):
                yield from from_disc(s,k)
        if g in (14,15,16) and only in (None,"ICON1.PAM"):
            path=(s.root/"ICON1.PAM").resolve()
            if path.is_file() and path.is_relative_to(s.root):
                yield Entry("ICON1.PAM","ICON1.PAM",0,path.stat().st_size,path)
        if only is None:
            from donor_embedded_media import disc_entries
            yield from disc_entries(s)
        return
    if g==18 and not s.loose:
        for k,(lo,size) in sorted(s.files.items(),key=lambda x:x[1][0]):
            if not k.lower().endswith(".cpk") or (only is not None and only!=k):continue
            rows=switch_cpk(s,lo,size)
            for i,name,offset,n in rows:yield Entry(k,name,i,n,None,lo+offset,"switch")
        if only is None:
            from donor_switch_media import entries as bundle_entries
            yield from bundle_entries(s)
        return
    if g==21:root=s.root
    search=root/"finalizedWin64" if g==21 else root
    for p in sorted(search.rglob("*"),key=lambda x:x.as_posix().lower()):
        ext=p.suffix.lower()
        if ext not in MOVIES.keys()|AUDIO|{".cpk",".pck",".awb",".wwb",".wsb",".xwb"} or not p.is_file():continue
        k=p.relative_to(root).as_posix()
        if only is not None and only!=k:continue
        check(p.resolve().is_relative_to(root),"Media path")
        size=p.stat().st_size
        if not size:continue
        if ext==".cpk" and g in (6,7,18,19):
            with p.open("rb") as f:
                def part(pos,n):
                    f.seek(pos)
                    return f.read(n)
                for i,name,offset,n in cpk(part,size):yield Entry(k,name,i,n,p,offset)
        elif ext in (".wwb",".xwb") or (ext==".wsb" and g in (8,9)):
            from donor_media import bank
            for i,(samples,fmt,pos,n,*_) in enumerate(bank(p)):
                rate=(fmt>>5)&0x3ffff
                if rate and n:yield Entry(k,f"{p.stem} #{i} · {samples/rate:.2f} s",i,n,p,pos,"xwb")
        elif ext==".pck" and g==11 and p.stem.lower() in ("bgm","voice","voicedlc","se","sedlc"):
            from noire import directory
            with p.open("rb") as f:
                for i,name,pos,n,z in directory(f,size):
                    if not z and n:yield Entry(k,p.stem+"/"+name,i,n,p,pos)
        elif ext==".awb":
            with p.open("rb") as f:
                for i,pos,n in awb(f,size):yield Entry(k,p.stem+" #"+str(i),i,n,p,pos)
        elif ext in AUDIO|MOVIES.keys():
            if ext==".acb" and p.with_suffix(".awb").exists():continue
            yield Entry(k,p.name,0,size,p)
    if g==21:
        from viir_media import entries as embedded
        yield from embedded(s,only)
    if g==12 and only is None:
        from donor_embedded_media import virtual_entries
        yield from virtual_entries(s)
    if g in (18,19) and only is None:
        from donor_switch_media import entries as bundle_entries
        yield from bundle_entries(s)
    if g in (6,7) and (only is None or only=="Unity"):
        for i,k in enumerate(sorted(s.ids)):
            if k.lower().endswith(".acb.bytes"):yield Entry("Unity",k,i,0,None,0,"unity")


def switch_end(s,pos):
    # Zstandard is forward-only. A compressed block is decoded as a unit.
    # Uncompressed spans can contain entire movies and permit exact boundaries.
    j=bisect.bisect_left(s.keys,pos)
    if s.keys[j]==pos or not s.blocks[j-1][2]:return pos
    return s.keys[j]


def blocks(s,r):
    if r.method in ("embedded","switch-acb"):
        if r.method=="embedded":from donor_embedded_media import selected
        else:from donor_switch_media import selected
        yield selected(s,r.archive,r.name,r.index)
    elif r.method in ("rpg","viir"):
        if r.method=="rpg":from super_rpg import audio
        else:from viir_media import audio
        yield audio(s,r)
    elif r.method=="xwb":
        from donor_media import xwb
        yield xwb(r.path,r.index)
    elif r.method=="unity":
        key=s.container_key(r.name)
        obj,=[v for k,v in s.open(r.name).container.items() if k==key and v.type.name=="TextAsset"]
        yield obj.deref().get_raw_data()
    elif r.method=="disc":
        check(r.size<=LIMIT,"Compressed entry >128 MiB")
        yield s.read(r.archive,r.name)
    else:
        with (s.stream() if r.method=="switch" else r.path.open("rb")) as f:
            if r.path is not None:f.seek(r.offset)
            j=0
            while j<r.size:
                count=min(8<<20,r.size-j)
                if r.path is None and j+count<r.size:
                    end=switch_end(s,r.offset+j+count)
                    count=min(end-r.offset-j,r.size-j)
                b=s.read(f,r.offset+j,count) if r.path is None else f.read(count)
                check(len(b)==count,"Media truncated")
                j+=count
                yield b


def movie(s,r,dest,label,ext):
    dest.mkdir(parents=True,exist_ok=True)
    check(16<=r.size<=4<<30,"Video size")
    suffix=".wmv" if ext==".movie" else ext
    digest=hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        path=Path(tmp)/"video"
        with path.open("wb") as f:
            for part in blocks(s,r):
                if not f.tell():
                    if ext==".usm" and part.startswith(b"KB2"):suffix=".bk2"
                    else:check(part[4:8]==b"ftyp" if ext==".mp4" else part.startswith(MOVIES[ext]),"Video header")
                f.write(part)
                digest.update(part)
        check(path.stat().st_size==r.size,"Video size")
        target=dest/(label+"-"+digest.hexdigest()[:16]+suffix)
        path.replace(target)
    return dict(path=str(target),size=r.size)


def transfer(root,cli,g,archive,name,index,dest,track):
    from rebirth_build import open_donor
    check(g in range(6,23),"Source")
    source=open_donor(dict(game=g,folder=root),cli.parent)
    if archive=="@banks":
        from donor_sound_names import labels
        rows=[r.record() for r in entries(source,root,g)]
        if g==22:return dict(clips=rows,labels={})
        return dict(clips=rows,labels=labels(source.root if g==21 else root,rows))
    return extract(source,root,g,archive,name,index,dest,track)


def extract(source,root,g,archive,name,index,dest,track):
    from donor_media import export
    from sound_banks import waves
    from donor_embedded_media import BASE
    ext=Path(name).suffix.lower()
    label=f"game{g}-"+re.sub("[^A-Za-z0-9_-]+","-",Path(name).stem)[-52:]+"-"+str(index)
    if (g==12 or 14<=g<=17) and index>=BASE:
        from donor_embedded_media import selected
        data=selected(source,archive,name,index)
    elif g in (18,19) and archive.endswith(".bundle"):
        from donor_switch_media import selected
        data=selected(source,archive,name,index)
    else:
        rows=entries(source,root,g,archive)
        try:r=next((x for x in rows if x.index==index and x.name==name),None)
        finally:rows.close()
        check(r is not None and index>=0,"Media ID")
        if ext in MOVIES:return movie(source,r,dest,label,ext)
        check(r.size<=LIMIT,"Audio >128 MiB")
        data=b"".join(blocks(source,r))
    if ext==".acb" or g in (6,7) and archive=="Unity":
        items=waves(data)
        check(items,"ACB")
        if track<0:return dict(waves={str(k):v[0] for k,v in items.items()})
        data=items[track][1]
        label+="-"+str(track)
    elif ext==".ahx":
        from editor import atomic
        check(data.startswith(b"\x80\x00") and b"(c)CRI" in data[:128],"AHX")
        dest.mkdir(parents=True,exist_ok=True)
        target=dest/(label+"-"+hashlib.sha256(data).hexdigest()[:16]+ext)
        atomic(target,data)
        return dict(path=str(target),size=len(data))
    return export(data,dest,label)

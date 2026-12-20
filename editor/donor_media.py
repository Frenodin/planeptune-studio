"""Import one local XACT, CRI or movie asset, keeping the source installation read-only."""
import contextlib
import hashlib
import json
from pathlib import Path
import re
from struct import unpack_from as read, pack
import sys
import tempfile
import wave

from studio_media import ffmpeg


def bank(path):
    with path.open("rb") as f:
        base=0
        extent=path.stat().st_size
        if path.suffix.lower()==".wsb":
            # Action Unleashed and MegaTagmension normally pair each cue
            # table with a separate WWB. System effects are stored directly
            # after the SDBK in a second, explicitly bounded WSB segment.
            wrapper=f.read(20)
            if len(wrapper)!=20 or wrapper[16:]!=b"SDBK":
                raise ValueError("WSB header")
            start,length,base,n=read("<4I",wrapper)
            if start!=16 or not 138<=length<=extent-start:
                raise ValueError("WSB cue extent")
            if not base and not n:
                return
            if base!=(start+length+15)&~15 or n<148 or base+n!=extent:
                raise ValueError("WSB bank extent")
            extent=n
            f.seek(base)
        h=f.read(148)
        if len(h)!=148 or h[:4]!=b"WBND" or read("<3I",h,8)!=(44,52,96) or read("<I",h,124)[0]!=24:
            raise ValueError("XWB header")
        pos,length,seek,seeklen,_,_,start,size,flags,count=read("<10I",h,20)
        if (not 0<count<=100000 or flags&0x20000 or length!=count*24 or pos<148 or pos+length>start
                or start+size>extent or seeklen and (seek<148 or seek+seeklen>extent)):
            raise ValueError("XWB size")
        f.seek(base+pos)
        table=f.read(length)
        if len(table)!=length:raise ValueError("XWB table")
        for i in range(count):
            duration,fmt,off,n,_,_=read("<6I",table,24*i)
            if off+n>size:raise ValueError("XWB offset")
            yield duration>>4,fmt,base+start+off,n,base+seek,seeklen,count


def xwb(path,i,record=None):
    samples,fmt,pos,n,seek,seeklen,count=record if record is not None else next(row for j,row in enumerate(bank(path)) if j==i)
    codec,ch,rate,align,bits=fmt&3,(fmt>>2)&7,(fmt>>5)&0x3ffff,(fmt>>23)&255,fmt>>31
    if not 0<n<=128*1024**2 or ch not in (1,2) or not 8000<=rate<=96000 or samples>rate*1800:raise ValueError("XWB track")
    buf=b"WAVE"
    def chunk(key,data):
        return key+pack("<I",len(data))+data+bytes(len(data)%2)
    with path.open("rb") as f:
        if codec==2:
            block=(align+22)*ch
            per=2*(align+16)
            extra=pack("<HH14h",per,7,256,0,512,-256,0,0,192,64,240,0,460,-208,392,-232)
            header=pack("<HHIIHHH",2,ch,rate,block*rate//per,block,4,len(extra))+extra
        elif codec==0:
            header=pack("<HHIIHH",1,ch,rate,rate*align,align,8*(bits+1))
        elif codec==3:
            # Microsoft DirectXTK WaveBankReader, WAVEBANKMINIWAVEFORMAT.
            block=(929,1487,1280,2230,8917,8192,4459,5945,2304,1536,1485,1008,2731,4096,6827,5462,1280)[align&31]
            avg=(12000,24000,4000,6000,8000,20000,2500)[align>>5]
            header=pack("<HHIIHHH",0x161+bits,ch,rate,avg,block,16,0)
            f.seek(seek+4*i)
            p=4*count+read("<I",f.read(4))[0]
            if p+4>seeklen:raise ValueError("XWB seek")
            f.seek(seek+p)
            span=read("<I",f.read(4))[0]*4
            if span>4*1024**2 or p+4+span>seeklen:raise ValueError("XWB packets")
            buf=b"XWMA"+chunk(b"fmt ",header)+chunk(b"dpds",f.read(span))
        else:raise ValueError("XMA")
        if codec!=3:buf+=chunk(b"fmt ",header)+chunk(b"fact",pack("<I",samples))
        f.seek(pos)
        buf+=chunk(b"data",f.read(n))
    return b"RIFF"+pack("<I",len(buf))+buf


def banks(root,game):
    directory=("CONTENTS/SOUND" if game==4 else "data/SND" if game==5 else "data")
    for path in sorted((root/directory).glob("*.xwb")):
        if not path.resolve().is_relative_to(root):raise ValueError("XWB path")
        yield path.relative_to(root).as_posix(),path


def tracks(root,game):
    for key,path in banks(root,game):
        for i,(samples,fmt,pos,n,*_) in enumerate(bank(path)):
            rate=(fmt>>5)&0x3ffff
            if not rate or not n:continue
            yield [key,i,n,round(samples/rate,2),(fmt>>2)&7,rate]


def adx_input(data):
    """Keep the declared ADX samples and omit a standalone CRI end record.

    The stereo streams in a few ACBs have a single 18-byte end marker after
    the last pair of blocks. Demuxers otherwise treat that marker as a
    truncated stereo frame. Never strip bytes from a partial data block.
    """
    if len(data)<24 or data[:2]!=b"\x80\x00":
        return data,[]
    h,codec,block,bits,ch,rate,count=read(">H4BII",data,2)
    if not ((codec,block,bits)==(3,18,4) and ch in (1,2) and 8000<=rate<=96000
            and count and h>=20 and data[h-2:h+4]==b"(c)CRI"):
        return data,[]
    end=h+4+((count+31)//32)*block*ch
    if len(data)==end+18 and data[end:]==b"\x80\x01\x00\x0e"+bytes(14):
        data=data[:end]
    return data,["-af",f"atrim=end_sample={count}"] if len(data)==end and count%32 else []


def export(data,dir,label,video=False):
    dir.mkdir(parents=True,exist_ok=True)
    tag=hashlib.sha256(data).hexdigest()[:16]
    base=re.sub("[^A-Za-z0-9_-]+","-",label)[-90:]+"-"+tag
    if video:
        ext=next((v for k,v in ((b"CRID",".usm"),(b"KB2",".bk2"),(b"BIK",".bik"),
            (b"\x30\x26\xb2\x75",".wmv"),(b"PAMF",".pam")) if data.startswith(k)),None)
        if data[4:8]==b"ftyp":ext=".mp4"
        if not ext:raise ValueError("Video · "+data[:8].hex())
    else:ext=".wav"
    dest=dir/(base+ext)
    with tempfile.TemporaryDirectory(dir=dir) as tmp:
        path=Path(tmp)/("import"+ext)
        if video:
            path.write_bytes(data)
        else:
            kind="hca" if data.startswith(b"HCA") else "xwma" if data[8:12]==b"XWMA" else (
                "wav" if data.startswith(b"RIFF") else "ogg" if data.startswith(b"OggS") else "mp3" if data.startswith((b"ID3",b"\xff\xfb",b"\xff\xf3")) else "adx")
            payload,filters=adx_input(data) if kind=="adx" else (data,[])
            ffmpeg(["-f",kind,"-i","pipe:0","-map","0:a:0",*filters,"-c:a","pcm_s16le","-ar","48000",str(path)],payload)
            with wave.open(str(path),"rb") as w:
                if not w.getnframes() or w.getsampwidth()!=2:raise ValueError("PCM")
        path.replace(dest)
    if not video and data.startswith(b"HCA"):
        from editor import atomic
        archive=dest.with_suffix(".hca")
        if not archive.is_file() or archive.read_bytes()!=data:atomic(archive,data)
    return dict(path=str(dest),size=dest.stat().st_size)


def original(root,cli,game,archive,name,index,dest,track):
    from rebirth import Install,APP_IDS
    root=root.resolve(strict=True)
    if game>5:
        from donor_streams import transfer as other
        return other(root,cli,game,archive,name,index,dest,track)
    if not 1<=game<=5 or (root/"Steam_appid.txt").read_text(encoding="utf-8-sig").strip()!=APP_IDS[game-1]:
        raise ValueError("AppID")
    if archive=="@banks":
        from donor_embedded_media import pac_entries
        from donor_sound_names import inferred_roles,labels
        rows=list(tracks(root,game))
        titles=labels(root,rows)
        return dict(clips=rows,labels=titles,inferredRoles=inferred_roles(game,rows,titles),
                    extra=[r.record() for r in pac_entries(Install(cli,root))])
    label=APP_IDS[game-1]+"-"+Path(name).stem+"-"+str(index)
    if archive.lower().endswith(".xwb"):
        raw=xwb(dict(banks(root,game))[archive],index)
        label=APP_IDS[game-1]+"-"+Path(archive).stem+"-"+str(index)
    elif game==4 and archive.lower().endswith(".mp3"):
        folder=(root/"DeluxeSet"/"Soundtrack").resolve(strict=True)
        path=(root/archive).resolve(strict=True)
        if not (folder.is_relative_to(root) and path.is_relative_to(folder) and path.name==name and index==0
                and path.relative_to(root).as_posix()==archive and 0<path.stat().st_size<=128<<20):
            raise ValueError("Soundtrack ID")
        raw=path.read_bytes()
    else:
        from donor_embedded_media import BASE,selected
        source=Install(cli,root)
        if index>=BASE:
            raw=selected(source,archive,name,index)
        else:
            row=source.choose(name,archive)
            if row.index!=index or row.size>512*1024**2:raise ValueError("ID / 512 MB")
            if row.name.lower().endswith(".usm"):
                from donor_movie import pac_movie
                return pac_movie(source,row,dest,label)
            raw=source.read(row)
        ext=Path(name).suffix.lower()
        if ext==".acb":
            from sound_banks import waves
            items=waves(raw)
            if track<0:return dict(waves={str(k):v[0] for k,v in items.items()})
            raw=items[track][1]
            label+="-"+str(track)
        elif ext in (".usm",".mp4",".wmv",".bik",".bk2"):
            return export(raw,dest,label,True)
        elif ext==".at9":
            # Re;Birth3 DLC jingles are ATRAC9 in a RIFF/WAVE container.
            if not (raw[:4]==b"RIFF" and raw[8:16]==b"WAVEfmt " and raw[20:22]==b"\xfe\xff"
                    and raw[44:60]==bytes.fromhex("d242e147ba368d4d88fc61654f8c836c")):
                raise ValueError("ATRAC9")
        elif ext not in (".hca",".adx",".wav",".ogg",".mp3"):raise ValueError(ext)
    return export(raw,dest,label)


def transfer(root,cli,game,archive,name,index,dest,track):
    from donor_movie import prepare
    if track!=-1 and Path(name).suffix.lower() in (".usm",".mp4",".pam",".movie",".wmv",".sfd",".bik",".bk2"):
        with tempfile.TemporaryDirectory() as tmp:
            data=original(root,cli,game,archive,name,index,Path(tmp),-1)
            return prepare(root,Path(data["path"]),dest,track)
    return original(root,cli,game,archive,name,index,dest,track)


@contextlib.contextmanager
def bink_source(path):
    """Keep the original file mapped for the decoder's lifetime on Unicode paths."""
    import ctypes as c
    import mmap
    text=str(path)
    if text.isascii() and len(text)<240:
        yield c.cast(c.c_char_p(text.encode("ascii")),c.c_void_p),0
        return
    # BinkOpen takes a narrow filename or an address with BINKFROMMEMORY.
    # A private mapping keeps the input read-only without a second file on disk.
    with path.open("rb") as file, mmap.mmap(file.fileno(),0,access=mmap.ACCESS_COPY) as mapping:
        address=c.addressof(c.c_ubyte.from_buffer(mapping))
        yield c.c_void_p(address),0x04000000


def bink_movie(root,path,movie,cancel=None,*,audio=0):
    """Use only verified local 64-bit decoders. Never ship one with Studio."""
    import ctypes as c
    from studio_media import media_tool
    tool=media_tool("ffmpeg")
    base=root.resolve()
    for relative,size,digest in (
        ("bink2w64.dll",380416,"212a526a1661bf32070ec55ac71978539d801686f13cf0645872df85fdf22992"),
        ("resource/bin/bink2w64.dll",380928,"fbd773f56df3c6b9b7eb725a033c071c4c39fc38694fcb7580599e3eac9b7c32"),
    ):
        library=(base/relative).resolve()
        if (library.is_relative_to(base) and library.is_file() and library.stat().st_size==size
                and hashlib.sha256(library.read_bytes()).hexdigest()==digest):
            break
    else:
        raise ValueError("Bink 2 · bink2w64.dll 2.7f / 2.7i")
    with path.open("rb") as f:
        signature,size,count,_,_,width,height,num,den=read("<4s8I",f.read(36))
    if (signature!=b"KB2j" or size+8!=path.stat().st_size or not 1<=count<=100000 or
            not 0<width<=4096 or not 0<height<=2160 or not den or not 1<=num/den<=120):
        raise ValueError("Bink 2 header")
    api=c.WinDLL(str(library),winmode=0x800)
    handle=c.c_void_p
    u=c.c_uint32
    api.BinkOpen.argtypes=[handle,u]
    api.BinkOpen.restype=handle
    for func in (api.BinkDoFrame,api.BinkNextFrame,api.BinkClose):
        func.argtypes=[handle]
        func.restype=None
    api.BinkCopyToBuffer.argtypes=[handle,handle,c.c_int32,u,u,u,u]
    api.BinkCopyToBuffer.restype=None
    with bink_source(path) as source:
        return decode_frames(api,source,path,movie,cancel,tool,width,height,num,den,count,audio)


def decode_frames(api,source,path,movie,cancel,tool,width,height,num,den,count,audio):
    import ctypes as c
    import subprocess
    import time
    u=c.c_uint32
    decoder=api.BinkOpen(*source)
    if not decoder:raise ValueError("BinkOpen")
    try:
        if list((u*3).from_address(decoder))!=[width,height,count]:raise ValueError("Bink dimensions")
        frame=c.create_string_buffer(width*height*4)
        args=[tool,"-nostdin","-y","-hide_banner","-loglevel","error","-f","rawvideo",
              "-pix_fmt","bgr0","-s",f"{width}x{height}","-r",f"{num}/{den}","-i","pipe:0",
              "-protocol_whitelist","file","-f","bink","-i",str(path),"-map","0:v:0",
              *(["-map",f"1:a:{audio}"] if audio>=0 else []),
              *video_options(movie)]
        with tempfile.TemporaryFile() as errors,subprocess.Popen(args,stdin=subprocess.PIPE,
                stderr=errors,stdout=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                deadline=time.monotonic()+120
                for index in range(count):
                    if cancel is not None and cancel.is_set():raise InterruptedError("Preview cancelled")
                    if time.monotonic()>deadline:raise TimeoutError("Bink 2")
                    api.BinkDoFrame(decoder)
                    api.BinkCopyToBuffer(decoder,frame,width*4,height,0,0,3)
                    proc.stdin.write(frame)
                    if index+1<count:api.BinkNextFrame(decoder)
                proc.stdin.close()
                if proc.wait(timeout=15):raise BrokenPipeError()
            except BrokenPipeError:
                errors.seek(0)
                raise ValueError(errors.read(360).decode("utf8","replace") or "Bink 2")
            finally:
                if proc.poll() is None:proc.kill()
    finally:
        api.BinkClose(decoder)
    return count*den/num


def video_options(movie):
    return ["-vf","scale='min(iw,960)':-2","-c:v","libx264","-threads","4",
            "-preset","ultrafast","-crf","20","-pix_fmt","yuv420p",
            "-c:a","aac","-b:a","160k","-movflags","+faststart",str(movie)]


def preview(root,cli,game,archive,name,index,dest,track,cancel=None):
    """Prepare a single playable file. The caller owns dest for the player's lifetime."""
    result=original(root,cli,game,archive,name,index,dest,track)
    if cancel is not None and cancel.is_set():raise InterruptedError("Preview cancelled")
    if "waves" in result:
        if not result["waves"]:raise ValueError("ACB · 0")
        return result
    path=Path(result["path"])
    ext=path.suffix.lower()
    if ext==".ahx":
        audio=dest/"preview.wav"
        with path.open("rb") as f:variant=f.read(5)[4:]
        if variant==b"\x11":
            from ahx_voice import decode
            decode(path,audio,cancel)
        else:
            ffmpeg(["-protocol_whitelist","file","-i",str(path),"-map","0:a:0","-c:a","pcm_s16le",str(audio)],cancel=cancel)
        path=audio
    if path.suffix==".wav":
        with wave.open(str(path),"rb") as w:
            return dict(path=str(path),seconds=w.getnframes()/w.getframerate())
    from donor_movie import prepare
    return prepare(root,path,dest,track,cancel)


if __name__=="__main__":
    root,cli,game,archive,name,index,dest,track=sys.argv[1:]
    args=Path(root),Path(cli),int(game),archive,name,int(index)
    if dest=="--preview":
        with tempfile.TemporaryDirectory(prefix="studio-preview-") as tmp:
            import threading
            import os
            closed=threading.Event()
            def watch():
                try:
                    # A pending synchronous read on the control pipe can stall
                    # native imports on Windows. Poll for data or disconnect.
                    if os.name=="nt":
                        import ctypes as ct,msvcrt
                        handle=ct.c_void_p(msvcrt.get_osfhandle(sys.stdin.fileno()))
                        count=ct.c_ulong()
                        peek=ct.WinDLL("kernel32").PeekNamedPipe
                        while peek(handle,None,0,None,ct.byref(count),None) and not count.value:
                            if closed.wait(0.1):break
                    else:
                        os.read(sys.stdin.fileno(),1)
                finally:closed.set()
            threading.Thread(target=watch,daemon=True).start()
            try:
                result=preview(*args,Path(tmp),int(track),cancel=closed)
                if not closed.is_set():
                    print(json.dumps(result),flush=True)
                    closed.wait()
            except (InterruptedError,BrokenPipeError):
                if not closed.is_set():raise
    else:
        print(json.dumps(transfer(*args,Path(dest),int(track))))

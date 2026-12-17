"""Build the two SvS USM layouts from local video, using the matching game's stream headers."""
import json,struct,subprocess
from editor_text import tr


def require(value):
    if not value:raise ValueError(tr("Не удалось собрать совместимый USM.","Cannot build a compatible USM."))


def chunk(tag,kind,body,time=0,rate=30):
    pad=(-len(body))%32
    return struct.pack(">4sIHHIIIQ",tag,len(body)+24+pad,24,pad,kind,time,rate,0)+body+bytes(pad)


def header(f,tag,kind):
    raw=f.read(32)
    key,n,skip,pad,flag=struct.unpack_from(">4sIHHI",raw)
    require((key,skip,flag)==(tag,24,kind) and pad<=n-24<=65536)
    data=f.read(n-24)
    require(len(data)==n-24)
    return bytearray(data[:len(data)-pad])


def update(data,rows):
    """Only numeric fields change. Filename strings can use a legacy code page."""
    require(data[:4]==b"@UTF")
    start,strings,_,_,cols,stride,count=struct.unpack_from(">IIIIHHI",data,8)
    require(count==len(rows))
    cursor=32
    offset=0
    changed=[set() for _ in rows]
    for _ in range(cols):
        flag,name=struct.unpack_from(">BI",data,cursor)
        cursor+=5
        name+=8+strings
        key=data[name:data.index(0,name)].decode("ascii")
        fmt=">" + ("B","b","H","h","I","i","Q","q","f","d","I","II")[flag%16]
        size=struct.calcsize(fmt)
        if flag//16==3:cursor+=size
        elif flag//16==5:
            for i,changes in enumerate(rows):
                if key in changes:
                    struct.pack_into(fmt,data,start+8+stride*i+offset,changes[key])
                    changed[i].add(key)
            offset+=size
    require(all(set(v)==changed[i] for i,v in enumerate(rows)))
    return data


def seek_table(template,points):
    start,strings,binary=struct.unpack_from(">III",template,8)
    require(struct.unpack_from(">H",template,26)[0]==12 and len(points)>0)
    data=template[:8+start]+b"".join(struct.pack(">QI",off,i) for off,i in points)
    pos=len(data)-8
    data.extend(template[8+strings:])
    struct.pack_into(">IIII",data,4,len(data)-8,start,pos,binary+pos-strings)
    struct.pack_into(">I",data,28,len(points))
    return chunk(b"@SFV",3,data)


def mux(original,video,audio,packets,path):
    with original.open("rb") as f:
        directory=header(f,b"CRID",1)
        v=header(f,b"@SFV",1)
        a=header(f,b"@SFA",1)
        ends=b"".join(chunk(k,2,header(f,k,2)) for k in (b"@SFV",b"@SFA"))
        template=header(f,b"@SFV",3)
        end=chunk(b"@SFV",2,header(f,b"@SFV",2))
    frames=len(packets)
    keys=[i for i,p in enumerate(packets) if "K" in p["flags"]]
    require(keys and keys[0]==0 and 1<=frames<=18000)
    index=seek_table(template,[(0,i) for i in keys])
    first=2048+len(chunk(b"@SFV",1,v))+len(chunk(b"@SFA",1,a))+len(ends)+len(index)+len(end)
    largest=max(int(p["size"]) for p in packets)
    require(largest<=8000000)
    update(v,[dict(total_frames=frames,metadata_size=len(index),ixsize=(largest+63)//32*32)])
    update(a,[dict(total_samples=frames*1600)])
    points=[]
    finish=b"#CONTENTS END   ===============\0"
    with path.open("w+b") as out,video.open("rb") as vid,audio.open("rb") as aud:
        out.seek(first)
        tag,n=struct.unpack(">HH",aud.read(4))
        require(tag==0x8000 and 28<=n<=4096)
        aud.seek(0)
        prefix=bytearray(aud.read(n+4))
        require(struct.unpack_from(">I",prefix,8)[0]==48000 and prefix[7]==2)
        struct.pack_into(">I",prefix,12,frames*1600)
        for i,p in enumerate(packets):
            if "K" in p["flags"]:points.append((out.tell(),i))
            vid.seek(int(p["pos"]))
            body=vid.read(int(p["size"]))
            require(len(body)==int(p["size"]))
            out.write(chunk(b"@SFV",0,body,i*100,3000))
            if i==0:out.write(chunk(b"@SFA",0,prefix,0,3000))
            # 1600 stereo samples per 30 Hz frame, 32 per 36-byte ADX block.
            samples=aud.read(1800)
            require(len(samples)==1800)
            out.write(chunk(b"@SFA",0,samples,i*100,3000))
        out.write(chunk(b"@SFV",2,finish))
        out.write(chunk(b"@SFA",0,b"\x80\x01\x00\x0e"+bytes(14),frames*100,3000))
        out.write(chunk(b"@SFA",2,finish))
        total=out.tell()
        require(total<=1024**3)
        def info(size,buf):return dict(filesize=size,minbuf=buf,avbps=round(size*240/frames))
        update(directory,[info(total,largest*2+65536),info(video.stat().st_size,largest),info(len(prefix)+frames*1800+18,27860)])
        out.seek(0)
        block=chunk(b"CRID",1,directory)
        require(len(block)<=2048)
        out.write(struct.pack(">4sIHH",b"CRID",2040,24,2016-len(directory))+block[12:]+bytes(2048-len(block)))
        out.write(chunk(b"@SFV",1,v)+chunk(b"@SFA",1,a)+ends+seek_table(template,points)+end)
        require(out.tell()==first)


def encode(source,original,folder,codec,tools):
    ff,probe=tools
    if not ff or not probe:raise ValueError("FFmpeg / FFprobe")
    def run(app,args):
        p=subprocess.run([app,"-v","error",*args],capture_output=True,timeout=600,creationflags=subprocess.CREATE_NO_WINDOW)
        if p.returncode:raise ValueError(p.stderr.decode("utf8","replace")[:320] or "FFmpeg")
        return p.stdout
    def inspect(args):
        return json.loads(run(probe,["-of","json",*args]))
    fmt=["-protocol_whitelist","file","-format_whitelist","mov,matroska,avi,mpegts,mpeg,usm,bink,asf,flv,ogg"]
    src=[*fmt,"-i",str(source.resolve())]
    meta=inspect(["-show_entries","format=duration:stream=codec_type",*src])
    length=float(meta.get("format",{}).get("duration",0))
    if length>600:raise ValueError(tr("Максимум 10 минут.","Maximum length is 10 minutes."))
    h264=codec=="h264"
    video=folder/("stream.h264" if h264 else "stream.m1v")
    audio=folder/"audio.adx"
    filters="fps=30,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1"
    if h264:filters+=",pad=1920:1088:0:0"
    opts=["-c:v","libx264","-preset","veryfast","-crf","17","-x264-params","aud=1:repeat-headers=1","-maxrate","14M","-bufsize","16M"] if h264 else ["-c:v","mpeg1video","-q:v","3","-maxrate","28M","-bufsize","1800k"]
    run(ff,["-nostdin",*src,"-map","0:v:0","-an","-vf",filters,*opts,"-g","30","-bf","0","-pix_fmt","yuv420p","-threads","4","-frames:v","18001","-fs","1010M",str(video)])
    require(video.stat().st_size<1010*1000**2)
    packets=inspect(["-show_entries","packet=pos,size,flags",str(video)])["packets"]
    require(1<=len(packets)<=18000)
    if not any(s["codec_type"]=="audio" for s in meta["streams"]):
        src=["-f","lavfi","-i","anullsrc=r=48000:cl=stereo"]
    run(ff,["-nostdin",*src,"-map","0:a:0","-af","aresample=48000,apad,atrim=end_sample="+str(len(packets)*1600),
            "-ac","2","-c:a","adpcm_adx","-f","adx",str(audio)])
    path=folder/"movie.usm"
    mux(original,video,audio,packets,path)
    run(ff,["-nostdin","-xerror","-f","usm","-i",str(path),"-map","0:v:0","-map","0:a:0","-f","null","-"])
    return path

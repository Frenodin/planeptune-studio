"""Inspect native XACT, CRI, Vorbis and ASF metadata without playing a stream."""
from collections import Counter,defaultdict
import math
from pathlib import Path,PurePosixPath
import sys
from struct import unpack_from as read
from uuid import UUID
from donor_gbin import require
from donor_structured import fields,record


KINDS=(".wsb",".wwb",".wmv",".xai",".acb",".awb",".acf",".usm",".movie",".snd")


def _row(key,kind,title,pos,info,link=None):
    return record(key,kind,pos,title,fields(info),link)


def _other(source,name,extension):
    match=source._structured_paths.get(str(PurePosixPath(name).with_suffix(extension)).lower(),[])
    if len(match)==1:return match[0]


def _sdk():
    # studio_media finds the installed SDK itself. In a source checkout
    # its matching CRI helpers live beside the editor in tools/.
    tools=Path(__file__).resolve().parents[1]/"tools"
    if (tools/"cri_tables.py").is_file() and str(tools) not in sys.path:
        sys.path.append(str(tools))


def _xact(source,path,name):
    _sdk()
    from donor_media import bank
    from donor_sound_names import cues
    external=name.lower().endswith((".xwb",".xsb"))
    cues_ext,waves_ext=(".xsb",".xwb") if external else (".wsb",".wwb")
    cuefile=name if name.lower().endswith(cues_ext) else _other(source,name,cues_ext)
    tracks=name if name.lower().endswith(waves_ext) else _other(source,name,waves_ext) or name
    require(not external or tracks.lower().endswith(".xwb"),"XWB companion")
    labels=defaultdict(list)
    if cuefile:
        sheet=source.path(cuefile)
        require(sheet.stat().st_size<=16<<20,"WSB size")
        blob=sheet.read_bytes()
        if external:
            p,size,data,amount=0,len(blob),0,0
            require(size>=138 and blob[:4]==b"SDBK","XSB segment")
        else:
            p,size,data,amount=read("<4I",blob)
            require(p==16 and size>=138 and p+size<=len(blob),"WSB segment")
        a,b,_,capacity,owners,sounds=read("<4HBH",blob,p+19)
        key=blob[p+74:p+138].split(b"\0",1)[0].decode("cp932")
        for owner,number,title in cues(blob):
            if owner==PurePosixPath(tracks).stem.lower():
                labels[number].append(title)
        if name==cuefile:
            yield _row("SDBK","XSB" if external else "WSB",key,p,dict(simple=a,complex=b,capacity=capacity,sounds=sounds,
                       waveBanks=owners,cueBytes=size,waveOffset=data,waveBytes=amount),
                       tracks if tracks!=name else None)
    if name==tracks:wavefile=path
    else:wavefile=source.path(tracks)
    rows=list(bank(wavefile))
    require(rows and all(i<len(rows) for i in labels),"XACT tracks")
    with wavefile.open("rb") as f:
        offset=data if tracks==cuefile else 0
        f.seek(offset)
        h=f.read(148)
        tag=h[60:124].split(b"\0",1)[0].decode("cp932")
        pos,length=read("<II",h,20)
        f.seek(offset+pos)
        table=f.read(length)
    yield _row("WBND","XACT",tag or tracks,offset,dict(archive=tracks,tracks=len(rows),
               cueNames=sum(map(len,labels.values())),cueBank=cuefile),
               cuefile if cuefile!=name else None)
    for i,(samples,fmt,pos,n,*_) in enumerate(rows):
        codec,ch,rate=fmt&3,(fmt>>2)&7,(fmt>>5)&0x3ffff
        require(0<rate<=384000 and ch,"WWB format")
        begin,span=read("<II",table,24*i+16)
        title=" · ".join(labels[i]) or f"#{i}"
        caption=f"{title} · {samples/rate:.3f} s · {rate} Hz"
        row=_row(i,("PCM","XMA","ADPCM","WMA")[codec],caption,pos,
                   dict(archive=tracks,index=i,cues=labels[i],samples=samples,channels=ch,sampleRate=rate,
                        loopStart=begin,loopLength=span,bytes=n,format=f"0x{fmt:08X}"),
                   tracks if name!=tracks else None)
        if name==tracks:row["track"]=i
        yield row


def _xai(raw):
    magic,groups,sheets,base=read("<4sIII",raw)
    require(magic==b"0IAX" and base==16 and raw[base:base+4]==b"XGSF","XAI")
    data=raw[base:]
    n,v,_,_,rpc,_,_,cats,vars_,cat_hash,cat_refs,_,var_refs,names,var_names,points,*_=read("<7H11I",data,19)
    require(0<n==groups<=4096 and 0<v<=4096 and rpc<=4096 and
            77<=cats<=cats+10*n<=vars_<=vars_+13*v<=points<=cat_hash<=cat_refs<=cat_refs+6*n<=names
            and names<var_refs<=var_refs+6*v<=var_names<len(data),"XGS offsets")
    yield _row("XGSF","XAI","XACT",base,dict(categories=n,banks=sheets,variables=v,curves=rpc))
    def title(ref,j,lower,upper):
        pos,=read("<I",data,ref+6*j)
        require(lower<=pos<upper,"XAI name")
        return data[pos:data.index(b"\0",pos,upper)].decode("cp932")
    for j in range(n):
        pos=cats+10*j
        count,fade_in,fade_out,flags,parent,volume,mode=read("<BHHBhBB",data,pos)
        yield _row(j,"Category",title(cat_refs,j,names,var_refs),base+pos,
                   dict(maxInstances=count,fadeIn=fade_in,fadeOut=fade_out,instanceFlags=flags,
                        parent=parent,volume=volume,flags=mode))
    variable=[]
    for j in range(v):
        pos=vars_+13*j
        mode,initial,low,high=read("<Bfff",data,pos)
        variable.append(title(var_refs,j,var_names,len(data)))
        require(all(map(math.isfinite,(initial,low,high))),"XAI variable")
        yield _row(j,"Variable",variable[-1],base+pos,dict(flags=mode,initial=initial,min=low,max=high))
    pos=points
    for j in range(rpc):
        target,k,param=read("<HBH",data,pos)
        require(target<v and pos+5+9*k<=cat_hash,"XAI RPC")
        curve=[read("<ffB",data,pos+5+9*i) for i in range(k)]
        require(all(math.isfinite(x) and math.isfinite(y) for x,y,_ in curve),"XAI point")
        yield _row(j,"RPC",variable[target],base+pos,dict(variable=target,parameter=param,points=curve))
        pos+=5+9*k
    require(pos==cat_hash,"XAI curve extent")


def _awb(source,path,name):
    _sdk()
    from donor_streams import awb
    from sound_banks import names,table
    pair=_other(source,name,".acb")
    labels={}
    if pair:
        file=source.path(pair)
        require(file.stat().st_size<=64<<20,"ACB metadata")
        sheet,=table(file.read_bytes())
        labels=names(sheet,streaming=True)
    with path.open("rb") as f:
        directory=list(awb(f,path.stat().st_size))
        yield _row("AFS2","AWB",name,0,dict(entries=len(directory),acb=pair),pair)
        for code,pos,size in directory:
            f.seek(pos)
            head=f.read(min(96,size))
            title=" · ".join(labels.get(code,[])) or f"#{code}"
            data=dict(id=code,cues=labels.get(code,[]),bytes=size)
            kind="AWB"
            if head.startswith(b"HCA\0") and head[8:12]==b"fmt\0":
                version,offset,format_,frames,delay,padding=(
                    *read(">HH",head,4),*read(">IIHH",head,12))
                channels,rate=format_>>24,format_&0xFFFFFF
                samples=frames*1024-delay-padding
                require(0<offset<=size and rate and channels and samples>=0,"HCA format")
                data.update(channels=channels,rate=rate,frames=frames,version=version,samples=samples,
                            header=offset,delay=delay,padding=padding)
                title+=f" · {samples/rate:.3f} s · {rate} Hz"
                kind="HCA"
            yield _row(code,kind,title,pos,data,pair)


def _cri(source,path,name):
    from donor_cri_data import bank_rows
    if name.endswith(".awb"):yield from _awb(source,path,name)
    else:
        require(path.stat().st_size<=64<<20,"CRI metadata")
        link=_other(source,name,".awb") if name.endswith(".acb") else None
        for i,row in enumerate(bank_rows(path.read_bytes())):
            if link and (not i or row["kind"]=="WaveformTable"):row["link"]=link
            yield row


def _usm(path):
    from donor_cri_data import bank_rows
    size=path.stat().st_size
    groups=Counter()
    amounts=Counter()
    with path.open("rb") as f:
        pos=0
        while pos<size:
            f.seek(pos)
            h=f.read(32)
            require(len(h)==32,"USM header")
            tag,length,skip,pad=read(">4sIHH",h)
            require((pos or tag==b"CRID") and 24<=skip<=length-pad and pos+8+length<=size,"USM extent")
            stream=f"{tag.decode('ascii')} [{h[12]}]"
            kind=h[15]
            payload=length-skip-pad
            if kind in (1,3):
                require(payload<=16<<20,"USM directory")
                f.seek(pos+8+skip)
                raw=f.read(payload)
                for entry in bank_rows(raw,pos+8+skip):
                    entry["kind"]=stream+" · "+entry["kind"]
                    yield entry
            elif not kind:
                amounts[stream]+=payload
                groups[stream]+=1
            pos+=8+length
    for stream,n in groups.items():
        yield _row(stream,"USM",stream,0,dict(chunks=n,bytes=amounts[stream]))


def _ogg(raw,base):
    """Read page boundaries and Vorbis packet lengths, preserving comments."""
    pos=pages=0
    serial=None
    headers=[]
    packet=bytearray()
    last=0
    while pos<len(raw):
        require(pos+27<=len(raw) and raw[pos:pos+5]==b"OggS\0","Ogg page")
        flags,granule,number,seq,_,n=read("<BQIIIB",raw,pos+5)
        if not pages:serial=number
        require(number==serial and seq==pages and n and pos+27+n<=len(raw),"Ogg sequence")
        sizes=raw[pos+27:pos+27+n]
        start=pos+27+n
        end=start+sum(sizes)
        require(end<=len(raw),"Ogg extent")
        if len(headers)<2:
            for piece in sizes:
                packet.extend(raw[start:start+piece])
                start+=piece
                require(len(packet)<=1<<20,"Vorbis header")
                if piece<255:
                    headers.append(bytes(packet))
                    packet.clear()
                    if len(headers)==2:break
        if granule!=0xFFFFFFFFFFFFFFFF:last=granule
        pages+=1
        pos=end
    require(len(headers)==2 and headers[0].startswith(b"\x01vorbis") and
            headers[1].startswith(b"\x03vorbis"),"Vorbis")
    version,ch,rate,high,average,low=read("<IBIiii",headers[0],7)
    require(version==0 and ch and rate>0,"Vorbis identification")
    yield _row(serial,"Vorbis",f"{last/rate:.3f} s · {ch} ch · {rate} Hz",base,
               dict(serial=serial,channels=ch,sampleRate=rate,samples=last,pages=pages,
                    bitrateMax=high,bitrateNominal=average,bitrateMin=low,bytes=pos,end=bool(flags&4)))
    comment=headers[1]
    at=7
    def text():
        nonlocal at
        n,=read("<I",comment,at)
        at+=4
        require(at+n<=len(comment),"Vorbis tag")
        at+=n
        return comment[at-n:at].decode("utf8","replace")
    vendor=text()
    count,=read("<I",comment,at)
    at+=4
    require(count<=4096,"Vorbis tags")
    yield _row(0,"Encoder",vendor,base,dict(vendor=vendor,comments=count))
    for j in range(count):
        line=text()
        yield _row(j,"Tag",line,base,dict(value=line))


def _asf(path):
    def guid(data,p):
        return str(UUID(bytes_le=data[p:p+16]))
    with path.open("rb") as f:
        head=f.read(30)
        require(guid(head,0)=="75b22630-668e-11cf-a6d9-00aa0062ce6c","ASF header")
        length,count=read("<QI",head,16)
        require(30<length<=min(path.stat().st_size,16<<20) and 0<count<=1024,"ASF size")
        data=head+f.read(length-30)
    p=30
    for j in range(count):
        require(p+24<=length,"ASF object")
        tag=guid(data,p)
        n,=read("<Q",data,p+16)
        require(n>=24 and p+n<=length,"ASF object length")
        kind="ASF"
        title=tag
        info=dict(id=tag,bytes=n)
        b=data[p+24:p+n]
        if tag=="8cabdca1-a947-11cf-8ee4-00c00c205365":
            size,_,packets,play,send,preroll,flags,small,big,rate=read("<6Q4I",b,16)
            duration=max(0.,play/1e7-preroll/1000)
            title=f"{duration:.3f} s · {rate} bit/s"
            info.update(fileSize=size,packets=packets,duration=duration,sendDuration=send/1e7,preroll=preroll,
                        flags=flags,minPacket=small,maxPacket=big,maxBitrate=rate)
        elif tag=="b7dc0791-a9b7-11cf-8ee6-00c00c205365":
            stream=guid(b,0)
            delay,extent,error,number=read("<QIIH",b,32)
            require(54+extent+error<=len(b),"ASF stream")
            info.update(stream=number&127,offset=delay,type=stream)
            if stream=="f8699e40-5b4d-11cf-a8fd-00805f5c442b":
                codec,ch,rate,bps,align,bits=read("<HHIIHH",b,54)
                kind="Audio"
                title=f"0x{codec:04X} · {ch} ch · {rate} Hz"
                info.update(codec=codec,channels=ch,sampleRate=rate,bytesPerSecond=bps,alignment=align,bits=bits)
            elif stream=="bc19efc0-5b4d-11cf-a8fd-00805f5c442b":
                w,h=read("<II",b,54)
                codec=b[81:85].decode("ascii","replace")
                kind="Video"
                title=f"{codec} · {w} × {h}"
                info.update(width=w,height=h,codec=codec)
        elif tag=="d2d0a440-e307-11d2-97f0-00a0c95ea850":
            total,=read("<H",b)
            q=2
            for _ in range(total):
                span,=read("<H",b,q)
                k=b[q+2:q+2+span].decode("utf-16le").rstrip("\0")
                q+=2+span
                typ,span=read("<HH",b,q)
                require(q+4+span<=len(b),"ASF field")
                value=b[q+4:q+4+span]
                info[k]=value.decode("utf-16le").rstrip("\0") if typ==0 else value.hex() if typ==1 else int.from_bytes(value,"little")
                q+=4+span
            title=" · ".join(list(info)[2:])
        elif tag=="7bf875ce-468d-11d1-8d82-006097c9a2b2":
            total,=read("<H",b)
            info["rates"]=[read("<HI",b,2+i*6) for i in range(total)]
            title=" · ".join(f"#{number} {rate} bit/s" for number,rate in info["rates"])
        yield _row(j,kind,title,p,info)
        p+=n
    require(p==length,"ASF tail")


def data_rows(source,archive,name,index):
    from donor_legacy_data import _catalog,indexed
    items=_catalog(source)
    require(0<=index<len(items),"Media index")
    i,key,group,size,pos,_=items[index]
    require((i,key,group)==(index,name,archive),"Media entry")
    if name.partition("#")[0].lower().endswith(".snd"):
        return _ogg(*indexed(source,archive,name,index))
    path=source.path(archive)
    require(name==archive and int(pos)==0 and size==path.stat().st_size,"Media file")
    if name.endswith((".wsb",".wwb")):return _xact(source,path,name)
    if name.endswith(".xai"):
        require(size<=1<<20,"XAI size")
        return _xai(path.read_bytes())
    if name.endswith((".acb",".awb",".acf")):return _cri(source,path,name)
    if name.endswith(".usm"):return _usm(path)
    return _asf(path)

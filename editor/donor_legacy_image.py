"""Tamsoft DDS banks, PS3 PSSG surfaces and Noire atlas previews.

The catalogue provides an archive and record ID. A bank may contain several
independent surfaces, each with its own dimensions, faces and mip count.
"""
from bisect import bisect_right
from struct import iter_unpack, unpack_from
import zlib
from PIL import Image
from donor_gbin import require

_CODES = {"DXT1":1, "DXT3":2, "DXT5":3, "BC6H":6, "BC6HS":6, "BC7":7, "BC7 sRGB":7}
_AXES = ("+X","-X","+Y","-Y","+Z","-Z")


def _surface(raw, start, w, h, codec, levels, level, info, layer=0, faces=1, depth=1, *, probe=False):
    require(0<w<=16384 and 0<h<=16384 and w*h<=64<<20 and
            0<=level<levels<=max(w,h).bit_length() and 0<depth<=256 and
            0<=layer<faces*depth and (faces==1 or depth==1), "Surface bounds")
    block=_CODES.get(codec)
    sizes=[]
    for mip in range(levels):
        x,y=max(1,w>>mip),max(1,h>>mip)
        size=((x+3)//4)*((y+3)//4)*(8 if block==1 else 16) if block else x*y*{"A8":1,"RG8":2}.get(codec,4)
        sizes.append(size*max(1,depth>>mip))
    span=sum(sizes)
    stop=start+span*faces
    # Two PS3 weapon sheets have a zero-filled trailer. One 16px UI
    # tile on PC repeats its final BC1 block to align the next surface.
    padding=len(raw)-stop
    require(not padding or
            start==0 and 0<padding<=2048 and not any(raw[stop:]) or
            start==128 and block==1 and padding==8 and levels>1 and
            stop%16==8 and raw[stop-8:stop]==raw[stop:], "Surface extent")
    if probe:
        return
    if info is not None:
        info.update(levels=levels,codec=codec)
        if faces==6:info.update(faces=6,face=layer)
        if depth>1:info.update(layers=depth,layer=layer)
    size=sizes[level]//max(1,depth>>level)
    start+=(layer*span if faces>1 else (layer>>level)*size)+sum(sizes[:level])
    data=raw[start:start+size]
    dims=max(1,w>>level), max(1,h>>level)
    if block:
        mode="RGB" if block==6 else "RGBA"
        img=Image.frombytes(mode,dims,data,"bcn",(block,codec.split()[0]))
        return img.convert("RGBA") if block==6 else img
    if codec=="A8":
        image=Image.new("RGBA",dims,(255,255,255,255))
        image.putalpha(Image.frombytes("L",dims,data))
        return image
    if codec=="RG8":
        # Display both unsigned components in byte order. No authored alpha.
        r,g=Image.frombytes("LA",dims,data).split()
        return Image.merge("RGBA",(r,g,Image.new("L",dims),Image.new("L",dims,255)))
    return Image.frombytes("RGBA",dims,data,"raw",codec)


def _header(raw):
    require(len(raw)>=128 and raw[:8]==b"DDS |\0\0\0" and
            unpack_from("<I",raw,76)[0]==32, "DDS header")
    h,w,_,z,mips=unpack_from("<5I",raw,12)
    caps=unpack_from("<I",raw,112)[0]
    faces=6 if caps & 0x200 else 1
    depth=z if caps & 0x200000 else 1
    require((faces==1 or caps & 0xfe00==0xfe00) and
            0<depth<=256 and (faces==1 or depth==1), "DDS dimensions")
    start=128
    fourcc=raw[84:88]
    if fourcc==b"DX10":
        require(len(raw)>=148,"DDS extended header")
        tag,dim,flags,count,_=unpack_from("<5I",raw,128)
        require(dim==3 and count==1 and bool(flags&4)==(faces==6), "DDS DX10 shape")
        codec={95:"BC6H",96:"BC6HS",98:"BC7",99:"BC7 sRGB"}.get(tag)
        start=148
    elif fourcc==bytes(4):
        codec={(32,0xff0000,0xff00,0xff,0xff000000):"BGRA",
               (32,0xff,0xff00,0xff0000,0xff000000):"RGBA",
               (8,0,0,0,255):"A8"}.get(unpack_from("<5I",raw,88))
    else:
        codec={b"DXT1":"DXT1",b"DXT3":"DXT3",b"DXT5":"DXT5"}.get(fourcc)
    require(codec,"DDS pixel format")
    return start,w,h,codec,max(1,mips),faces,depth


def dds(raw,level=0,info=None,layer=0):
    start,w,h,codec,n,faces,depth=_header(raw)
    return _surface(raw,start,w,h,codec,n,level,info,layer,faces,depth)


def pssg(node,level=0,info=None,layer=0):
    tag,a,_,children=node
    require(tag=="TEXTURE" and a.get("imageBlockCount",1)==1 and layer==0,"PSSG texture")
    block,=[v for v in children if v[0]=="TEXTUREIMAGEBLOCK"]
    raw,=[v[2] for v in block[3] if v[0]=="TEXTUREIMAGEBLOCKDATA"]
    require(len(raw)==block[1]["size"],"PSSG image block")
    fmt=a["texelFormat"]
    codec={"u8x4":"BGRA","ui8x4":"BGRA","u8x2":"RG8","dxt1":"DXT1","dxt3":"DXT3","dxt5":"DXT5"}.get(fmt)
    require(codec,"PSSG texel format")
    img=_surface(raw,0,a["width"],a["height"],codec,1+a.get("numberMipMapLevels",0),level,info)
    if info is not None:info["codec"]="PSSG · "+codec+" · "+str(a.get("id",""))[:80]
    return img


def bank(raw,level=0,info=None,layer=0):
    require(len(raw)>=16,"GXT / LDS header")
    if raw[:4]==b"GXT\0":
        return native_gxt(raw,level,info,layer)
    require(layer>=0,"GXT / LDS layer")
    entries=bank_entries(raw)
    count=len(entries)
    n=0
    selected=None
    for k,(chunk,header) in enumerate(entries):
        faces,depth=header[-2:]
        if n<=layer<n+faces*depth:selected=(chunk,layer-n,k,faces,depth)
        n+=faces*depth
    require(selected and n<=4096,"GXT / LDS surface")
    return _bank_layer(selected,count,n,level,info,layer)


def bank_entries(raw, *, validate=False):
    """Preserve material slot order, even when two slots share an offset."""
    require(len(raw)>=16,"GXT / LDS header")
    base,count,size=unpack_from("<3I",raw)
    require(size==len(raw) and 0<count<=4096 and 12+4*count==base<size,"GXT / LDS size")
    offsets=unpack_from("<%dI"%count,raw,12)+(size-base,)
    require(offsets[0]==0, "GXT / LDS start")
    entries=[]
    data=memoryview(raw)
    require(all(a<=b for a,b in zip(offsets,offsets[1:])),"GXT / LDS order")
    for k,a in enumerate(offsets[:-1]):
        # act_ui.gxt aliases two pairs of slots. Keep their original numbers.
        b=offsets[bisect_right(offsets,a)] if a<size-base else a
        require(a+128<=b<=size-base, "GXT / LDS offset")
        chunk=data[base+a:base+b]
        header=_header(chunk)
        if validate:
            start,w,h,codec,levels,faces,depth=header
            require(w*h<=24<<20 or
                    (codec=="BC7" and levels==faces==depth==1 and w%8==h%8==0 and w*h<=40<<20),
                    "DDS preview size")
            _surface(chunk,start,w,h,codec,levels,0,None,0,faces,depth,probe=True)
        entries.append((chunk,header))
    return entries


def _bank_layer(selected,count,n,level,info,layer):
    chunk,sub,k,faces,depth=selected
    img=dds(chunk,level,info,sub)
    if info is not None:
        if count>1:
            info.pop("faces",None)
            info.pop("face",None)
            info.update(layers=n,layer=layer)
        extra=_AXES[sub] if faces==6 else str(sub+1) if depth>1 else ""
        info["codec"]=(info["codec"]+" · DDS "+str(k+1)+"/"+str(count)+" "+extra).rstrip()
    return img


def native_gxt(raw,level=0,info=None,layer=0):
    """Two handheld-format UI sheets survived in the PC release of Neptunia U."""
    import numpy as np
    require(len(raw)>=64 and not layer and not level and
            unpack_from("<3I",raw,4)==(0x10000003,1,64),"GXT version")
    size=unpack_from("<I",raw,16)[0]
    start,n,_,_,layout,format_id,w,h,mips=unpack_from("<6IHHI",raw,32)
    require(layout==0 and format_id==0x87000000 and start==64 and n==size==w*h and
            start+size==len(raw) and 4<=w<=4096 and 4<=h<=4096 and
            not (w&(w-1) or h&(h-1)) and mips==1,"GXT BC3 layout")
    # Interleaved Y,X bits within the largest square, then the remaining major axis.
    y,x=np.ogrid[:h//4,:w//4]
    bits=(min(w,h)//4).bit_length()-1
    order=((x>>bits)+(y>>bits))<<(2*bits)
    for j in range(bits):
        order|=((y>>j)&1)<<(2*j)
        order|=((x>>j)&1)<<(2*j+1)
    blocks=np.frombuffer(raw,"V16",offset=start)[order]
    if info is not None:info.update(levels=1,codec="GXT · BC3")
    return Image.frombytes("RGBA",(w,h),blocks.tobytes(),"bcn",3)


def _unpack(raw,extent):
    require(len(raw)>=16 and raw[:4]==b"LZ77","TEX LZ77")
    size,count,offset=unpack_from("<3I",raw,4)
    require(size==extent and 0<count<=size and offset==16+(count+7)//8 and
            offset+count<=len(raw),"TEX tokens")
    out=bytearray()
    pos=offset
    for k in range(count):
        require(pos<len(raw),"TEX token")
        if raw[16+(k>>3)] & (128>>(k&7)):
            require(pos+2<=len(raw),"TEX match")
            back,n=raw[pos],raw[pos+1]+3
            require(n<=back<=len(out) and len(out)+n<=size,"TEX distance")
            out+=out[-back:][:n]
            pos+=2
        else:
            out.append(raw[pos])
            pos+=1
    require(pos==len(raw) and len(out)==size,"TEX expanded size")
    return bytes(out)


def noire(raw,level=0,info=None):
    require(level==0 and len(raw)>=16,"TEX level")
    if raw[:4]==b"ZLIB":
        length,compressed=unpack_from("<2I",raw,4)
        require(28<=length<=64<<20 and compressed==len(raw)-12,"TEX ZLIB")
        decoder=zlib.decompressobj()
        raw=decoder.decompress(raw[12:],length+1)
        require(decoder.eof and len(raw)==length and not decoder.unused_data,"TEX ZLIB extent")
    end=len(raw)
    base=0
    if raw[:8]==b"Texture ":
        end=unpack_from("<I",raw,8)[0]
        base=12
    require(base+16<=end<=len(raw),"TEX size")
    fmt,n,w,h=unpack_from("<4I",raw,base)
    require(1<=w<=4096 and 1<=h<=4096 and n==end-base-16,"TEX dimensions")
    codec={0x81004000:"BGRA",0x21002000:"DXT5",0x11001000:"DXT1",0x41000400:"RG8"}.get(fmt&~0x40000)
    require(codec,"TEX format")
    size=w*h*(4 if codec=="BGRA" else 2) if codec in ("BGRA","RG8") else ((w+3)//4)*((h+3)//4)*(8 if codec=="DXT1" else 16)
    data=raw[base+16:end]
    if fmt&0x40000:data=_unpack(data,size)
    require(len(data)==size,"TEX payload")
    if codec=="RG8":
        if info is not None:info.update(levels=1,codec=codec)
        zero=Image.new("L",(w,h))
        return Image.merge("RGB",(Image.frombytes("L",(w,h),data[::2]),Image.frombytes("L",(w,h),data[1::2]),zero)).convert("RGBA")
    return _surface(data,0,w,h,codec,1,0,info)


def restore(sptx,atlas):
    require(len(sptx)>=20 and sptx[:4]==b"SPTX","SPTX signature")
    _,w,h,aw,ah,th,n=unpack_from("<6HI",sptx,4)
    # advframe stores 482 logical rows in a block-aligned atlas of 484 rows.
    require(0<n<=50000 and len(sptx)==20+n*10 and
            atlas.width in (aw,(aw+3)&~3) and atlas.height in (ah,(ah+3)&~3) and
            0<w<=8192 and 0<h<=8192 and w*h<=16777216 and 0<th<=ah,"SPTX bounds")
    image=Image.new("RGBA",(w,h))
    pixels=0
    for x,y,u,v,width in iter_unpack("<5H",sptx[20:]):
        height=min(th,h-y)
        pixels+=width*height
        require(width and x+width<=w and y<h and u+width<=aw and v+th<=ah and
                pixels<=64<<20,"SPTX strip")
        image.paste(atlas.crop((u,v,u+width,v+height)),(x,y))
    return image


def image(source,archive,name,index,level=0,info=None,layer=0):
    if source.game==14:
        from donor_model import ism_source
        from ps3_mesh import tree
        records=tree(ism_source(source,archive,name,index)[0])["TEXTURE"]
        require(0<=layer<len(records)<=4096,"PSSG index")
        if info is not None:info.update(layers=len(records),layer=layer)
        return pssg(records[layer],level,info)
    from donor_legacy_data import indexed
    raw=indexed(source,archive,name,index)[0]
    if source.game in (8,9,10):return bank(raw,level,info,layer)
    stem=name.partition("#")[0].lower()
    require(source.game==11 and stem.endswith(".tex") and layer in (0,1),"TEX name")
    atlas=noire(raw,level,info)
    if not hasattr(source,"_noire_strips"):
        source._noire_strips={p.partition("#")[0].lower()[:-4]+".tex":(a,p,i)
            for i,p,a,*_ in source._structured_catalog if p.partition("#")[0].lower().endswith(".bin")}
    layout=source._noire_strips.get(stem)
    if layout:
        table=indexed(source,*layout)[0]
        if table[:4]==b"SPTX":
            if info is not None:
                info.update(layers=2,layer=layer)
                info["codec"]+=" · "+("SPTX" if not layer else "Atlas")
            return atlas if layer else restore(table,atlas)
    require(not layer,"No SPTX")
    return atlas


def pictures(source):
    """Probe CAT members with ambiguous numeric tags using only their bank header."""
    from donor_legacy_model import _records
    groups={}
    suffixes=(".cat/0",".cat/1",".cat/6") if source.game==10 else (".cat/9",)
    for i,(a,name,size,pos) in _records(source).items():
        path=name.partition("#")[0].lower()
        if size<144:continue
        if path.endswith((".gxt",".lds",".cat/texture")):
            yield dict(kind="imageBank",path=name,archive=a)
        elif path.endswith(suffixes):
            groups.setdefault(a,[]).append((name,size,int(pos)))
    for a,items in groups.items():
        with source.path(a).open("rb") as stream:
            for name,size,start in items:
                stream.seek(start)
                header=stream.read(16)
                if len(header)!=16:continue
                first,count,n,offset=unpack_from("<4I",header)
                if 0<count<=4096 and first==12+4*count and size==n and first+128<=size and not offset:
                    stream.seek(start+first)
                    if stream.read(4)==b"DDS ":yield dict(kind="imageBank",path=name,archive=a)

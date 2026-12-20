"""VIIR Win64 Gx TEX and UI/effect TID. Validate every mip, including sub-block tails."""
from struct import unpack_from
from PIL import Image
from viir import check

# TEX flags d5/d7 are the colour-space variants used by the face atlases.
FORMATS = {0xd0:("BC1",1), 0xd1:("BC2",2), 0xd2:("BC3",3),
           0xd5:("BC1 sRGB",1), 0xd7:("BC3 sRGB",3),
           0x10:("RGBA",4), 0x11:("BGRA",4), 0x13:("L",1),
           0x81:("RGBA32F",16), 0x83:("RGBA16F",8)}


def mip_sizes(w,h,n,codec,unit):
    # One event backdrop is 2880 x 4672. The only larger images are
    # four 8192 x 4096 BC1 attachment sheets with no smaller mip.
    check(0 < w <= 8192 and 0 < h <= 8192 and
          (w*h <= 16777216 or (w,h,n,codec) == (8192,4096,1,"BC1"))
          and 1 <= n <= max(w,h).bit_length(), "mip bounds")
    lengths = []
    for _ in range(n):
        if codec.startswith("BC"):
            lengths.append(((w+3)//4)*((h+3)//4)*(8 if unit==1 else 16))
        else:
            lengths.append(w*h*unit)
        w,h = max(1,w>>1),max(1,h>>1)
    return lengths


def decode(raw,start,w,h,codec,unit,lengths,level,info):
    check(type(level) is int and 0 <= level < len(lengths), "mip level")
    if info is not None:
        info.update(levels=len(lengths),codec=codec)
    start += sum(lengths[:level])
    size = max(1,w>>level), max(1,h>>level)
    data = raw[start:start+lengths[level]]
    if codec.startswith("BC"):
        return Image.frombytes("RGBA",size,data,"bcn",unit)
    if codec.endswith("F"):
        import numpy as np
        rgba = np.frombuffer(data,"<f4" if unit == 16 else "<f2").reshape(size[1],size[0],4)
        check(np.isfinite(rgba).all(), "probe pixels")
        # Lighting probes contain linear HDR values. Display only the positive X
        # face by default. Keep the original data untouched.
        rgb = np.maximum(0,rgba[:,:,:3].astype("f4"))
        rgb = (rgb/(1+rgb))**(1/2.2)
        return Image.fromarray((rgb*255+.5).astype("u1")).convert("RGBA")
    if codec == "L":
        return Image.frombytes("L",size,data).convert("RGBA")
    return Image.frombytes("RGBA",size,data,"raw",codec)


def texture(raw, *, level=0, info=None, face=0):
    check(len(raw) >= 12, "TEX")
    w,h,fmt,zero = unpack_from("<HHII",raw)
    n = fmt >> 28
    code = (fmt >> 20) & 255
    faces = {0x12:1,0x64:6}.get(fmt & 255,0)
    check(code in FORMATS and not zero and fmt & 0x000fff00 == 0x4000+n*256
          and 0 <= face < faces, "TEX format")
    codec,unit = FORMATS[code]
    lengths = mip_sizes(w,h,n,codec,unit)
    check(len(raw) == 12+faces*sum(lengths), "TEX size")
    if faces == 6 and info is not None:
        info.update(faces=faces,face=face)
    return decode(raw,12+face*sum(lengths),w,h,codec,unit,lengths,level,info)


def tid(raw, *, level=0, info=None):
    check(len(raw) >= 128 and raw[:3]==b"TID" and raw[3] in (0x90,0x91,0x92,0x98), "TID header")
    order = ">" if raw[3] == 0x91 else "<"
    total,start,count = unpack_from(order+"3I",raw,4)
    w,h,bpp,planes,n = unpack_from(order+"3I2H",raw,68)
    length,pos = unpack_from(order+"II",raw,88)
    check(start == pos == 128 and planes == count == 1 and len(raw)==128+length, "TID bounds")
    if bpp == 32:
        codec,unit = ("ARGB" if raw[3]==0x92 else "RGBA"),4
    else:
        tag = raw[100:104][::-1] if order==">" else raw[100:104]
        check(not bpp and tag in (b"DXT1",b"DXT5"), "TID compression")
        codec,unit = FORMATS[0xd0 if tag==b"DXT1" else 0xd2]
    lengths = mip_sizes(w,h,n,codec,unit)
    # A number of Windows CL3 effects store levels down to 1x1 even when
    # their TID header counts only levels with a side of at least 32 pixels.
    check(total in (128,len(raw),128+sum(lengths)), "TID declared size")
    if sum(lengths) != length:
        lengths = mip_sizes(w,h,max(w,h).bit_length(),codec,unit)
    check(sum(lengths) == length, "TID mip size")
    return decode(raw,128,w,h,codec,unit,lengths,level,info)

"""Lossless-size TID image viewer for the supplied mk2, Victory and ReVerse layouts."""
from struct import unpack_from
import numpy as np
from PIL import Image


def _check(test, reason):
    if not test:
        raise ValueError("TID · "+reason)


def _untile(data, w, h, stride, x_first):
    # Each tile is square. The remaining high bits address the next tile
    # along the longer axis. PS3 ARGB interleaves x first, PC-style BC y first.
    side = min(w,h)
    _check(side > 0 and not side & (side-1) and max(w,h) % side == 0, "Morton extent")
    def spread(values):
        result = np.zeros_like(values)
        for i in range(side.bit_length()-1):
            result |= ((values >> i) & 1) << (2*i)
        return result
    y = np.arange(h, dtype=np.uint32)[:,None]
    x = np.arange(w, dtype=np.uint32)
    a, b = (x,y) if x_first else (y,x)
    loc = spread(a) + 2*spread(b) + (x//side+y//side)*(side*side)
    return np.frombuffer(data,dtype="u1").reshape(w*h,stride)[loc].tobytes()


def descriptor(data, game, size=None, *, embedded=False):
    """Validate header and the entire byte layout, including unadvertised tails."""
    _check((game in (15,16,17) or embedded and game in (1,2,3,4,5)) and
           len(data)>=128 and data[:3]==b"TID","header")
    tag = data[3]
    _check(tag in (0x10,0x11,0x13,0x80,0x81,0x83,0x84,0x87,0x89,0x90,0x91,
                   0x92,0x93,0x94,0x95,0x96,0x97,0x99,0x9b,0x9c,0x9f), "layout")
    order = ">" if tag & 1 else "<"
    base = 64 if tag & 128 else 48
    total,start,count = unpack_from(order+"3I",data,4)
    header,w,h,bits,planes,levels,_,length,pos = unpack_from(order+"4I2H3I",data,base)
    if size is None:
        size = len(data)
    _check(header in (64,96,112) and pos==start and (start in (128,256) or
           embedded and header==112 and start==144) and
           count==planes==1 and pos+length==size, "file extent")
    # ReVerse stores large motion-portrait and event atlases as single, linear
    # RGBA surfaces (including a 10000 x 2804 strip). Tiled formats keep the
    # stricter bound since they require additional addressing buffers.
    atlas = game==17 and tag in (0x10,0x92) and bits==32 and levels==1 and length==w*h*4
    side = 16384 if atlas else 8192
    pixels = (36 if atlas else 16)<<20
    _check(0<w<=side and 0<h<=side and (w*h<=pixels or game==17 and bits==0) and
           0<levels<=max(w,h).bit_length(), "mip bounds")
    four = bytes(data[base+36:base+40])
    if order==">":
        four = four[::-1]
    codec = {b"DXT1":1,b"DXT3":2,b"DXT5":3}.get(four,0)
    _check((codec and bits==0) or (not codec and bits==32 and not any(four)), "codec")
    faces = 1
    if bits==32 and w==h and levels==1 and length==w*h*24 and total==pos+w*h*4:
        faces = 6
    extra_raw = (embedded and tag==0x90 and not codec and levels>=1 and
                 total==pos+sum(max(1,w>>i)*max(1,h>>i)*4 for i in range(levels)))
    _check(total in (pos,size) or faces==6 or extra_raw, "image length")
    # PS3 maps can have a complete mip tail beyond the declared levels.
    # Require the tail to contain only whole, correctly sized levels.
    sizes = []
    for i in range(max(w,h).bit_length()):
        dx,dy = max(1,w>>i),max(1,h>>i)
        sizes.append(((dx+3)//4)*((dy+3)//4)*(8 if codec==1 else 16) if codec else dx*dy*4)
        if sum(sizes)*faces >= length:
            break
    extra = extra_raw and len(sizes)==max(w,h).bit_length() or codec and (
                       len(sizes)==max(w,h).bit_length() or
                       embedded and tag==0x91 and len(sizes)==8 and levels>=4 or
                       game==16 and tag==0x99 and 1<=len(sizes)-levels<=2)
    _check(sum(sizes)*faces==length and len(sizes)>=levels and
           (len(sizes)==levels or extra), "mip chain")
    layout = four.decode("ascii") if codec else ("ARGB" if tag&2 else "RGBA")
    return tag,w,h,pos,faces,sizes,layout,codec


def texture(raw,game,*,level=0,info=None,layer=0,embedded=False):
    tag,w,h,pos,faces,sizes,layout,codec = descriptor(raw,game,embedded=embedded)
    _check(type(level) is int and 0<=level<len(sizes) and
           type(layer) is int and 0<=layer<faces, "surface")
    w,h = max(1,w>>level),max(1,h>>level)
    start = pos+sum(sizes[:level])+layer*sum(sizes)
    payload = raw[start:start+sizes[level]]
    if info is not None:
        info.update(levels=len(sizes),codec=layout)
        if faces>1:
            info.update(faces=faces,face=layer)
    if codec:
        if tag&4:
            payload = _untile(payload,(w+3)//4,(h+3)//4,8 if codec==1 else 16,False)
        return Image.frombytes("RGBA",(w,h),payload,"bcn",codec)
    if tag&4:
        payload = _untile(payload,w,h,4,True)
    return Image.frombytes("RGBA",(w,h),payload,"raw",layout)

"""Bounded LDS reading for Ninja Wars. Ordinary DDS blocks use the shared decoder."""
import hashlib
import mmap
import struct
from action_u import require, words, dds


def image(pack, slot):
    from PIL import Image
    start, count, size = words(pack, 0, 3)
    require(size == len(pack) and start == 12+4*count and 0 <= slot < count <= 4096, "LDS")
    first = start + words(pack, 12+4*slot)[0]
    end = start + words(pack, 16+4*slot)[0] if slot+1 < count else size
    require(start <= first and first+128 <= end <= size and pack[first:first+4]==b"DDS ", "LDS entry")
    h,w = words(pack, first+12, 2)
    if w <= 4096 and h <= 4096:
        return dds(pack,slot)
    # Large BC7 atlases have a single 2D layer. Decode strips of whole 4x4 blocks
    # and reduce each before keeping the next strip in memory.
    require(4096 < w <= 16384 and 4 <= h <= 4096 and w*h <= 40_000_000 and
            w%4==h%4==0 and first+148+w*h <= end and
            words(pack,first+4)[0]==124 and words(pack,first+28)[0]==1 and
            pack[first+84:first+88]==b"DX10" and
            words(pack,first+128,4)==(98,3,0,1), "LDS BC7 atlas")
    step=4
    result=Image.new("RGBA",(w//step,h//step))
    for y in range(0,h,128):
        n=min(128,h-y)
        at=first+148+w*y
        strip=Image.frombytes("RGBA",(w,n),pack[at:at+w*n],"bcn",(7,"BC7"))
        result.paste(strip.reduce(step),(0,y//step))
    return result


def read_images(source, path, slots, *, optional=False, portrait=False):
    from classic_world import png
    file=path.replace("/tmd/","/tex/")[:-5]+".lds"
    result={}
    try:
        p=source.path(file)
        with p.open("rb") as stream:
            n=stream.seek(0,2)
            require(12 <= n <= 64*1024**2, "LDS length")
            with mmap.mmap(stream.fileno(),n,access=mmap.ACCESS_READ) as data:
                source.sources[file]=dict(archive=file,bytes=n,sha256=hashlib.sha256(data).hexdigest())
                for slot in slots:
                    if slot<0:continue
                    try:result[slot]=png(image(data,slot),limit=3072 if portrait else 1024)
                    except (ValueError,IndexError,struct.error,OSError):
                        if not optional:raise
    except (OSError,ValueError):
        if not optional:raise
    return result

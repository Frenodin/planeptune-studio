"""TID texture variants present in the PC Re;Birth character sets."""
import struct
import sys
from stand import TOOLS

sys.path.insert(0,str(TOOLS))
from PIL import Image
import numpy as np


def texture(data, *, level=0, info=None):
    if len(data)<128 or data[:3]!=b"TID" or data[3] not in (0x80,0x82,0x84,0x8c,0x90,0x91,0x92,0x93,0x94,0x95,0x98,0x9a,0x9c):
        raise ValueError(f"Unsupported TID {data[:4]!r}")
    order=">" if data[3]&1 else "<"
    total, start, count = struct.unpack_from(order+"3I",data,4)
    w,h,bpp = struct.unpack_from(order+"3I",data,68)
    length,pos = struct.unpack_from(order+"2I",data,88)
    linear_bc=data[3] in (0x80,0x90) and bpp==0 and data[100:104] in (b"DXT1",b"DXT5")
    # Some DW_PACK writers put the header size in both fields (e.g. RB2
    # guard break 0x94 and DXT1 ramps). Still verify every byte below.
    header_size_only = total==128 and (bool(data[3]&4) or linear_bc)
    if not ((total==len(data) or header_size_only) and len(data)==pos+length and count==1 and pos==start==128 and
            0<w<=8192 and 0<h<=8192 and w*h<=(25165824 if data[3]==0x90 and bpp==32 else 16777216)):
        raise ValueError(f"Invalid TID dimensions, mip count or size {w}x{h} {total} {len(data)}")
    if not data[3]&4 and not linear_bc:
        if bpp!=32 or length!=w*h*4:
            raise ValueError("Unsupported TID pixels")
        # RB2 event/mp atlases and battle effects use straight ARGB.
        # The world cursors are RGBA. Limit both to one complete level.
        argb = data[3] in (0x82,0x92,0x93,0x9a)
        if (argb or data[3] in (0x80,0x91)) and struct.unpack_from(order+"H",data,82)[0]!=1:
            raise ValueError("Unsupported TID mip count")
        if level!=0:raise ValueError("TID level")
        layout="ARGB" if argb else "RGBA"
        if info is not None:info.update(levels=1,codec=layout)
        return Image.frombytes("RGBA",(w,h),data[pos:],"raw",layout)
    four=data[100:104] if order=="<" else data[100:104][::-1]
    codec={b"DXT1":1,b"DXT3":2,b"DXT5":3}.get(four)
    levels=struct.unpack_from(order+"H",data,82)[0] or 1
    sizes=[((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)*(8 if codec==1 else 16) for i in range(min(14,levels))]
    if data[3] in (0x94,0x9c) and levels<max(w,h).bit_length() and sum(sizes)<length:
        # RB2 toon_shadow and some SHG accessories store extra complete levels.
        for i in range(levels,max(w,h).bit_length()):
            sizes.append(((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)*(8 if codec==1 else 16))
            if sum(sizes)>=length:break
        if levels==1 and len(sizes)!=max(w,h).bit_length():
            raise ValueError("Incomplete undeclared mip chain")
    if not codec or levels>14 or length!=sum(sizes):
        raise ValueError(f"Unsupported TID blocks {four!r}")
    if not 0<=level<len(sizes):raise ValueError("TID level")
    if info is not None:info.update(levels=len(sizes),codec=four.decode("ascii"))
    w,h=max(1,w>>level),max(1,h>>level)
    offset=pos+sum(sizes[:level])
    payload = data[offset:offset+sizes[level]]
    if not linear_bc:
        # Morton order of 4x4 blocks, Y bit first, tiled on the longer axis.
        bw,bh = (w+3)//4,(h+3)//4
        side = min(bw,bh)
        if side&(side-1) or max(bw,bh)%side:
            raise ValueError("Invalid Morton tile")
        def spread(coord):
            return sum(((coord>>i)&1)<<(2*i) for i in range(side.bit_length()-1))
        y,x = np.ogrid[:bh,:bw]
        order = (spread(y) + 2*spread(x) + (x//side+y//side)*side*side)
        payload = np.frombuffer(payload,dtype=np.uint8).reshape(bw*bh,-1)[order].tobytes()
    return Image.frombytes("RGBA",(w,h),payload,"bcn",codec)

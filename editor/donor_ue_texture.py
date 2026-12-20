"""Cooked UE4 texture platform data, including streamed and inline mip levels."""
from dataclasses import dataclass
from struct import unpack_from

from donor_gbin import require
from donor_ue_core import TEXTURES, native
from donor_ue_data import _string

# Stored block width, bytes per block, Pillow BC number (if applicable).
_FORMAT = {"PF_DXT1":(4,8,1), "PF_DXT5":(4,16,3), "PF_BC5":(4,16,5),
           "PF_B8G8R8A8":(1,4,0), "PF_G8":(1,1,0), "PF_FloatRGBA":(1,8,0)}


@dataclass(frozen=True)
class Level:
    offset: int
    size: int
    width: int
    height: int
    stored_width: int
    stored_height: int


class Texture:
    def __init__(self, pkg, obj):
        require(obj.kind in TEXTURES, "UE4 texture type")
        self.properties,p = native(pkg,obj)
        self.pkg,self.obj = pkg,obj
        raw,end = pkg.raw,obj.offset+obj.size
        require(p+36 <= end and raw[p:p+8] == b"\1\0\1\0\1\0\0\0", "UE4 texture header")
        self.codec = pkg.fname(p+8)
        stop,w,h,self.faces = unpack_from("<4I",raw,p+16)
        require(0 < w <= 16384 and 0 < h <= 16384 and w*h <= 64 << 20
                and self.faces == (6 if obj.kind == "TextureCube" else 1)
                and p+36 <= stop <= end-8, "UE4 texture extent")
        name,cur = _string(raw,p+32,stop)
        require(name == self.codec and name in _FORMAT and cur+8 <= stop, "UE4 pixel format")
        self.first,count = unpack_from("<2I",raw,cur)
        cur += 8
        require(0 < count <= 16 and self.first+count <= 16, "UE4 mip count")
        self.base = w,h
        self.levels = []
        block,bytes_per,_ = _FORMAT[name]
        for level in range(count):
            require(cur+32 <= stop, "UE4 mip header")
            cooked,flags,size,total,off = unpack_from("<4IQ",raw,cur)
            cur += 24
            require(cooked == 1 and flags in (1,72) and 0 < size == total, "UE4 mip header")
            if flags == 1:
                off += pkg.bulk
                require(pkg.bulk <= off <= off+size <= len(raw)-4, "UE4 streamed mip")
            else:
                require(off == cur and cur+size+8 <= stop, "UE4 inline mip")
                cur += size
            sw,sh = unpack_from("<2I",raw,cur)
            cur += 8
            width,height = max(1,w>>(level+self.first)),max(1,h>>(level+self.first))
            bw,bh = (width+block-1)//block,(height+block-1)//block
            required = bw*bh*bytes_per
            require(sw == bw*block and sh == bh*block and size == required*self.faces, "UE4 mip dimensions")
            self.levels.append(Level(off,required,width,height,sw,sh))
        extra = b"\1\0\0\0" if obj.kind=="LightMapTexture2D" else b""
        require(cur == stop and pkg.fname(cur) == "None" and raw[cur+8:end] == extra, "UE4 texture end")

    def fit(self, maximum):
        """Use a suitable stored level for a thumbnail or an orbit preview."""
        return max((i for i,m in enumerate(self.levels) if max(m.width,m.height)>=maximum),default=0)

    def decode(self, level=0, layer=0, info=None):
        from PIL import Image
        require(type(level) is int and 0 <= level < len(self.levels)
                and type(layer) is int and 0 <= layer < self.faces, "UE4 mip or cube face")
        mip = self.levels[level]
        start = mip.offset+layer*mip.size
        pixels = self.pkg.raw[start:start+mip.size]
        fmt = self.codec
        size = mip.stored_width,mip.stored_height
        bc = _FORMAT[fmt][2]
        if bc:
            image = Image.frombytes("RGB" if bc == 5 else "RGBA",size,pixels,"bcn",bc)
        elif fmt == "PF_B8G8R8A8":
            image = Image.frombytes("RGBA",size,pixels,"raw","BGRA")
        elif fmt == "PF_G8":
            image = Image.frombytes("L",size,pixels)
        else:
            import numpy as np
            data = np.frombuffer(pixels,"<f2").reshape(size[1],size[0],4).astype(np.float32)
            require(np.isfinite(data).all(), "UE4 HDR pixels")
            # The HDR environment has no alpha. Map its linear radiance to sRGB for display.
            linear = np.maximum(0,data[:,:,:3])
            linear = linear/(1+linear)
            data[:,:,:3] = np.where(linear <= 0.0031308,12.92*linear,1.055*linear**(1/2.4)-0.055)
            if not np.any(data[:,:,3]):
                data[:,:,3] = 1
            image = Image.fromarray(np.rint(255*np.clip(data,0,1)).astype("u1"))
        if info is not None:
            info.update(codec=fmt,levels=len(self.levels),firstMip=self.first)
            if self.faces > 1:
                info.update(faces=self.faces,face=layer,layers=self.faces)
        if size != (mip.width,mip.height):
            image = image.crop((0,0,mip.width,mip.height))
        return image if image.mode=="RGBA" else image.convert("RGBA")

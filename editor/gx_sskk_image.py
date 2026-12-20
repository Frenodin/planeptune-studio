"""Linear and tiled SSKK textures in the Win64 Gx shader resource archives."""
from struct import unpack_from
import numpy as np
from PIL import Image
from donor_gbin import require
from gx_sskk import tree
from gx_material_data import record


FORM = 0x6c786150
FORMATS = {16:("RG32F",8,1),34:("RG16F",4,1),71:("BC1",8,4)}


def linear(raw,unit,w,h,d,mode):
    """Eight-wide tiles. In the 3D layout bits 3 and 5 address depth."""
    if not mode:
        require(len(raw)==w*h*d*unit,"SSKK linear surface")
        return raw
    require(mode in (13,19),"SSKK layout")
    tiles = (w+7)//8
    stride = 256 if mode==19 else 64
    require((mode==19 or d==1) and len(raw)==tiles*((h+7)//8)*stride*unit,"SSKK tiles")
    z,y,x = np.indices((d,h,w),dtype=np.int32)
    pos = ((y//8)*tiles+x//8)*stride+(x&1)+2*(y&1)+2*(x&2)
    if mode==19:
        pos += 8*(z&1)+8*(y&2)+16*(z&2)+16*(x&4)+32*(y&4)
    else:
        pos += 4*(y&2)+4*(x&4)+8*(y&4)
    return np.frombuffer(raw,"V"+str(unit))[pos].tobytes()


class ImageSet:
    def __init__(self,raw):
        require(len(raw)<=32<<20,"SSKK texture size")
        (_,parent,tag,pos,n,count), = tree(raw)
        require(parent is None and not count and tag[:4]==b"\xbe\xb6\x13\x93"
                and pos==256 and pos+n==len(raw)-32 and n>=144,"SSKK texture node")
        shape, = unpack_from("<I",raw,256)
        fmt,copy,x,y,w,h,depth,mips = unpack_from("<8I",raw,288)
        mode,_,_,planes,size = unpack_from("<5I",raw,352)
        require(fmt in FORMATS and fmt==copy and x==y==0 and 1<=w<=2048 and 1<=h<=2048
                and 0<depth<=4 and shape==(1 if depth==1 else 2) and w*h*depth<=1<<20
                and mode in (0,13,19) and 1<=mips==planes<=max(w,h).bit_length(),"SSKK image")
        self.raw,self.fmt,self.mode = raw,fmt,mode
        self.codec,unit,block = FORMATS[fmt]
        self.levels = []
        end = len(raw)-32-24*mips
        require(400+size<=end<(400+size+16),"SSKK texture directory")
        cursor = 0
        for level in range(mips):
            offset,length,pitch,slice_pitch = unpack_from("<QQII",raw,end+24*level)
            cols,rows = (w+block-1)//block,(h+block-1)//block
            require(offset==cursor and length>0 and offset+length<=size
                    and pitch==cols*unit and slice_pitch==(pitch*rows if shape==2 else 0),"SSKK mip")
            self.levels.append((400+cursor,length,w,h,depth,cols,rows,unit))
            cursor += length
            w,h,depth = max(1,w>>1),max(1,h>>1),max(1,depth>>1)
        require(cursor==size,"SSKK texture extent")

    def surface(self,level,layer):
        require(0<=level<len(self.levels),"SSKK mip level")
        start,n,w,h,d,cols,rows,unit = self.levels[level]
        require(0<=layer<d,"SSKK depth")
        data = linear(self.raw[start:start+n],unit,cols,rows,d,self.mode)
        span = unit*cols*rows
        return data[layer*span:(layer+1)*span]

    def image(self,level,layer,info):
        data = self.surface(level,layer)
        _,_,w,h,d,*_ = self.levels[level]
        if info is not None:
            info.update(levels=len(self.levels),layers=d,layer=layer,codec=f"SSKK · {self.codec}",
                        depthByLevel=[row[4] for row in self.levels])
        if self.fmt==71:
            return Image.frombytes("RGBA",(w,h),data,"bcn",1)
        rg = np.frombuffer(data,"<f4" if self.fmt==16 else "<f2").reshape(h,w,2)
        require(np.isfinite(rg).all(),"SSKK float surface")
        pixels = np.zeros((h,w,4),dtype="u1")
        pixels[:,:,:2] = np.rint(rg.astype(float).clip(0,1)*255)
        pixels[:,:,3] = 255
        return Image.fromarray(pixels)

    def rows(self):
        for level,(offset,n,w,h,d,_,_,_) in enumerate(self.levels):
            title = f"{self.codec}   ·   {w} × {h} × {d}"
            details = [title,f"mip {level}   ·   0x{offset:X}   ·   {n} B   ·   layout {self.mode}"]
            if self.fmt in (16,34):
                for layer in range(d):
                    rg = np.frombuffer(self.surface(level,layer),"<f4" if self.fmt==16 else "<f2").reshape(-1,2)
                    require(np.isfinite(rg).all(),"SSKK texture values")
                    for label,channel in zip("RG",rg.T):
                        details.append(f"[{layer}]   {label}   {channel.min():.9g}…{channel.max():.9g}")
            yield record("SSKK_MIP",level,offset,title,"\n".join(details))


def image(source,archive,name,index,level,info,layer=0):
    i,j,child = source.resolve(archive,name,index,("raw",))
    require(child is None and source.table(i)[1][j][-1]==FORM,"SSKK texture ID")
    return ImageSet(source.read(i,j,"raw")).image(level,layer,info)

"""View individual CL3 effects by directory index, without extracting members."""
from struct import unpack_from
import numpy as np
from PIL import Image
from donor_gbin import require
from console_tid import texture, _untile


def effect(raw, game, name, level, info, layer=0):
    from donor_image import decode
    if not name.lower().endswith(".tid"):
        require(not layer,"CL3 image layer")
        return decode(raw,game,name,level=level,info=info)
    require(len(raw)>=128 and raw[:3]==b"TID","CL3 TID")
    tag=raw[3]
    order=">" if tag&1 else "<"
    total,start,count=unpack_from(order+"3I",raw,4)
    h,w,y,bpp,planes,n,palette,size,pos=unpack_from(order+"4I2H3I",raw,64)
    if tag in (0x92,0x93,0x96,0x97) and bpp==8:
        require(h==96 and count==planes==n==1 and palette==1024 and start==pos==1152 and
                level==layer==0 and 0<w<=4096 and 0<y<=4096 and
                len(raw)==total==pos+size and size==w*y,"CL3 indexed TID")
        colours=np.frombuffer(raw,dtype="u1",count=1024,offset=128).reshape(256,4)
        indices=_untile(raw[pos:],w,y,1,True) if tag&4 else raw[pos:]
        pixels=colours[np.frombuffer(indices,dtype="u1")]
        info.update(levels=1,codec="P8 · ARGB")
        return Image.frombytes("RGBA",(w,y),pixels.tobytes(),"raw","ARGB")
    if tag==0x94 and bpp==24:
        # Legacy effect stored in a 24-bit surface allocation. The unused BC mip
        # tail can contain unrelated bytes. Only the advertised level is valid.
        require((w,y,h,n,planes,count,start,pos,size,total)==(16,16,96,1,1,1,128,128,184,896)
                and len(raw)==total and raw[100:104]==b"DXT1" and not any(raw[128+size:])
                and level==layer==0,"CL3 padded BC1")
        info.update(levels=1,codec="DXT1")
        return Image.frombytes("RGBA",(w,y),_untile(raw[128:256],4,4,8,False),"bcn",1)
    if game<=5 and not layer:
        try:
            return decode(raw,game,name,level=level,info=info)
        except ValueError:
            # PC releases also use console pixel layouts in their effect files.
            pass
    return texture(raw,game,level=level,info=info,layer=layer,embedded=True)


def indexed(source,archive,name,index,level,info,layer):
    from donor_model import ism_source
    from donor_cl3 import directory
    path,_,key=name.rpartition("@image/")
    require(path.split("#")[0].lower().endswith(".cl3") and key.isdecimal() and len(key)<=5,
            "CL3 texture record")
    raw=ism_source(source,archive,path,index)[0]
    entries,_=directory(raw,source.game)
    require(0<=int(key)<len(entries),"CL3 texture index")
    m=entries[int(key)]
    require(m.name.lower().endswith((".tid",".dds",".bmp",".png",".jpg",".jpeg"))
            and 0<m.length<=96<<20,"CL3 image")
    return effect(raw[m.offset:m.offset+m.length],source.game,m.name,level,info,layer)

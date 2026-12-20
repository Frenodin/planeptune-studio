"""Megadimension Neptunia VII, PC 460120. Static face from the first ANM pose."""
import re
import struct
from rebirth_tid import Image
from rebirth_motion import region,label
from rebirth_hero import table,unique


def check(ok,part):
    if not ok: raise ValueError("VII · "+part)


def tid(d, *, level=0, info=None):
    check(len(d)>=128 and d[:3]==b"TID","TID")
    if d[3] in (0x81,0x89,0x91,0x99) and d[100:104] in (b"1TXD",b"5TXD"):
        total,start,count=struct.unpack_from(">3I",d,4)
        w,h=struct.unpack_from(">2I",d,68)
        length,pos=struct.unpack_from(">II",d,88)
        codec=1 if d[100:104]==b"1TXD" else 3
        check(0<w<=4096 and 0<h<=4096 and w%4==h%4==0 and total in (128,len(d)) and
              len(d)==128+length and pos==start==128 and count==1,"BE DXT")
        # Some VII accessory CL3 files declare four levels and store the complete
        # mip chain down to 1x1. Each tail level still takes one full BC block.
        top=w*h//(2 if codec==1 else 1)
        levels=[top]
        if length!=top:
            mips=struct.unpack_from(">H",d,82)[0]
            depth=max(w,h).bit_length()
            check(d[3]==0x99 and 2<=mips<=depth,"BE DXT levels")
            chain=[(8 if codec==1 else 16)*((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)
                   for i in range(depth)]
            check(length in (sum(chain[:mips]),sum(chain)),"BE DXT size")
            levels=chain if length==sum(chain) else chain[:mips]
        return tid_level(d,w,h,levels,codec,level,info)
    total,start,count=struct.unpack_from("<3I",d,4)
    w,h,bpp,_,mips=struct.unpack_from("<3I2H",d,68)
    length,pos=struct.unpack_from("<II",d,88)
    if d[3] in (0x84,0x93,0x94,0x9c):
        # SHG also ships Morton-tiled textures used by Re;Birth.
        from rebirth_tid import texture
        return texture(d,level=level,info=info)
    if total==128 and d[3] in (0x80,0x88,0x90,0x98):total=128+length
    check(total==len(d)==length+128 and start==pos==128 and count==1 and
          0<w<=8192 and 0<h<=8192 and w*h<=(33554432 if bpp==0 else 16777216)
          and 1<=mips<=max(w,h).bit_length(),"TID bounds")
    if bpp==32 and d[3] in (0x80,0x82,0x92,0x90,0x98,0x9a):
        sizes=[4*max(1,w>>i)*max(1,h>>i) for i in range(mips)]
        check(length==sum(sizes) and (mips==1 or d[3]==0x9a),"ARGB")
        check(0<=level<mips,"TID level")
        layout="ARGB" if d[3]&2 else "RGBA"
        if info is not None:info.update(levels=mips,codec=layout)
        start=128+sum(sizes[:level])
        return Image.frombytes("RGBA",(max(1,w>>level),max(1,h>>level)),
                               d[start:start+sizes[level]],"raw",layout)
    check(d[3] in (0x80,0x88,0x90,0x98) and d[100:104] in (b"DXT1",b"DXT3",b"DXT5"),"DXT")
    fmt={b"DXT1":1,b"DXT3":2,b"DXT5":3}[d[100:104]]
    levels=[(8 if fmt==1 else 16)*((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4) for i in range(mips)]
    # Some attachment maps declare only the first four levels yet store the full chain.
    if (w,h,fmt,mips,length)==(256,8,1,5,1472) and d[3]==0x98:
        # This narrow map strip declares a fifth mip, but has exactly four full levels.
        levels.pop()
    if sum(levels)<length and w&(w-1)==0 and h&(h-1)==0:
        for i in range(mips,max(w,h).bit_length()):
            levels.append((8 if fmt==1 else 16)*((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4))
            if sum(levels)>=length:break
        check(mips>1 or len(levels)==max(w,h).bit_length(),"mip tail")
    check(sum(levels)==length,"mips")
    return tid_level(d,w,h,levels,fmt,level,info)


def tid_level(data,w,h,levels,codec,level,info):
    check(0<=level<len(levels),"TID level")
    if info is not None:info.update(levels=len(levels),codec={1:"DXT1",2:"DXT3",3:"DXT5"}[codec])
    start=128+sum(levels[:level])
    return Image.frombytes("RGBA",(max(1,w>>level),max(1,h>>level)),
                           data[start:start+levels[level]],"bcn",codec)


def colors(data, *, numbered=False):
    check(struct.unpack_from("<4s4I",region(data,0,20))==(b"CL3L",0,3,2,64)
          and label(data[64:96])=="FILE_COLLECTION","CL3")
    n,size,base=struct.unpack_from("<3I",data,96)
    group=region(data,base,size)
    check(0<n<=64 and n*560<=size,"CL3 directory")
    result={}
    for i in range(n):
        entry=group[560*i:560*(i+1)]
        filename=label(entry[:512])
        offset,length=struct.unpack_from("<II",entry,516)
        check(offset>=n*560,"CL3 offset")
        image=region(group,offset,length)
        if filename.endswith("_c.tid") or (numbered and re.search(r"_c_[0-9]+\.tid$",filename)):
            check(filename[:-4] not in result,"duplicate texture")
            result[filename[:-4]]=tid(bytes(image))
    return result


def face(anm,base,parts):
    endian=">" if anm[:4]==b"?\xb333" else "<"
    ver,count=struct.unpack_from(endian+"fI",region(anm,0,8))
    check(abs(ver-1.4)<.00001 and 0<count<256,"ANM version")
    layers=struct.unpack_from(endian+"8i",region(anm,8,32))
    pos=8+count*96
    n,=struct.unpack_from(endian+"I",region(anm,pos,4))
    check(0<n<1024 and base.size==(512,512) and parts.size==(1024,1024),"ANM atlas")
    dest=Image.new("RGBA",base.size)
    for i in layers:
        check(0<=i<n,"ANM layer")
        tex,_,cols,rows,cell,x,y,w,h=struct.unpack_from(endian+"5I4f",region(anm,pos+4+i*57,57))
        check(tex<=1 and 0<cols<=32 and 0<rows<=32 and cell<cols*rows,"ANM tile")
        src=(base,parts)[tex]
        tw,th=src.width//cols,src.height//rows
        check((w,h)==(tw,th) and 0<=x<=512 and 0<=y<=512,"ANM placement")
        u,v=(cell%cols)*tw,(cell//cols)*th
        dest.alpha_composite(src.crop((u,v,u+tw,v+th)),(int(x-w/2),int(y-h/2)))
    return dest


def neptune(source,preview=None):
    records=[]
    def load(name):
        r=source.choose(name)
        data=source.read(r)
        records.append(source.provenance(r,data))
        return data
    players,strings=table(load("database_en/dbcharaplayer.gbin"),208)
    player=unique(p for p in players if struct.unpack_from("<H",p,4)[0]==1)
    check(strings[struct.unpack_from("<I",player,8)[0]:].split(b"\0")[0]==b"Neptune","player")
    items,strings=table(load("database_en/dbitem.gbin"),128)
    forms={}
    for kind,sub,expected in [("normal","",1),("hdd","trans01/",301),("next","trans02/",303)]:
        if kind=="next":
            item_id=None
            title="NEXT Purple"
            model,variant=struct.unpack_from("<HH",player,20)
        else:
            hdd=kind=="hdd"
            item_id=struct.unpack_from("<H",player,94 if hdd else 90)[0]
            row=unique(r for r in items if struct.unpack_from("<H",r,2)[0]==item_id)
            title=strings[struct.unpack_from("<I",row,8)[0]:].split(b"\0")[0].decode("ascii")
            model=struct.unpack_from("<H",row,46 if hdd else 44)[0]
            variant=row[51 if hdd else 50]
        check((model,variant)==(expected,1),kind)
        root=f"model/chara/{model:03}/"
        mesh=root+"002.ism2"
        check(load(mesh)[:4]==b"ISM2",mesh)
        pic="picture/chara/"+sub+"001.tid"
        portrait=tid(load(pic))
        collection=root+"texture/001.cl3"
        images=colors(load(collection))
        images["face_c"]=face(load(root+"face.anm"),tid(load(root+"face/001/base_00.tid")),
                              tid(load(root+"face/001/parts_00.tid")))
        images["special_01_c"]=images["hair_c"]
        if kind=="next":images["special_02_c"]=images["parts_c"]
        if preview:preview(kind,portrait,images)
        forms[kind]=dict(itemId=item_id,item=title,modelId=model,mesh=mesh,portrait=pic,
                         textureSet=variant,textureRoot=collection,textures={k:list(v.size) for k,v in images.items()})
    return dict(format=1,app=source.app,game=source.game,playerId=1,player="Neptune",forms=forms,sources=records)

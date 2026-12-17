"""Hyperdevotion Noire PC. Filename/Pack directories and BGRA textures."""
import io
from pathlib import Path
import struct
import sys
import zlib
from action_u import ActionU,words


def check(ok,where):
    if not ok:raise ValueError("Hyperdevotion Noire · "+str(where))


def directory(f,size):
    prefix=f.read(12)
    compressed=prefix[:4]==b"ZLIB"
    if compressed:
        raw,packed=words(prefix,4,2)
        check(raw<=128*1024**2 and packed==size-12,"ZLIB header")
        # Only the directory is needed for search. Never expand an entire audio archive.
        decoder=zlib.decompressobj()
        block=decoder.decompress(f.read(min(524288,packed)),1048576)
        f=io.BytesIO(block)
        size=raw
        prefix=f.read(12)
    end,=words(prefix,8)
    check(prefix[:8]==b"Filename" and 16<=end<=min(size,1048576),"Filename")
    names=f.read(end-12)
    base=(end+3)&~3
    f.seek(base)
    hdr=f.read(16)
    length,n=words(hdr,8,2)
    check(hdr[:8]==b"Pack    " and 0<n<=65536 and length==16+8*n and
          base+length<=size and words(names,0)[0]==4*n,"Pack")
    table=f.read(n*8)
    start=base+length
    offsets=words(names,0,n)+(len(names),)
    for i,(left,right) in enumerate(zip(offsets,offsets[1:])):
        check(4*n<=left<right<=len(names) and right-left<=1024,"filename offset")
        name=names[left:right]
        check(b"\0" in name,"terminator")
        name=name.split(b"\0",1)[0].decode("cp932")
        check(name and not any(c in name for c in "\t\r\n"),"name")
        at,num=words(table,8*i,2)
        check(start<=at<=size and num<=size-at,"entry bounds")
        yield i,name,at,num,compressed
        start=at+num


def texture(b):
    from PIL import Image
    end,fmt,size,w,h=words(b,8,5)
    check(b[:8]==b"Texture " and end==28+size and end<=len(b) and
          1<=w<=4096 and 1<=h<=4096,"TEX")
    target=w*h*4
    if fmt==0x81040000 or fmt==0x81044000:
        raw,count,offset=words(b,32,3)
        check(b[28:32]==b"LZ77" and raw==target and 0<count<=target and offset==16+(count+7)//8
              and offset+count<=size,"LZ77")
        pos=28+offset
        out=bytearray()
        for i in range(count):
            check(pos<end,"token")
            if b[44+i//8] & (128>>(i%8)):
                check(pos+2<=end,"match")
                dist,length=b[pos],b[pos+1]+3
                check(length<=dist<=len(out) and len(out)+length<=target,"distance")
                out+=out[-dist:][:length]
                pos+=2
            else:
                out.append(b[pos])
                pos+=1
        check(pos==end and len(out)==raw,"LZ77 size")
        pixels=bytes(out)
    else:
        check(fmt==0x81004000 and size==target,"BGRA")
        pixels=b[28:end]
    return Image.frombytes("RGBA",(w,h),pixels,"raw","BGRA")


DB="Script/databaseA.bin"
NORMAL="Model/Character/c002a.pck"
PROC="Model/Proc/PROC07A_"
HDD=PROC+"C.pck"
ACCESSORIES=("H","S_L","S_R","L_L","L_R","W_L","W_R","B_L","B_R")


class Noire(ActionU):
    game=11
    app="Noire"
    def __init__(self,root):
        folder=Path(root).resolve(strict=True)
        self.root=(folder/"Data").resolve(strict=True)
        check(self.root.is_relative_to(folder) and (folder/"Noire.exe").is_file(),self.app)
        self.sources={}
        for name in (DB,NORMAL,HDD):self.path(name)

    def index(self):
        idx=0
        for p in sorted(self.root.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in (".pck",".tex",".bin",".movie",".ssa",".dat"):continue
            name=p.relative_to(self.root).as_posix()
            check(not any(c in name for c in "\t\r\n"),name)
            file=self.path(name)
            size=file.stat().st_size
            dlc=int(name.startswith("_DLC/") or "dlc" in p.stem.lower())
            if p.suffix.lower()==".pck":
                with file.open("rb") as f:
                    for i,key,at,n,z in directory(f,size):
                        entry=key.replace("\\","/").lstrip("/")
                        yield idx,f"{name}/{entry}#{i}",name,n,("ZLIB+" if z else "")+str(at),dlc
                        idx+=1
            else:
                yield idx,name,name,size,"0",dlc
                idx+=1

    def profile(self,portraits=True):
        db=self.read(DB)
        check(db[:4]==b"STSC" and words(db,4,2)==(14,4),DB)
        forms,pics={},{}
        for slot,code,label,mesh in [("normal",2,b"Neptune",NORMAL),("hdd",7,b"Purple Heart",HDD)]:
            link=label+b"\0"+mesh[6:-4].encode()+b"\0"
            check(db.count(link)==1,mesh)
            icon=f"Data/Battle/Char/char{code:02}.tex"
            form=dict(mesh=mesh,modelId=code,itemId=Path(mesh).stem,portrait=icon,
                      linkOffset=db.index(link),label=label.decode(),equipment={})
            if code==7:
                for key in ACCESSORIES:
                    stem="Proc/PROC07A_"+key[0]
                    at=db.find(stem.encode()+b"\0")
                    check(at>=0,stem)
                    form["equipment"][key]=dict(archive=PROC+key+".pck",offset=at)
            forms[slot]=form
            if portraits:
                pics[slot]=texture(self.read(icon))
                check(pics[slot].size==(304,224),icon)
        return dict(format=1,app=self.app,game=self.game,database=DB,forms=forms),pics


if __name__=="__main__":
    for row in Noire(sys.argv[1]).index():
        print(*row,sep="\t")

"""Read the PC CAT directory and selected Neptunia U resources without unpacking the game."""
import hashlib
import io
from pathlib import Path
import struct
import sys

SUFFIXES={".cat",".fnm",".ifo",".wmv",".wsb",".wwb",".gxt",".lds",".xai"}
FORMS={"normal":"n00","hdd":"g00"}


def require(ok,where):
    if not ok:
        raise ValueError("CAT · "+str(where))


def words(data,at,n=1):
    require(0<=at<=len(data) and 0<=n<=(len(data)-at)//4,"bounds")
    return struct.unpack_from(f"<{n}I",data,at)


def directory(stream,size,*,ninja=False):
    version,n,_=words(stream.read(12),0,3)
    # Ninja Wars ships header-only placeholders with a single zero-length entry.
    if ninja and size==284 and (version,n)==(1,1):
        block=stream.read(272)
        start,length,key,count=words(block,0,4)
        require((start,length,count)==(256,256,1) and words(block,244,7)==(0,1,key,256,0,256,0),"empty CAT")
        return
    require(version in (1,3) and 1<=n<=256,"CAT")
    table=stream.read(n*16)
    end=12+len(table)
    for start,length,kind,count in zip(*(words(table,n*j*4,n) for j in range(4))):
        require(start>=end and start+length<=size and 0<count<=65536 and 20+count*8<=length,"section")
        end=start+length
        stream.seek(start)
        header=stream.read(20+count*8)
        v,num,key,align,_=words(header,0,5)
        require(v in (0,1) and num==count and key==kind and align in ((16,32,64,256) if ninja else (16,64)),"subdirectory")
        last=len(header)
        for i,(off,num) in enumerate(zip(words(header,20,count),words(header,20+count*4,count))):
            require(last<=off and off+num<=length,"entry")
            last=off+num
            yield kind,i,start+off,num


def dds(pack,slot):
    from PIL import Image
    start,count,size=words(pack,0,3)
    require(size==len(pack) and start==12+4*count and 0<=slot<count,"GXT")
    offsets=words(pack,12,count)+(size-start,)
    a,b=start+offsets[slot],start+offsets[slot+1]
    require(start<=a<b<=size and pack[a:a+4]==b"DDS " and b-a>=128,"DDS")
    h,w=words(pack,a+12,2)
    require(1<=w<=4096 and 1<=h<=4096,"DDS dimensions")
    with Image.open(io.BytesIO(pack[a:b]),formats=["DDS"]) as image:
        return image.convert("RGBA")


class ActionU:
    game=8
    app="NeptuniaU"
    def __init__(self,root):
        self.root=Path(root).resolve(strict=True)
        self.sources={}
        for path in ("Neptunia.exe","Fnames/CharaP.fnm","ui/action/act_face_g00.gxt","cos/n00c00.cat"):
            self.path(path)

    def path(self,name):
        p=(self.root/name).resolve(strict=True)
        require(p.is_relative_to(self.root) and p.is_file(),name)
        return p

    def read(self,name):
        p=self.path(name)
        require(p.stat().st_size<=32*1024**2,name)
        b=p.read_bytes()
        self.sources[name]=dict(archive=name,bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
        return b

    def section_name(self,name,kind,i):
        if kind==0 and name.startswith(("cos/","chara/")):
            return ("body" if name.startswith("cos/") else ("head" if i==0 else "hair"))+".tmd0"
        return {0:"data",1:"texture"}.get(kind,str(kind))

    def index(self):
        idx=0
        for p in sorted(self.root.rglob("*")):
            if p.suffix.lower() not in SUFFIXES or not p.is_file():continue
            name=p.relative_to(self.root).as_posix()
            require(not any(c in name for c in "\t\r\n"),name)
            file=self.path(name)
            size=file.stat().st_size
            dlc=int(name.lower().startswith("dlc/"))
            if p.suffix.lower()==".cat":
                with file.open("rb") as stream:
                    for kind,i,offset,length in directory(stream,size):
                        key=self.section_name(name,kind,i)
                        yield idx,f"{name}/{key}#{i}",name,length,offset,dlc
                        idx+=1
            else:
                yield idx,name,name,size,0,dlc
                idx+=1

    def profile(self,portraits=True):
        table="Fnames/CharaP.fnm"
        raw=self.read(table)
        require(raw[16:24]==b"CHARACOS","CharaP")
        specs,pics={},{}
        for kind,code in FORMS.items():
            body=f"cos/{code}c00.cat"
            head=f"chara/{code}h00.cat"
            icon=f"ui/action/act_face_{code}.gxt"
            offsets=[]
            group=16
            for name,label in ((body,b"CHARACOS"),(head,b"CHARA")):
                require(raw[group:group+32].rstrip(b"\0")==label,name)
                count,=words(raw,group+32)
                require(group+36+count*324<=len(raw),name)
                address,=[at+128 for at in range(group+36,group+36+324*count,324)
                          if raw[at:at+32].rstrip(b"\0")==code.encode() and
                          raw[at+128:at+324].startswith(name.encode()+b"\0")]
                offsets.append(address)
                group+=36+count*324
            specs[kind]=dict(mesh=body,head=head,portrait=icon,modelId=code,itemId=Path(body).stem,
                             fnmOffsets=offsets)
            if portraits:
                sheet=dds(self.read(icon),0)
                require(sheet.size==(512,512),icon)
                # Isolated bust in the lower-left of the battle HUD sheet.
                image=sheet.crop((0,160,300,512))
                rect=image.getchannel("A").getbbox()
                require(rect and rect[0]>0 and rect[2]<300,icon)
                pics[kind]=image.crop(rect)
                specs[kind]["portraitRect"]=[rect[0],rect[1]+160,rect[2],rect[3]+160]
        return dict(format=1,app=self.app,game=self.game,database=table,forms=specs),pics


if __name__=="__main__":
    for row in ActionU(sys.argv[1]).index():
        print(*row,sep="\t")


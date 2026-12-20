"""4 Goddesses Online PC. Plain PAK v3 and cooked game-specific UE4 packages."""
from pathlib import Path
import hashlib
import os
import struct
import subprocess
import sys

TITLE="CyberdimensionNeptunia4GoddessesOnline"
CONTENT=TITLE+"/Content/"
ARCHIVE=CONTENT+"Paks/"+TITLE+"-WindowsNoEditor.pak"
NAME="BluePrint/Text/CharaNameTable.uasset"
DATA="BluePrint/Chara/Table/CharaDataTable.uasset"
ICONS="Town/CharacterIconTeble.uasset"
LARGE_MESH="bg/Maps/map02/map02_stage3_mesh/map02_heri.uasset"


def check(ok,what):
    if not ok:raise ValueError(f"4GO · {what}")


def ii(b,p):
    check(0<=p<=len(b)-4,"offset")
    return struct.unpack_from("<i",b,p)[0]


class Package:
    def __init__(self,b):
        check(len(b)>=185 and b.startswith(b"\xc1\x83\x2a\x9e\xfa\xff\xff\xff"),"UASSET")
        self.raw=b
        self.start=ii(b,24)
        count,p=struct.unpack_from("<ii",b,41)
        self.count,self.table=struct.unpack_from("<ii",b,65)
        check(0<count<=65536 and 185<=p<=self.table<=self.start<len(b)
              and 0<=self.count<=65536 and self.table+28*self.count<=self.start,"package header")
        self.names=[]
        for _ in range(count):
            n=ii(b,p)
            p+=4
            end=p+(n if n>0 else -2*n)
            check(0<abs(n)<=4096 and end+4<=self.table,"FString")
            name=b[p:end].decode("utf8" if n>0 else "utf-16le")
            check(name.endswith("\0") and "\0" not in name[:-1],"name terminator")
            self.names.append(name[:-1])
            p=end+4

    def name(self,index):
        check(0<=index<len(self.names),"FName")
        return self.names[index]

    def ref(self,p):
        def row(index):
            check(-self.count<=index<0,"import")
            return self.table+28*(-1-index)
        r=row(ii(self.raw,p))
        name=self.name(ii(self.raw,r+20))
        package=self.name(ii(self.raw,row(ii(self.raw,r+16))+20))
        check(package.startswith("/Game/") and package.endswith("/"+name),package)
        return package[6:]+".uasset"

    def record(self,key):
        def find(k,start):
            pos=self.raw.find(struct.pack("<ii",self.names.index(k),0),start)
            check(pos>=start,k)
            return pos
        start=find(key,self.start)
        order=[f"n{i:02}" for i in range(8)]+[f"g{i:02}" for i in range(4)]
        other=[self.raw.find(struct.pack("<ii",self.names.index(k),0),self.start) for k in order if k in self.names]
        return start,min((p for p in other if p>start),default=len(self.raw))

    def linked(self,start,end,expected):
        name=self.names.index(expected.rsplit("/",1)[1][:-7])
        for i in range(self.count):
            if ii(self.raw,self.table+28*i+20)!=name:continue
            pos=self.raw.find(struct.pack("<i",-1-i),start,end)
            if pos>=0 and self.ref(pos)==expected:return pos
        raise ValueError(expected)


def texture(b):
    from PIL import Image
    asset=Package(b)
    o=b.find(b"PF_B8G8R8A8\0",asset.start)
    if o>=asset.start+16:
        w,h,depth,bits=struct.unpack_from("<4I",b,o-16)
        n=w*h*4
        check(depth==1 and bits==12 and 0<w<=4096 and 0<h<=4096 and o+44+n<=len(b)
              and struct.unpack_from("<4IQ",b,o+20)==(1,72,n,n,o+44),"BGRA mip")
        return Image.frombytes("RGBA",(w,h),b[o+44:o+44+n],"raw","BGRA")
    o=b.find(b"PF_DXT",asset.start)
    check(o>=asset.start+16 and o+40<=len(b),"Texture2D")
    w,h,depth,bits=struct.unpack_from("<4I",b,o-16)
    codec={b"PF_DXT1\0":1,b"PF_DXT5\0":3}.get(b[o:o+8])
    check(codec and depth==1 and bits==8 and 0<w<=4096 and 0<h<=4096 and w%4==h%4==0,"DXT")
    n=w*h//(2 if codec==1 else 1)
    cooked,flags,size,total,off=struct.unpack_from("<4IQ",b,o+16)
    check(cooked==1 and size==total==n,"mip size")
    if flags==1:
        bulk=struct.unpack_from("<Q",b,169)[0]
        check(bulk>=o+48 and struct.unpack_from("<2I",b,o+40)==(w,h),"bulk mip")
        off+=bulk
    else:check(flags==72 and off==o+40,"mip")
    check(off+n<=len(b),"mip bounds")
    return Image.frombytes("RGBA",(w,h),b[off:off+n],"bcn",codec)


def meshes(key):
    def part(kind,suffix=""):
        name=key+kind+"00"
        return f"pl/{key}/{name}/{name}_00/{name}_00{suffix}.uasset"
    return [part("Cos"),part("Hair"),part("Face","_base00"),part("Face","_nrEye00")]


class FourGO:
    game=13
    app="4GO"

    def __init__(self,root,reader):
        self.root=Path(root).resolve(strict=True)
        self.pak=(self.root/ARCHIVE).resolve(strict=True)
        check(self.pak.is_relative_to(self.root) and (self.root/(TITLE+".exe")).is_file(),TITLE)
        self.sources={}
        with self.pak.open("rb") as f:
            end=f.seek(-44,2)
            tag,version,off,n,sha=struct.unpack("<IIQQ20s",f.read(44))
            check((tag,version)==(0x5a6f12e1,3) and off+n==end and 0<n<=64<<20,"PAK footer")
            f.seek(off)
            check(hashlib.sha1(f.read(n)).digest()==sha,"PAK SHA1")
        proc=subprocess.run([reader,"pak4",self.pak],capture_output=True,timeout=60,
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        check(not proc.returncode,proc.stderr.decode("utf8","replace"))
        self.rows={}
        for line in proc.stdout.decode("utf8").splitlines():
            index,path,pos,size,digest=line.split("\t")
            path=path.removeprefix(CONTENT)
            check(path not in self.rows,path)
            self.rows[path]=(int(index),int(pos),int(size),bytes.fromhex(digest))

    def index(self):
        for path,(i,pos,n,_) in self.rows.items():
            yield i,path+"#"+str(i),ARCHIVE,n,str(pos+53),0
        def scan(folder):
            with os.scandir(folder) as it:
                for e in sorted(it,key=lambda e:e.name):
                    st=e.stat(follow_symlinks=False)
                    if getattr(st,"st_file_attributes",0)&1024 or e.is_symlink():continue
                    if e.is_dir():yield from scan(e.path)
                    elif e.is_file() and not e.name.lower().endswith(".pak"):
                        yield Path(e.path).relative_to(self.root).as_posix(),st.st_size
        for i,(name,size) in enumerate(scan(self.root/CONTENT),len(self.rows)):
            check(not any(c in name for c in "\t\r\n"),name)
            yield i,name,name,size,"0",0

    def read(self,path):
        check(path in self.rows,path)
        index,pos,n,digest=self.rows[path]
        limit=576 if path.startswith('bg/Maps/') and path.endswith('.umap') else 32
        if path in (LARGE_MESH,TITLE+"/AssetRegistry.bin"):limit=64
        check(0<n<=limit<<20 or (n==0 and path=="Engine/Config/BaseEditorLayout.ini"),path)
        with self.pak.open("rb") as f:
            f.seek(pos)
            check(f.read(53)==struct.pack("<QQQI20sBI",0,n,n,0,digest,0,0),path)
            b=f.read(n)
        check(len(b)==n and hashlib.sha1(b).digest()==digest,path+" SHA1")
        self.sources[path]=dict(path=path,archive=ARCHIVE,index=index,offset=pos+53,bytes=n,
                                sha256=hashlib.sha256(b).hexdigest())
        return b

    def characters(self):
        names,data,icons=[Package(self.read(path)) for path in (NAME,DATA,ICONS)]
        labels=("Neptune","Noire","Blanc","Vert","Nepgear","Uni","Rom","Ram",
                "Purple Heart","Black Heart","White Heart","Green Heart")
        for idx in range(8):
            forms={}
            for slot,code in (("normal",idx),("hdd",idx+8)):
                if code>=len(labels):continue
                key=("n" if slot=="normal" else "g")+f"{idx:02}"
                a,z=names.record(key)
                check((labels[code]+"\0").encode() in names.raw[a:z],key)
                start,end=data.record(key)
                paths=meshes(key)
                offsets=[data.linked(start,end,path) for path in paths]
                i,j=icons.record(key)
                check(i+66<=j,key)
                card=icons.ref(i+62)
                check(card==f"UI/Texture/UI_ActCharaIcon{code:02}_00.uasset",card)
                forms[slot]=dict(modelId=code,itemId=key,label=labels[code],mesh=paths[0],meshes=paths,
                                 portrait=card,linkOffset=start,offsets=offsets,scale=1,entries=[])
            yield dict(format=1,app=self.app,game=self.game,database=DATA,playerId=idx,player=labels[idx],forms=forms)

    def person_profile(self,person,pictures=True):
        profile,=[p for p in self.characters() if p["playerId"]==int(person)]
        return profile,{k:texture(self.read(f["portrait"])) for k,f in profile["forms"].items()} if pictures else {}

    def profile(self,portraits=True):
        names,data,icons=[Package(self.read(path)) for path in (NAME,DATA,ICONS)]
        forms={}
        images={}
        for slot,key,label,code,offsets in (
                ("normal","n00","Neptune",0,(312,4671,5538,6537)),
                ("hdd","g00","Purple Heart",8,(312,603,894,1185))):
            a,z=names.record(key)
            check((label+"\0").encode() in names.raw[a:z],label)
            start,end=data.record(key)
            check(start+max(offsets)+4<=end,key)
            paths=[data.ref(start+delta) for delta in offsets]
            check(paths==meshes(key),paths)
            i,j=icons.record(key)
            check(i+66<=j,key)
            card=icons.ref(i+62)
            check(card==f"UI/Texture/UI_ActCharaIcon{code:02}_00.uasset",card)
            forms[slot]=dict(modelId=code,itemId=key,label=label,mesh=paths[0],meshes=paths,
                             portrait=card,linkOffset=start,scale=1,entries=[])
            if portraits:images[slot]=texture(self.read(card))
        return dict(format=1,app=self.app,game=self.game,database=DATA,forms=forms),images


if __name__=="__main__":
    for row in FourGO(*sys.argv[1:]).index():print(*row,sep="\t")

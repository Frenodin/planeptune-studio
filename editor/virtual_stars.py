"""Neptunia Virtual Stars PC (GOG). GDAT ranges by Rust, CSH keys and bounded BILZ payloads."""
import hashlib
import re
from pathlib import Path
import struct
import subprocess
import sys
import zlib

MASTER="masterWin64/"
DB=(1,6918)
# Body, FA001, two colour maps for each, optional wing map and matching portrait.
SETS={
    510:(2283,2288,{"body":2442,"hair":2450,"face":2446,"face_parts":2448},1628),
    550:(2876,2882,{"body":2908,"hair":2915,"face":2911,"face_parts":2913,"weapon":2917},1632),
}
HASHES={2283:0xd157894c,2288:0xd2e3879e,2876:0x350f0d04,2882:0xc547a036,
        2442:0xb7096e53,2446:0xc6004ba8,2448:0xe50f3461,2450:0xce496a05,
        2908:0xa2fa0917,2911:0xb1f0e66c,2913:0x53d83845,2915:0xba3a04c9,2917:0xae740bff,
        1628:0xd5d1d3c7,1632:0xd5d1d3cb}
def check(valid,which):
    if not valid:raise ValueError(f"Virtual Stars · {which}")

def inflate(data,kind,limit):
    check(len(data)>144 and data[:4][::-1].rstrip(b"\0")==kind and data[128:132]==b"BILZ",kind)
    n,m,flag=struct.unpack_from(">III",data,132)
    check(0<n<=limit and m==len(data)-144 and flag in (0,7),"BILZ header")
    if flag==0:
        check(m==n,"BILZ raw size")
        return data[144:]
    z=zlib.decompressobj()
    raw=z.decompress(memoryview(data)[144:],n+1)
    check(len(raw)==n and z.eof and not z.unused_data,"BILZ size")
    return raw

def keys(data,count):
    b=inflate(data,b"csh",12+28*count)
    start=12+16*count
    check(len(b)==12+28*count and struct.unpack_from(">III",b)==(1,2,count),"CSH")
    result=[]
    for i in range(count):
        off=start+12*i
        check(struct.unpack_from(">4I",b,12+16*i)==(off,0x20000002,off+8,0x40000001),"CSH offset")
        path,typ,index=struct.unpack_from(">3I",b,off)
        check(index==i,"CSH index")
        result.append((path,typ))
    return result

def texture(b,card=False):
    from PIL import Image
    check(len(b)>=12,"TEX")
    x,y,fmt,zero=struct.unpack_from("<HHII",b)
    if not card and fmt in (0x9d004912,0xad004a12,0xbd004b12,0xcd004c12):
        # Full BC1 mip chain, including the final sub-4x4 levels.
        levels=fmt>>28
        check(x==y==1<<(levels-1) and not zero and
              len(b)==12+sum(8*max(1,x>>(k+2))**2 for k in range(levels)),"BC1 levels")
        return Image.frombytes("RGBA",(x,y),b[12:12+x*y//2],"bcn",1)
    if not card and fmt==0x1d204112:
        check(zero==0 and 0<x<=4096 and 0<y<=4096 and not (x%4 or y%4) and len(b)==12+x*y,"BC3")
        return Image.frombytes("RGBA",(x,y),b[12:],"bcn",3)
    check(fmt==(0x9d004912 if card else 0x1d004112) and zero==0 and 0<x<=4096 and 0<y<=4096 and not (x%4 or y%4),"BC1")
    n=x*y//2
    if card:check((x,y,len(b))==(344,488,112324),"card")
    else:check(n+12==len(b),"colour texture")
    return Image.frombytes("RGBA",(x,y),b[12:12+n],"bcn",1)

def path_for(code,face=False):
    return f"MODEL/CHARA/C{code:03}/"+("FA001/" if face else "")+f"C{code:03}"+("_FA001" if face else "")+".mdl"

def charhash(i,path):
    # Gx CSH hashes the extensionless path with a different namespace per archive.
    value={1:0x08316f94,2:0x8930fec9,54:0x070b589b,7:0x0e2ecad2,9:0x102de93c}[i]
    for ch in path.removeprefix("MODEL/CHARA/").rsplit(".",1)[0]:
        value=(37*value+ord(ch))&0xffffffff
    return value


def attachment(i,code):
    if i not in (54,9):return None
    stem=f"W{code:04}"
    return ("MODEL/ATTACH/"+stem+"/"+stem+".mdl","MODEL/ATTACH/"+stem+"/TEXTURE/001/weapon_c.dds")


def attachment_hash(i,path):
    value={54:0x06739385,9:0x58727aca}[i]
    for ch in path.removeprefix("MODEL/ATTACH/").rsplit(".",1)[0]:
        value=(37*value+ord(ch))&0xffffffff
    return value


def characters(source):
    raw=source.read(*DB,"gbin")
    check(raw[-64:-60]==b"GBNL" and struct.unpack_from("<II",raw,len(raw)-40)==(10,360),"GBNL")
    at=struct.unpack_from("<I",raw,len(raw)-20)[0]
    for off in range(0,3600,360):
        pid,_,_,normal,hdd=struct.unpack_from("<5H",raw,off+4)
        start=at+struct.unpack_from("<I",raw,off+336)[0]
        name=raw[start:start+96].split(b"\0")[0].decode("utf8")
        check(name and 0<normal<=999 and 0<hdd<=999,"player")
        forms={}
        for slot,code in zip(("normal","hdd"),dict.fromkeys((normal,hdd))):
            i={910:7,920:9}.get(code,54)
            if not (source.root/(MASTER+f"GxArchivedFile{i:03}.dat")).is_file():continue
            icon=1627+code//10-50 if 510<=code<=580 else 1623+code//10 if code<=40 else None
            if icon:source.labels[53,icon]=f"Cards/C{code:03}.tex"
            weapon,=struct.unpack_from("<H",raw,off+(16 if slot=="normal" else 20))
            forms[slot]=dict(modelId=code,itemId=f"C{code:03}",weaponId=weapon,mesh=path_for(code),face=path_for(code,True),
                portrait=source.labels[53,icon] if icon else None,icon=icon,archive=i,linkOffset=off,scale=1,entries=[])
        if forms:yield dict(format=1,app=source.app,game=source.game,database=source.labels[DB],playerId=pid,player=name,forms=forms)


def person_profile(source,person,pictures=True):
    profile,=[p for p in characters(source) if p["playerId"]==int(person)]
    cards={}
    if pictures:
        for slot,form in profile["forms"].items():
            j=form["icon"]
            if j:
                check(source.table(53)[1][j][4]==(0xd5d1d3c7+j-1628 if j>=1628 else 0xd5d10ea4+j-1623),"card")
                cards[slot]=texture(source.read(53,j,"tex"),True).crop((62,38,282,258))
    return profile,cards


def labels():
    result={DB:"GBIN/Neptune/11.gbin"}
    for code,(body,face,tex,icon) in SETS.items():
        for j in (body,face):
            stem=path_for(code,j==face)[:-4]
            for k,ext in enumerate(("mdl","mdc","sskk")):
                result[54,j-k]=stem+"."+ext
        for key,j in tex.items():
            result[54,j]=f"MODEL/CHARA/C{code:03}/TEXTURE/001/{key}_c.dds"
        result[53,icon]=f"Cards/C{code:03}.tex"
    return result

class VirtualStars:
    game=12
    app="VirtualStars"
    def __init__(self,root,reader):
        folder=Path(root).resolve(strict=True)
        self.root=(folder/"resource").resolve(strict=True)
        check(self.root.is_relative_to(folder) and (self.root/"bin/NeptuniaVirtualStars.exe").is_file(),self.app)
        self.reader=reader
        self.sources={}
        self.tables={}
        self.labels=labels()
        self.registered=set()
        self.archives,self.starts,self.groups,self.lookup={},{},{},{}
        total=0
        for p in sorted((self.root/MASTER).glob("GxArchivedFile???.dat")):
            if not p.stem[-3:].isdigit():continue
            i=int(p.stem[-3:])
            name=p.relative_to(self.root).as_posix()
            with self.path(name).open("rb") as f:
                header=f.read(8)
            check(len(header)==8 and header[:4]==b"GDAT","archive header")
            count,=struct.unpack_from("<I",header,4)
            check(0<count<=65536 and i not in self.archives,"archive count")
            self.archives[i]=name
            self.starts[i]=total
            total+=count
        self.count=total

    def path(self,name):
        p=(self.root/name).resolve(strict=True)
        check(p.is_relative_to(self.root) and p.is_file(),name)
        return p

    def table(self,i):
        if i not in self.tables:
            name=MASTER+f"GxArchivedFile{i:03}.dat"
            meta=MASTER+f"GxArchivedTable{i:03}.csh"
            p=self.path(name)
            table=self.path(meta)
            check(table.stat().st_size<=4*1024**2,meta)
            res=subprocess.run([self.reader,"gdat",p],capture_output=True,timeout=60,
                               creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            check(not res.returncode,res.stderr.decode("utf8","replace"))
            rows=[line.split("\t") for line in res.stdout.decode("ascii").splitlines()]
            info=table.read_bytes()
            pairs=keys(info,len(rows))
            self.sources[meta]=dict(archive=meta,bytes=len(info),sha256=hashlib.sha256(info).hexdigest())
            self.tables[i]=name,[(int(pos),int(length),kind,int(n),*pair)
                                 for (pos,length,kind,n),pair in zip(rows,pairs)]
        return self.tables[i]

    def read(self,i,j,kind,anchor=None):
        name,rows=self.table(i)
        check(0<=j<len(rows),(i,j))
        off,n,typ,size,path,fmt=rows[j]
        # The largest Virtual Stars font has 22,802 glyphs and 86,647,752 decoded bytes.
        limit=(96 if kind in ("mdl", "CL3", "ffu") else 32)<<20
        check(typ==(kind or "bin") and n<=limit and size<=limit,(i,j,typ))
        if anchor is not None:check(path==HASHES[anchor],(i,j,"CSH"))
        with self.path(name).open("rb") as f:
            f.seek(off)
            data=f.read(n)
        check(len(data)==n,name)
        if kind in ("txt","xml") or kind=="raw" and fmt==0x6c786150:
            check(size==n,"text size")
            raw=data
        else:
            raw=inflate(data,kind.encode(),size)
        self.sources[i,j]=dict(archive=name,index=j,offset=off,bytes=n,size=size,path=self.labels.get((i,j),f"{path:08x}-{fmt:08x}.{typ}"),
                               csh=f"{path:08x}:{fmt:08x}",sha256=hashlib.sha256(data).hexdigest())
        return raw

    def find(self,i,kind,address):
        if i not in self.archives:
            return
        if i not in self.lookup:
            table={}
            for j,row in enumerate(self.table(i)[1]):
                identity=row[2],row[4]
                table[identity]=None if identity in table else j
            self.lookup[i]=table
        return self.lookup[i].get((kind,address))

    def register(self,i):
        if i not in self.registered:
            from virtual_stars_index import register
            register(self,i)
            self.registered.add(i)

    def label_descriptors(self,i):
        self.register(i)

    def label(self,i,j):
        _,items=self.table(i)
        check(0<=j<len(items),"member index")
        _,_,kind,_,address,form=items[j]
        return self.labels.get((i,j),f"{address:08x}-{form:08x}.{kind}")

    def name(self,i,j):
        return f"{i:03}/{self.label(i,j)}#{j}"

    def resolve(self,archive,name,index,kinds):
        match=re.fullmatch(r"([0-9]{3})/[^#]+#(0|[1-9]\d*)",name)
        check(match,"resource path")
        i,j=map(int,match.groups())
        check(self.archives.get(i)==archive and self.starts[i]+j==index,"archive ID")
        _,rows=self.table(i)
        check(0<=j<len(rows) and rows[j][2] in kinds,"resource type")
        self.register(i)
        if rows[j][2]=="mtsq":
            from gx_sequences import old_name
            if old_name(self,i,j)==name:
                return i,j,None
        check(self.name(i,j)==name,"resource ID")
        return i,j,None

    def index(self):
        for i in (1,53,54):self.path(MASTER+f"GxArchivedFile{i:03}.dat")
        row=0
        for p in sorted((self.root/MASTER).glob("GxArchivedFile???.dat")):
            i=int(p.stem[-3:])
            name,rows=self.table(i)
            self.register(i)
            for j,(pos,n,kind,size,key,fmt) in enumerate(rows):
                path=self.labels.get((i,j),f"{key:08x}-{fmt:08x}.{kind}")
                yield row,f"{i:03}/{path}#{j}",name,n,str(pos),0
                row+=1
        check(row==self.count,"archive count changed")
        for row,name in enumerate(self.loose(),row):
            yield row,name,name,self.path(name).stat().st_size,"0",0

    def loose(self):
        checked=set()
        for p in sorted(self.root.rglob("*")):
            if p.suffix.lower() not in (".usm",".xwb",".xsb",".xgs",".txt"):continue
            name=p.relative_to(self.root).as_posix()
            check(not any(c in name for c in "\t\r\n"),name)
            if p.parent not in checked:
                check(p.parent.resolve(strict=True).is_relative_to(self.root),name)
                checked.add(p.parent)
            check(not p.is_symlink() and p.is_file(),name)
            yield name

    def profile(self,portraits=True):
        profile,faces = person_profile(self,11,portraits)
        profile["heroId"] = profile["playerId"]
        return profile,faces

if __name__=="__main__":
    for row in VirtualStars(*sys.argv[1:]).index():print(*row,sep="\t")

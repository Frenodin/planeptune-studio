"""Read-only PS3 disc profiles, separate from the PC Re;Birth editions."""
from pathlib import Path
import hashlib
import struct
import subprocess
import sys

DISCS={
    14:("BLUS30701","Hyperdimension Neptunia (2010)",1,(1,1001)),
    15:("BLUS30901","Hyperdimension Neptunia mk2",5,(21,95)),
    16:("BLUS31150","Hyperdimension Neptunia Victory",1,(1,71))
}
ORIGINAL=("3D/Unit/0001/Model.PSSG","3D/Unit/1001/0001/model.PSSG")
TEX=("3D/Unit/0001/Tex.PSSG","3D/Unit/1001/0001/Tex001.PSSG")
ATLAS="2D/Battle/Tex001.PSSG"


def check(ok,what):
    if not ok:raise ValueError(f"Neptunia PS3 · {what}")


def title_id(b):
    check(len(b)>=20 and b[:4]==b"\0PSF","PARAM.SFO")
    keys,data,n=struct.unpack_from("<III",b,8)
    check(0<n<=512 and 20+16*n<=keys<data<len(b),"PSF header")
    info={}
    for i in range(n):
        pos,kind,size,cap,at=struct.unpack_from("<HHIII",b,20+i*16)
        stop=b.find(b"\0",keys+pos,data)
        check(stop>=keys+pos and size<=cap and data+at+size<=len(b),"PSF bounds")
        if kind==0x204:
            info[b[keys+pos:stop]]=b[data+at:data+at+size].rstrip(b"\0").decode()
    return info[b"TITLE_ID"],info[b"VERSION"]


def tid(y):
    from PIL import Image
    check(len(y)>=128 and y[:3]==b"TID" and y[3] in (0x87,0x93,0x99),"TID")
    total,offset,n=struct.unpack_from(">3I",y,4)
    w,h,bpp=struct.unpack_from(">3I",y,68)
    length,p=struct.unpack_from(">2I",y,88)
    check(total in (128,len(y)) and 0<w<=4096 and 0<h<=4096 and offset==p==128
          and n==1 and len(y)==128+length,"TID bounds")
    if y[3]==0x87:
        # PS3 expression layers use Morton-order ARGB pixels, X occupies bit zero.
        import numpy as np
        check(length==4*w*h and bpp==32 and w==h and w<=2048 and not (w&(w-1)),"tiled ARGB")
        x=np.arange(w,dtype=np.uint32)
        bits=sum(((x>>i)&1)<<(2*i) for i in range(w.bit_length()-1))
        pixels=np.frombuffer(y,dtype="u1",offset=128).reshape(-1,4)
        return Image.frombytes("RGBA",(w,h),pixels[bits+2*bits[:,None]].tobytes(),"raw","ARGB")
    if y[3]==0x93:
        check(length==4*w*h and bpp==32,"ARGB")
        return Image.frombytes("RGBA",(w,h),y[128:],"raw","ARGB")
    check(y[100:104]==b"1TXD" and length==w*h//2 and w%4==h%4==0,"BC1")
    return Image.frombytes("RGBA",(w,h),y[128:],"bcn",1)


def records(b,width):
    check(len(b)>=64 and b[-64:-60]==b"GBNB","GBNB")
    count,stride=struct.unpack_from(">II",b,len(b)-40)
    start=struct.unpack_from(">I",b,len(b)-20)[0]
    check(0<count<=10000 and width==stride and count*width<=start<=len(b)-64,"GBNB rows")
    return [b[i*width:(i+1)*width] for i in range(count)],b[start:-64]


def be(b,off,kind="I"):
    check(0<=off<=len(b)-struct.calcsize(">"+kind),"field")
    return struct.unpack_from(">"+kind,b,off)[0]


class Disc:
    def __init__(self,root,reader,game=None):
        folder=Path(root).resolve(strict=True)
        choices=[folder] if (folder/"PARAM.SFO").is_file() else [folder/"PS3_GAME"]
        if not (choices[0]/"PARAM.SFO").is_file():
            choices=[p/"PS3_GAME" for p in folder.iterdir() if (p/"PS3_GAME/PARAM.SFO").is_file()]
        check(len(choices)==1,"PS3_GAME")
        self.root=choices[0].resolve(strict=True)
        sfo=(self.root/"PARAM.SFO").resolve(strict=True)
        check(sfo.is_relative_to(folder) and sfo.stat().st_size<=65536,"PARAM.SFO")
        self.app,self.version=title_id(sfo.read_bytes())
        self.game=next((k for k,v in DISCS.items() if v[0]==self.app),None)
        check(self.game and game in (None,self.game),self.app)
        self.reader=reader
        self.tables={}
        self.sources={}
        folder=(self.root/"USRDIR/contents").resolve(strict=True)
        check(folder.is_relative_to(self.root),"USRDIR")
        self.archives={p.stem.lower():p.resolve(strict=True) for p in sorted(folder.glob("*.cpk"))}
        required=("data dungeon effect event graphic interface movie object obj_chara script se sound system"
                  if self.game==14 else "game movie system" if self.game==15 else "game movie sound system")
        check(set(self.archives)==set(required.split()) and all(p.is_relative_to(folder) for p in self.archives.values()),required)

    def invoke(self,archive,*args):
        p=self.archives[archive]
        result=subprocess.run([self.reader,"ps3-cpk",p,*map(str,args)],capture_output=True,timeout=60,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        check(result.returncode==0,p.name+" "+result.stderr.decode("utf8","replace"))
        return result.stdout

    def table(self,archive):
        if archive not in self.tables:
            rows={}
            for line in self.invoke(archive).splitlines():
                index,ident,offset,stored,size,path=line.split(b"\t")
                name=path.decode("cp932")
                check(name not in rows and not any(k in ("",".","..") for k in name.split("/")),name)
                rows[name]=tuple(map(int,(index,ident,offset,stored,size)))
            self.tables[archive]=rows
        return self.tables[archive]

    def index(self):
        for archive,p in self.archives.items():
            for path,(row,ident,offset,stored,size) in self.table(archive).items():
                yield ident,path+"#"+str(row),p.name,size,offset,stored

    def read(self,archive,path):
        table=self.table(archive)
        check(path in table,path)
        row,ident,offset,stored,size=table[path]
        b=self.invoke(archive,row)
        check(len(b)==size,path)
        self._record(archive,path,b)
        return b

    def _record(self,archive,path,b):
        row,ident,offset,stored,size=self.table(archive)[path]
        self.sources[archive,path]=dict(archive=self.archives[archive].relative_to(self.root).as_posix(),
                index=row,id=ident,offset=offset,stored=stored,bytes=size,path=path,sha256=hashlib.sha256(b).hexdigest())

    def read_many(self,archive,paths):
        """Return the same records as read(), sharing a checked TOC per batch."""
        table=self.table(archive)
        batch=[]
        total=0
        for path in paths:
            check(path in table,path)
            size=table[path][-1]
            check(0<size<=(144 if self.game==17 and path.lower().endswith(".tid") else 96)<<20,path)
            if batch and (len(batch)==2048 or total+size>96<<20):
                yield from self._read_batch(archive,batch,total)
                batch=[]
                total=0
            batch.append(path)
            total+=size
        if batch:
            yield from self._read_batch(archive,batch,total)

    def _read_batch(self,archive,batch,total):
        table=self.table(archive)
        buf=self.invoke(archive,",".join(str(table[path][0]) for path in batch))
        check(len(buf)==total,"CPK batch size")
        start=0
        for path in batch:
            end=start+table[path][-1]
            b=buf[start:end]
            self._record(archive,path,b)
            yield path,b
            start=end

    def original_characters(self):
        db="list/main.DAT"
        chars=self.read("data",db)
        text=self.read("data","text/en/main.DAT")
        check(chars.startswith(b"STCM2B") and text.startswith(b"STCM2B"),db)
        pos=be(chars,32)
        check(chars[pos+4:pos+17]==b"GD_ROOT_CHARA",db)
        start=be(chars,pos+36)+16
        assets={k.casefold():k for k in self.table("obj_chara")}
        # ID, name and both atlas cells in the battle HUD, row first.
        for pid,(name,cells) in enumerate((
            ("Neptune",[(0,0),(0,1)]),("Vert",[(0,4),(1,0)]),
            ("Noire",[(1,1),(1,2)]),("Blanc",[(1,3),(1,4)]),
            ("Compa",[(0,3)]),("IF",[(0,2)]),("Gust",[(2,1)]),("Nisa",[(2,0)])),1):
            link=start+232*pid
            check(f"{pid:08}:{name};".encode() in text and be(chars,link)==pid==be(chars,link+200),name)
            forms={}
            for idx,(slot,cell) in enumerate(zip(("normal","hdd"),cells)):
                code=pid+1000*idx
                folder=f"3d/unit/{code:04}/"+("0001/" if idx else "")
                forms[slot]=dict(modelId=code,itemId=pid+20*idx,label=name,mesh=assets[folder+"model.pssg"],
                        tex=assets[folder+("tex001.pssg" if idx else "tex.pssg")],portrait=ATLAS,cell=cell,
                        linkOffset=link,scale=1,entries=[])
            yield dict(format=1,game=self.game,app=self.app,version=self.version,database=db,playerId=pid,player=name,forms=forms)

    def characters(self,preview=False):
        if self.game==14:
            yield from self.original_characters()
            return
        mk=self.game==15
        ps5=self.game==17
        prefix="database_en/" if self.game==16 else "database/"
        system,game=("SYSTEM","GAME2") if ps5 else ("system","game")
        if ps5:
            from rebirth_hero import table as unpack
        else:unpack=records
        def number(b,p,fmt="I"):return struct.unpack_from(("<" if ps5 else ">")+fmt,b,p)[0]
        db=prefix+"stCharaPlayer.gbin"
        players,_=unpack(self.read(system,db),1128 if mk else 1288)
        items,strings=unpack(self.read(system,prefix+"stItem.gbin"),420 if ps5 else 408 if mk else 292)
        by_id={number(r,4):(j,r) for j,r in enumerate(items)}
        for p in players:
            pid=number(p,4,"H")
            if not pid:continue
            name=p[8:44].split(b"\0")[0].decode("cp932")
            forms={}
            for idx,slot in enumerate(("normal","hdd")):
                item=number(p,(180 if mk else 184)+idx*8)
                if not item:continue
                j,r=by_id[item]
                model=number(r,14+2*pid if idx else 12,"H")
                mesh=f"MODEL/CHARA/{model:03}/002.ism2"
                check(model and mesh in self.table(game),mesh)
                label=strings[number(r,8):].split(b"\0")[0].decode("cp932",errors="replace")
                pic="global/face/"+("trans/" if idx else "")+f"{pid:03}.tid"
                forms[slot]=dict(modelId=model,itemId=item,label=label,mesh=mesh,
                    portrait=pic if pic in self.table(system) else None,entries=[],scale=1,linkOffset=j*len(r))
            if preview and "normal" in forms:
                paths={k.lower():k for k in self.table(game)}
                parts=[]
                for kind,offset,filename in (("weapon",-12,"r_weapon"),("accessory",4,"head")):
                    ident=number(p,(180 if mk else 184)+offset)
                    if ident not in by_id:continue
                    r=by_id[ident][1]
                    md=number(r,12,"H")
                    color=number(r,14,"H")
                    root=f"model/{kind}/{md:03}/"
                    path=paths.get(root+filename+".ism2")
                    if path and color and self.table(game)[path][-1]>100:
                        title=strings[number(r,8):].split(b"\0")[0].decode("cp932","replace")
                        parts.append(dict(id=ident,kind=kind,name=title,mesh=path,textureRoot=root+f"texture/{color:03}/"))
                forms["normal"]["outfit"]=parts
                if "hdd" in forms:
                    modules=[]
                    for delta in (-12,12,16,20,24,28):
                        ident=number(p,(180 if mk else 184)+delta)
                        if ident not in by_id:continue
                        r=by_id[ident][1]
                        md=number(r,14+2*pid,"H")
                        color=number(r,(142 if ps5 else 78)+2*pid,"H")
                        kind=number(r,288 if ps5 else 160)
                        if md and color and kind in (0,6,7,8,9,10):
                            label=strings[number(r,8):].split(b"\0")[0].decode("cp932","replace")
                            folder=f"model/{'weapon' if kind==0 else 'processor'}/{md:03}/"
                            modules.append(dict(id=ident,kind=kind,name=label,folder=folder,textureRoot=folder+f"texture/{color:03}/"))
                    forms["hdd"]["modules"]=modules
            if forms:yield dict(format=1,game=self.game,app=self.app,version=self.version,database=db,
                                playerId=pid,player=name,forms=forms)

    def person_profile(self,person,pictures=True):
        profile,=[p for p in self.characters() if p["playerId"]==int(person)]
        icons={}
        if pictures:
            if self.game==14:
                from ps3_mesh import atlas
                icons=atlas(self.read("graphic",ATLAS),{k:v["cell"] for k,v in profile["forms"].items()})
            else:
                if self.game==17:
                    from reverse_ps5 import texture as decode
                else:decode=tid
                for slot,v in profile["forms"].items():
                    if v["portrait"]:icons[slot]=decode(self.read("SYSTEM" if self.game==17 else "system",v["portrait"]))
        return profile,icons

    def profile(self,portraits=True):
        _,_,hero,models=DISCS[self.game]
        forms={}
        photos={}
        original=self.game==14
        mk=self.game==15
        if original:
            db="list/main.DAT"
            chars=self.read("data",db)
            text=self.read("data","text/en/main.DAT")
            check(chars.startswith(b"STCM2B") and text.startswith(b"STCM2B"),db)
            pos=be(chars,32)
            check(chars[pos+4:pos+18]==b"GD_ROOT_CHARA\0",db)
            start=be(chars,pos+36)+16
            if portraits:
                from ps3_mesh import atlas
                photos=atlas(self.read("graphic",ATLAS))
        else:
            prefix="database/" if mk else "database_en/"
            db=prefix+"stCharaPlayer.gbin"
            players,_=records(self.read("system",db),1128 if mk else 1288)
            items,strings=records(self.read("system",prefix+"stItem.gbin"),408 if mk else 292)
            player,=[r for r in players if r[8:44].split(b"\0")[0]==b"Neptune"]
            check(be(player,4,"H")==hero==be(player,48,"H"),"Neptune")
        for idx,(model,slot,label) in enumerate(zip(models,("normal","hdd"),("Neptune","Purple Heart"))):
            if original:
                item=(1,21)[idx]
                link=start+232*item
                check(f"{item:08}:{label};".encode() in text and be(chars,link)==be(chars,link+4)==item
                      and be(chars,link+200)==be(chars,link+204)==model,slot)
                mesh=ORIGINAL[idx]
                icon=ATLAS
            else:
                item=be(player,(180 if mk else 184)+idx*8)
                row,=[r for r in items if be(r,4)==item]
                link=items.index(row)*len(row)
                label=strings[be(row,8):].split(b"\0")[0].decode("cp932")
                check(be(row,12 if not idx else (24 if mk else 16),"H")==model and
                      be(row,14 if not idx else (88 if mk else 80),"H")==1,label)
                mesh=f"MODEL/CHARA/{model:03}/002.ism2"
                icon="global/face/"+("trans/" if idx else "")+f"{hero:03}.tid"
                if portraits:photos[slot]=tid(self.read("system",icon))
            forms[slot]=dict(modelId=model,itemId=item,label=label,mesh=mesh,portrait=icon,
                             linkOffset=link,scale=1,entries=[])
        return dict(format=1,app=self.app,game=self.game,version=self.version,database=db,
                    heroId=hero,forms=forms),photos


if __name__=="__main__":
    game=int(sys.argv[3])
    if game==17:
        from reverse_ps5 import Reverse
        source=Reverse(sys.argv[1],sys.argv[2])
    elif game==19:
        from unlimited_switch import Unlimited
        source=Unlimited(sys.argv[1])
    elif game==18:
        from svs_switch import Switch
        source=Switch(sys.argv[1])
    else:source=Disc(sys.argv[1],sys.argv[2],game)
    for row in source.index():print(*row,sep="\t")

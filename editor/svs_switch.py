"""Read the base Switch release's existing compressed sections in bounded memory."""
from pathlib import Path
import bisect
import hashlib
import re
import struct
import sys
from stand import TOOLS
sys.path.insert(0,str(TOOLS))
import lz4.block
import zstandard
import UnityPy
from game_maker_mesh import geometry as unity_geometry,convert

APP="0100A9001C042000"
AA="Data/StreamingAssets/aa/Switch/"
DB=AA+"database_object_assets_all.bundle"
LEVELS=AA+"database_dbcharalevelup_assets_all.bundle"
ICONS=AA+"interfacecharastatus_assets_all.bundle"
MODELS=[AA+f"chara_quality_low_c{number:04}_assets_all.bundle" for number in (100,110)]
DIGESTS=dict(zip([*MODELS,ICONS,DB],[
    "bdb660fba172f946d210182d8f6f2879e030bfc7a89d8312c457a27b95791590",
    "4d474e57f7bac301c9e5216ac5a1659d7febec0c30b1a9dc04d8903f47c34fa0",
    "19d877b440fd722cc693b29003bce74a96eb6e8ee1ee39b9aedfe28650fa1255",
    "649125f207789ebe6e7d2c5e6492fd2ab93695c6abd195b84bf3d6583b3dedf0"]))
ACTORS={1:("Neptune",100,110),2:("Noire",200,210),3:("Blanc",300,310),4:("Vert",400,410),
        5:("Nepgear",500,510),6:("Uni",600,610),7:("Rom",700,710),8:("Ram",800,810),
        9:("Shanghai Alice",3000,3000),10:("Higurashi",3100,3100),11:("Maho",5504,5505),12:("Anri",5516,5516)}


def model_path(number):
    return AA+f"chara_quality_low_c{number:04}_assets_all.bundle"


ACTOR_DIGESTS={
    LEVELS:"e6c224d8792502cc28bbe4dc0c16373d47683d3747e9f0b0acd89d630d104bb5",
    model_path(200):"bc23e496866e680c958e474cace31005780ecaebbf21af889f54de9a2fe9bfaf",
    model_path(210):"131eead8df73cdc03208de41dcd4eeea12b55c202db8d26d6ab532887c4cd883",
    model_path(300):"48635375150d19a113280034ffbc3bca9d6614be6fcc5ffb72cf6ff10743ff67",
    model_path(310):"5c8d15cd5017bf98d76b0afaf10b6a1052b19b90c37df78b1a06147d81164123",
    model_path(400):"01f8804abe914a39428375644e8a808e9abdab437b026105c381a553f0ba0e5a",
    model_path(410):"fb5b2303cf4a498d468318a90d618065d7dc1546f394f1b511d9c812f53a5c7e",
    model_path(500):"b09a8b039b7c05c717275b174a4934eb08a09c0e151d3b42edaf35055effd6d1",
    model_path(510):"da4a25d4517985373e3c5a67f34c409dfd0024303787a1502c0a950626a6d1b2",
    model_path(600):"00890e3448106aab92feb5bcd78f115f20e6b22e297b7969e685982ec9059d6b",
    model_path(610):"756d5b2663d231ae84627dec859d35928dd22ffc8d60bdcb31ef4b9a09b1c4c2",
    model_path(700):"664efefe11dc47e93456496333d703f6ff68556270992214630b18b0fe8e8a66",
    model_path(710):"62fdf11a9177907438c1553c8c6f3f0db2d2a64ea5315b1eb6dcb4b8f3a90dea",
    model_path(800):"d11977ce32cd847a75add08ab43b18ba834f71af985807dea04b58fb89c87310",
    model_path(810):"3632d470a7dfcb38f075927a81e71bf627896f60d6227e760e9c0304452a7a3c",
    model_path(3000):"62932585e4bb0ddd3b25d4017d20c0debf7ce30d9092586a4e9d4b3602d8dd74",
    model_path(3100):"272b166fd7140d2ef9f03e395f1a59c659412622dc7b96203d63f131adbdf644",
    model_path(5504):"ee75b21e3556a4a0e2bb72f09d1821fb6725ce8f79eaf35865a8cc272e61bcb2",
    model_path(5505):"a845b4e079589f1d7e191c518a8832f397872c6ec0e5be136978c0498971fa51",
    model_path(5516):"5b1d3ed8d3b185d7dfcfcec6dc555008a82544e740cf44a4d6f33ce7625d286f",
}
# Offsets refer to decompressed section data and the v0 RomFS block table.
ORIGIN=22790144
PAGE=16384


from switch_gear_hashes import HASHES as GEAR_HASHES
GEAR_DIGESTS={AA+"attach_"+code+"_assets_all.bundle":digest for code,digest in GEAR_HASHES.items()}


def check(ok,why):
    if not ok:raise ValueError("SvS Switch v0 · "+why)


def payload(f,size):
    sig,count,n,_=struct.unpack("<4sIII",f.read(16))
    check(sig==b"PFS0" and 1<=count<=128 and 0<n<=65536,"PFS0")
    entries=f.read(count*24)
    names=f.read(n)
    base=f.tell()
    check(APP.lower().encode() in names.lower(),APP)
    streams=[]
    last=base
    for off,length,i in struct.iter_unpack("<QQI4x",entries):
        check(i<n and base+off>=last and base+off+length<=size,"PFS0 entry")
        last=base+off+length
        if names[i:].split(b"\0")[0].endswith(b".ncz") and length>4<<30:
            streams.append(base+off)
    check(len(streams)==1,"NCZ")
    f.seek(streams[0]+PAGE)
    check(f.read(16)==b"NCZSECTN"+struct.pack("<Q",3),"NCZSECTN")
    for start,length in [(16384,98304),(114688,6482886656),(6483001344,59080704)]:
        check(struct.unpack("<QQ",f.read(16))==(start,length),"section size")
        f.seek(48,1)
    return f.tell()


def directories(d,f,limit):
    def entry(buf,p,w):
        check(0<=p<=len(buf)-w and p%4==0,"table offset")
        parent=struct.unpack_from("<I",buf,p)[0]
        n=struct.unpack_from("<I",buf,p+w-4)[0]
        check(0<n<=1024 and p+w+n<=len(buf),"name length")
        name=buf[p+w:p+w+n].decode("utf8")
        check(name not in (".","..") and not any(x in name for x in "/\\:\t\r\n\0"),"name")
        return parent,name,p+w+((n+3)&~3)
    p=0
    files={}
    while p<len(f):
        parent,name,nxt=entry(f,p,32)
        pos,length=struct.unpack_from("<QQ",f,p+8)
        seen=set()
        while parent:
            check(parent not in seen and len(seen)<32,"directory cycle")
            seen.add(parent)
            parent,dirname,_=entry(d,parent,24)
            name=dirname+"/"+name
        check(name not in files and length>0 and pos+512+length<=limit,"file size")
        files[name]=(pos+512,length)
        p=nxt
    return files


class Switch:
    game=18
    app=APP
    version="v0"
    def __init__(self,root,reader=None):
        p=Path(root).resolve(strict=True)
        self.loose=(p/DB).is_file()
        if self.loose:
            self.path=p
            self.sources={}
            self.data={}
            self.files={}
            self.version="v0 RomFS"
            for f in sorted((p/"Data/StreamingAssets").rglob("*")):
                if not f.is_file():continue
                check(f.resolve().is_relative_to(p),"RomFS path")
                self.files[f.relative_to(p).as_posix()]=(0,f.stat().st_size)
            # Keep all StreamingAssets ordinals when adding optional startup data.
            for f in sorted((p/"Data").glob("*.assets")):
                if not re.fullmatch(r"(?:globalgamemanagers|resources|sharedassets\d+)\.assets",f.name):
                    continue
                check(f.is_file() and f.resolve().is_relative_to(p),"RomFS path")
                self.files[f.relative_to(p).as_posix()]=(0,f.stat().st_size)
            check(DIGESTS.keys()<=self.files.keys(),"RomFS base files")
            self.preload([DB])
            check(hashlib.sha256(self.data[DB]).hexdigest()==DIGESTS[DB],"RomFS build")
            return
        matches=[p] if p.is_file() else [k for pat in ("*.nsz","*/*.nsz") for k in p.glob(pat) if APP in k.name.upper()]
        check(len(matches)==1,APP)
        self.path=matches[0]
        self.sources={}
        with self.path.open("rb") as f:
            self.pos=payload(f,self.path.stat().st_size)
        self.blocks=[]
        self.data={}
        from donor_switch_index import load,save
        if not load(self):
            self.scan()
            save(self)

    def stream(self):
        f=self.path.open("rb")
        f.seek(self.pos)
        return zstandard.ZstdDecompressor(max_window_size=128<<20).stream_reader(f)

    def scan(self):
        with self.stream() as stream:
            stream.seek(ORIGIN)
            h,_,_,di,ds,_,_,fi,fs,data=struct.unpack("<10Q",stream.read(80))
            check((h,di,ds,fi,fs,data)==(80,11558837220,420,11558847548,186896,512),"RomFS layout")
            pos=98304+6482886656-(8<<20)
            stream.seek(pos)
            tail=stream.read(8<<20)
        marker=struct.pack("<IIQ",0,240,fi+fs)
        t=tail.find(marker)
        check(t>=0 and t+241*PAGE<=len(tail),"block table")
        for i in range(240):
            p=t+PAGE*(1+i)
            j,n,limit=struct.unpack_from("<IIQ",tail,p)
            check(j==i and 0<n<=(PAGE-16)//24,"bucket")
            self.blocks.extend(struct.iter_unpack("<QQII",tail[p+16:p+16+n*24]))
        self.keys=[x[0] for x in self.blocks]+[limit]
        check(self.keys[0]==0 and limit==fi+fs,"extent")
        prev=0
        for (v,o,c,size),w in zip(self.blocks,self.keys[1:]):
            check(v<w and prev<=o and c in (0,3,4099),"block bounds")
            check(not c or (w-v<=65536 and 0<size<=131072),"LZ4 length")
            prev=o+(size if c else w-v)
            check(ORIGIN+prev<=pos+t,"block overflow")
        import io
        self.files=directories(*(self.read(io.BytesIO(tail),p,n,pos) for p,n in [(di,ds),(fi,fs)]),di-52)
        check(len(self.files)==2477 and DIGESTS.keys()<=self.files.keys(),"RomFS files")

    def blocks_for(self,lo,n):
        return range(bisect.bisect_right(self.keys,lo)-1,bisect.bisect_left(self.keys,lo+n))

    def read(self,s,lo,n,base=0):
        check(0<n<=64<<20 and lo>=0 and lo+n<=self.keys[-1],"selection")
        result=bytearray()
        for i in self.blocks_for(lo,n):
            v,o,c,size=self.blocks[i]
            w=self.keys[i+1]
            a,b=max(0,lo-v),min(w-v,lo+n-v)
            pos=ORIGIN+o-base
            check(pos>=0,"offset")
            if c:
                s.seek(pos)
                block=lz4.block.decompress(s.read(size),uncompressed_size=w-v)
                check(len(block)==w-v,"LZ4")
                result.extend(block[a:b])
            else:
                s.seek(pos+a)
                result.extend(s.read(b-a))
        check(len(result)==n,"short read")
        return bytes(result)

    def index(self):
        for i,(name,(pos,size)) in enumerate(self.files.items()):
            if self.loose:
                yield i,name+"#"+str(i),"RomFS v0",size,0,size
                continue
            length=sum(self.blocks[k][3] if self.blocks[k][2] else min(self.keys[k+1],pos+size)-max(pos,self.keys[k])
                       for k in self.blocks_for(pos,size))
            yield i,name+"#"+str(i),"RomFS",size,pos,length

    def preload(self,keys):
        missing=set(keys)-self.data.keys()
        if not missing:return
        check(all(k in self.files and (k in DIGESTS or k in ACTOR_DIGESTS or k in GEAR_DIGESTS) for k in missing),"model selection")
        if self.loose:
            for key in missing:
                path=(self.path/key).resolve(strict=True)
                check(path.is_relative_to(self.path) and 0<path.stat().st_size<=64<<20,key)
                self.data[key]=path.read_bytes()
            return
        with self.stream() as stream:
            for key in sorted(missing,key=self.files.get):
                self.data[key]=self.read(stream,*self.files[key])

    def open(self,name):
        self.preload([name])
        buf=self.data[name]
        digest=hashlib.sha256(buf).hexdigest()
        check(digest==DIGESTS.get(name,ACTOR_DIGESTS.get(name,GEAR_DIGESTS.get(name))),"SHA-256 "+name)
        self.sources[name]=dict(path=name,archive=self.version if self.loose else APP+".nsz",offset=self.files[name][0],
                                bytes=len(buf),index=list(self.files).index(name),sha256=digest)
        return UnityPy.load(buf)

    def container_key(self,name):
        label=name.split("_low_")[1][:5].upper()
        return f"Assets/Project/AppData/Quality/Low/Game/Model/Chara/{label}/Prefab/{label}_001.prefab"

    def characters(self):
        env=self.open(DB)
        db,=[o for k,o in env.container.items() if k.endswith("/DbCharaPlayer.asset")]
        for row in db.deref().read_typetree()["datas_"]:
            pid=row["id_"]
            name,normal,hdd=ACTORS[pid]
            if self.loose and any(model_path(v) not in self.files for v in (normal,hdd)):continue
            forms={}
            for kind,tag,num in (("normal","base",normal),("hdd","trans",hdd)):
                if kind=="hdd" and normal==hdd:continue
                check(row[tag+"_model_num_"]==num and row[tag+"_color_num_"]==1,name)
                mesh=model_path(num)
                icon="Assets/Project/AppData/Game/Interface/Chara/Status_"+row[tag+"_icon_key_name_"]+".png"
                forms[kind]=dict(modelId=num,itemId=1,mesh=mesh,portrait=icon,linkOffset=db.path_id,
                                 scale=1,entries=[list(self.files).index(mesh)])
            yield dict(format=1,app=APP,game=18,version=self.version,playerId=pid,player=name,database=DB,forms=forms)

    def person_profile(self,person,pictures=True):
        pid=int(person)
        self.preload([DB,*([ICONS] if pictures else []),*(model_path(i) for i in ACTORS[pid][1:])])
        profile,=[p for p in self.characters() if p["playerId"]==pid]
        photos={}
        if pictures:
            icons=self.open(ICONS)
            for slot,f in profile["forms"].items():
                refs=[o for k,o in icons.container.items() if k==f["portrait"] and o.type.name=="Texture2D"]
                if refs:photos[slot]=refs[0].read().image.convert("RGBA")
                else:f["portrait"]=None
        return profile,photos

    def profile(self,portraits=True):
        self.preload(DIGESTS)
        env=self.open(DB)
        db,=[o for k,o in env.container.items() if k.endswith("/DbCharaPlayer.asset")]
        player,=[row for row in db.deref().read_typetree()["datas_"] if row["id_"]==1]
        icons=self.open(ICONS) if portraits else None
        forms,photos={},{}
        for j,(kind,tag) in enumerate([("normal","base"),("hdd","trans")]):
            model=player[tag+"_model_num_"]
            icon=player[tag+"_icon_key_name_"]
            check((model,icon,player[tag+"_color_num_"])==[(100,"Nepu",1),(110,"PurpleHeart",1)][j],"Neptune")
            name="Assets/Project/AppData/Game/Interface/Chara/Status_"+icon+".png"
            if portraits:
                texture,=[o for k,o in icons.container.items() if k==name and o.type.name=="Texture2D"]
                photos[kind]=texture.read().image.convert("RGBA")
            forms[kind]=dict(modelId=model,itemId=1,mesh=MODELS[j],portrait=name,linkOffset=db.path_id,
                             scale=1,entries=[list(self.files).index(MODELS[j])])
        return dict(format=1,app=APP,game=18,version=self.version,heroId=1,database=DB,forms=forms),photos


def geometry(source,form):
    return unity_geometry(source,form)


def bind(view,target,form):
    import numpy as np
    from game_maker_mesh import CORE,SOCKETS
    # Switch base hands have different local axes. Match PC rest frames before
    # computing bind poses, keeping the original mesh and vertex influences.
    view["rest"]=view["rest"].copy()
    for i,name in enumerate(view["names"]):
        if name in CORE or name in SOCKETS:
            frame=target[name][1]
            if form["modelId"] in (100,110):
                check(np.linalg.norm(frame[:3,3]-view["rest"][i,:3,3])<.001,name)
                view["rest"][i]=frame
    return convert(view,target)

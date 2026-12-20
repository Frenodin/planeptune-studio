"""Ninja Wars PC · GameData index and pl000 (Purple Heart)."""
from pathlib import Path
import io, hashlib, os, stat, sys, struct
from action_u import ActionU, require, directory, words, dds

TITLE="Neptunia x SENRAN KAGURA Ninja Wars"
TYPES=set("cat lds tmd2 bin tch tsc tmo2 btmv tdemopkg tcm tactpkg tadjpkg tcmbpkg acb usm adf awb fbin ttb ttex tadjdbpkg acf tshd".split())
LINK="binary/CharaModelConnecter.bin"
ADF="mdl/mdl.adf"
FACE="mot/facial/pl000_face.tmo2"
BODY="mdl/tmd/pl000_cos00_00.tmd2"
UI="ui/en/swap/"


def catalog(raw):
    count,groups=words(raw,0,2)
    require(0<groups<=count<=100000,"ADF")
    pos=8
    entries={}
    for i in range(count):
        ref,fmt,n=words(raw,pos,3)
        pos+=12
        require(0<n<=512 and pos+n<=len(raw),"ADF path")
        name=raw[pos:pos+n].decode("ascii")
        entries.setdefault(name,[]).append(dict(ref=ref,offset=pos,row=i))
        pos+=n
    for _ in range(groups):
        key,n=words(raw,pos,2)
        require(0<n<=1024 and pos+8+n*8<=len(raw),"ADF group")
        pos+=8+n*8
    require(pos==len(raw),"ADF size")
    return entries


def connection(raw,player=0):
    count,key,parts,offset=words(raw,0,4)
    require(count==34 and parts==5 and offset==0,"CharaModelConnecter")
    require(0<=player<10,"player")
    _,count_parts,start=words(raw,4+player*12,3)
    require(count_parts>=3 and 4+count*12+start+3*116<=len(raw),"player model")
    rows={}
    for i,(label,kind,stem) in enumerate([("mesh","body","cos"),("head","head","face"),("hair","hair","hair")]):
        pos=4+count*12+start+i*116
        code,role,_,socket=struct.unpack_from("<32s32sI32s",raw,pos)
        code=code.split(b"\0")[0].decode("ascii")
        require(code==f"pl{player:03}_"+stem+"00_00" and role.split(b"\0")[0]==("character_"+kind).encode()
                and (not i or socket.startswith(b"head\0")),label)
        rows[label]=dict(stem=code,offset=pos)
    return rows


class NinjaWars(ActionU):
    game=10
    app="1836860"
    def __init__(self,root):
        folder=Path(root).resolve(strict=True)
        self.root=folder if folder.name.lower()=="gamedata" else (folder/"GameData").resolve(strict=True)
        self.sources={}
        require(self.root.is_relative_to(folder),TITLE)
        self.path(TITLE+".exe")
        p=self.path("steam_appid.txt")
        require(p.stat().st_size<=128 and p.read_text("utf-8-sig").strip()==self.app,TITLE)
        for file in (LINK,ADF,BODY,FACE):self.path(file)

    def _files(self):
        # Windows directory entries already contain file sizes. Walking the
        # full absolute path of every loose image and voice file repeatedly
        # takes far longer than reading the actual CAT directories.
        pending=[self.root]
        while pending:
            folder=pending.pop()
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        meta=entry.stat(follow_symlinks=False)
                        if getattr(meta,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
                            continue
                        pending.append(Path(entry.path))
                        continue
                    suffix=entry.name.rpartition(".")[2].lower()
                    if suffix not in TYPES or not entry.is_file():continue
                    path=Path(entry.path)
                    meta=entry.stat(follow_symlinks=False)
                    if entry.is_symlink() or getattr(meta,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        meta=self.path(path.relative_to(self.root)).stat()
                    yield path,meta.st_size

    def index(self):
        idx=0
        for p,size in sorted(self._files()):
            ext=p.suffix.lower()[1:]
            if ext not in TYPES:continue
            name=p.relative_to(self.root).as_posix()
            require(not any(c in name for c in "\t\r\n"),name)
            dlc=int("dlc" in name.lower())
            if ext=="cat":
                with self.path(name).open("rb") as stream:
                    for k,i,at,n in directory(stream,size,ninja=True):
                        yield idx,f"{name}/{k}#{i}",name,n,at,dlc
                        idx+=1
                if size!=284:continue
            yield idx,name,name,size,0,dlc
            idx+=1

    def profile(self,portraits=True):
        entries=catalog(self.read(ADF))
        link=self.path(LINK)
        with link.open("rb") as stream:
            # First record is the playable character. Hash the whole file in chunks.
            rows=connection(stream.read(992))
            stream.seek(0)
            self.sources[LINK]=dict(archive=LINK,bytes=link.stat().st_size,sha256=hashlib.file_digest(stream,"sha256").hexdigest())
        spec=dict(modelId="pl000",itemId=rows["mesh"]["stem"],records=rows,facial=FACE)
        for label,row in rows.items():
            for field,path in [(label,"mdl/tmd/"+row["stem"]+".tmd2"),(label+"Tex","mdl/tex/"+row["stem"]+".lds")]:
                require(path in entries,path)
                spec[field]=path
                row[field]=entries[path][0]
        pics={}
        media={}
        if portraits:
            for slot,name,dim in [("normal","chara11",(1360,1080)),("hdd","action_default_face00",(216,216))]:
                path=UI+name+".cat"
                b=self.read(path)
                (at,n),=[(at,n) for k,i,at,n in directory(io.BytesIO(b),len(b),ninja=True) if (k,i)==(6,1)]
                im=dds(b[at:at+n],0)
                require(im.size==dim and im.getbbox(),name)
                x,y,r,t=im.getbbox()
                if slot=="normal":
                    # Match the HUD bust crop, retaining the complete head.
                    t=min(t,y+int((t-y)*.57))
                    x,y,r,_=im.crop((0,0,r,t)).getbbox()
                pics[slot]=im.crop((x,y,r,t))
                media[slot]=dict(archive=path,offset=at,length=n,rect=[x,y,r,t])
        return dict(format=1,app=self.app,game=self.game,database=LINK,forms={"hdd":spec},
                    portraits=media,normalModel="SvS #1"),pics


if __name__=="__main__":
    for row in NinjaWars(sys.argv[1]).index():
        print(*row,sep="\t")

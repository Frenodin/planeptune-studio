"""PPSA02721 · base edition, no dependency on the PC Re;Birth games."""
import json
import struct
from pathlib import Path
from ps3_disc import Disc
from rebirth_hero import table,unique
from rebirth_ism import parse
from rebirth_rig import convert
from PIL import Image


def check(ok,reason):
    if not ok:raise ValueError("ReVerse · "+reason)


def texture(b):
    if b[:4]==b"TID\x93":
        from ps3_disc import tid
        return tid(b)
    if b[:4] in (b"TID\x94",b"TID\x9c"):
        from rebirth_tid import texture as tiled
        return tiled(b)
    check(len(b)>=128 and b[:4] in (b'TID\x91',b'TID\x92',b'TID\x99'),"TID")
    order="<" if b[3]==0x92 else ">"
    w,h=struct.unpack_from(order+"II",b,68)
    check(struct.unpack_from(order+"III",b,4)==(len(b),128,1) and 0<w<=4096 and 0<h<=4096 and
          struct.unpack_from(order+"II",b,88)==(len(b)-128,128),"TID size")
    if b[3] in (0x91,0x92) and b[100:104]!=b"1TXD":
        check(len(b)==128+4*w*h,"RGBA")
        im=Image.frombytes("RGBA",(w,h),b[128:])
        # HUD portraits in SvS use a square. Preserve the aspect and centre the face.
        side=min(w,h)
        return im.crop(((w-side)//2,0,(w+side)//2,side))
    check(b[100:104]==b"1TXD" and len(b)==128+((w+3)//4)*((h+3)//4)*8,"DXT1")
    im=Image.frombytes("RGBA",(w,h),b[128:],"bcn",1)
    im.thumbnail((2048,2048),Image.Resampling.LANCZOS)
    return im


class Reverse(Disc):
    game=17
    app="PPSA02721"
    def __init__(self,root,reader):
        self.root=Path(root)
        if not (self.root/"sce_sys/param.json").is_file():
            self.root=unique(p.parent.parent for p in self.root.glob("*/sce_sys/param.json")
                             if json.loads(p.read_bytes())["titleId"]==self.app)
        meta=json.loads((self.root/"sce_sys/param.json").read_bytes())
        self.version=meta["contentVersion"]
        check(meta["titleId"]==self.app and self.version=="01.000.000",self.app)
        self.archives={k:self.root/"CONTENTS"/(k+".cpk") for k in ("GAME","GAME2","MOVIE","SOUND","SYSTEM")}
        self.reader=reader
        self.tables={}
        self.sources={}

    def profile(self,portraits=True):
        db="database/stCharaPlayer.gbin"
        rows,_=table(self.read("SYSTEM",db),1288)
        row=unique(r for r in rows if r[4:6]==b"\x01\0" and r[8:44].split(b"\0")[0]==b"Neptune")
        def read(b,p,code="I"):return struct.unpack_from("<"+code,b,p)[0]
        check(read(row,4,"H")==read(row,48,"H")==1,"Neptune")
        items,strings=table(self.read("SYSTEM","database/stItem.gbin"),420)
        forms,icons={},{}
        for j,kind in enumerate(("normal","hdd")):
            item=read(row,184+8*j)
            r=unique(r for r in items if read(r,4)==item)
            model=read(r,16 if j else 12,"H")
            label=strings[read(r,8):].split(b"\0")[0].decode("cp932")
            check((item,model,label)==((2801,5,"Parka One-Piece"),(4007,315,"Purple C"))[j],label)
            pic="global/face/"+("trans/" if j else "")+"001.tid"
            if portraits:icons[kind]=texture(self.read("SYSTEM",pic))
            forms[kind]=dict(modelId=model,itemId=item,label=label,mesh=f"MODEL/CHARA/{model:03}/002.ism2",
                         portrait=pic,entries=[],scale=1,linkOffset=items.index(r)*420)
        return dict(format=1,game=self.game,app=self.app,version=self.version,database=db,heroId=1,forms=forms),icons


def geometry(source,form):
    import numpy as np
    def load(path):
        data=source.read("GAME2",path)
        form["entries"].append(source.sources["GAME2",path]["index"])
        return data
    path=form["mesh"]
    v=parse(load(path),reverse=True)
    # Skin and clothing share the body map in both default outfits.
    parts=v["parts"]
    for part in ("skin","lambert1"):
        if part in parts:parts["body"]=np.concatenate([parts["body"],parts.pop(part)])
    prefix=path.rsplit("/",1)[0]+f"/TEXTURE/{form.get('textureSet',1):03}/"
    files={p[len(prefix):].lower():p for p in source.table("GAME2") if p.startswith(prefix)}
    maps={k+"_c":texture(load(files[("case" if k=="case1" else k)+"_c.tid"])) for k in parts}
    form.update(vertices=len(v["vertices"]),triangles=sum(map(len,parts.values())),textures={k:list(t.size) for k,t in maps.items()})
    return v,maps


def bind(view,target,form):
    return convert(view,target)

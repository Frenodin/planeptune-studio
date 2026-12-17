"""Read the PC Re;Birth item tables in place. Resolve exact DLC first, then base."""
import base64
import io
import json
import re
import sys
from pathlib import Path
from struct import unpack_from

from rebirth import Install
from rebirth_hero import table


def find(source,archive,name):
    matches=source.entries.get(name,())
    for local in (True,False):
        candidates=[m for m in matches if (m.archive==archive if local else not m.dlc)]
        if candidates:return candidates[0] if len(candidates)==1 else None


def records(source,entry):
    if source.game not in (1,2,3) or not re.fullmatch(r"database/stitem\d*\.gbin",entry.name,re.I):
        raise ValueError(entry.name)
    if entry.size>32<<20:raise ValueError("GBNL · 32 MB")
    rows,strings=table(source.read(entry),292)
    def label(offset):
        if offset>=len(strings):return ""
        return strings[offset:offset+4096].partition(b"\0")[0].decode("cp932","replace").strip()
    for pos,row in enumerate(rows):
        v=unpack_from("<73I",row)
        ident,kind=v[1],v[40]
        title=label(v[2])
        if not ident or not title or "<BLANK>" in title:continue
        model,colour=v[3]&65535,v[3]>>16
        mesh=None
        if model and colour and kind in (0,3,4):
            folder,names={0:("weapon",("r_weapon","l_weapon")),3:("chara",("002",)),
                          4:("accessory",("head","equip_06"))}[kind]
            for part in names:
                mesh=find(source,entry.archive,f"model/{folder}/{model:03}/{part}.ism2")
                if mesh and mesh.size>100:break
                mesh=None
        # Field 164 selects a 1-based cell after the atlas's controller glyph row.
        # Field 286 is unrelated to picture/item and can collide with figurines.
        icon=v[41]&65535
        yield dict(id=ident,name=title,description=label(v[-1]),kind=kind,limit=v[41]>>16,
                   buy=v[42],sell=v[43],owners=[i+1 for i in range(32) if v[39]&(1<<i)],
                   archive=entry.archive,table=entry.name,record=entry.index,ordinal=pos,dlc=entry.dlc,
                   mesh=mesh.name if mesh else None,meshId=mesh.index if mesh else None,
                   meshArchive=mesh.archive if mesh else None,colour=colour if mesh else None,
                   icon=icon)


def collection(source):
    for name,entries in source.entries.items():
        if re.fullmatch(r"database/stitem\d*\.gbin",name,re.I):
            for entry in entries:yield from records(source,entry)


def model(source,item):
    from donor_model import ism
    if not item["mesh"]:raise ValueError(item["name"])
    return ism(source,item["meshArchive"],item["mesh"],item["meshId"],
               variant=item["colour"],override=item["archive"])


def preview(root,cli,asset):
    _,game,ordinal,encoded,path=asset.split("/",4)
    source=Install(cli,root)
    if source.game!=int(game):raise ValueError("Game ID")
    entry=source.choose(path,base64.urlsafe_b64decode(encoded).decode("utf8"))
    item=next(i for i in records(source,entry) if i["ordinal"]==int(ordinal))
    return model(source,item)


def icons(source,items):
    from rebirth_tid import texture
    entry=find(source,None,"window/icon01.tid")
    if not entry or entry.size>8<<20:return {}
    try:
        atlas=texture(source.read(entry))
    except (ValueError,OSError,IndexError):
        return {}
    if atlas.size!=(1024,512):return {}
    result={}
    for code in sorted({i["icon"] for i in items if 1<=i["icon"]<=64}):
        row,col=divmod(code-1,32)
        x,y=col*32,(row+1)*32
        tile=atlas.crop((x,y,x+32,y+32))
        if not tile.getbbox():continue
        buf=io.BytesIO()
        tile.save(buf,"PNG")
        result[str(code)]=base64.b64encode(buf.getvalue()).decode("ascii")
    return result


def thumbnail(source,item):
    from enemy_portraits import render
    scene=model(source,item)
    if sum(len(p["indices"]) for m in scene["meshes"] for p in m["parts"])>2000000:
        raise ValueError("Thumbnail · geometry limit")
    image=render(scene)
    stream=io.BytesIO()
    image.save(stream,"PNG")
    return base64.b64encode(stream.getvalue()).decode("ascii")


def serve(source,commands,output):
    items=list(collection(source))
    print(json.dumps(dict(items=items,icons=icons(source,items)),separators=(",",":")),file=output,flush=True)
    by_row={(i["archive"],i["table"],i["ordinal"]):i for i in items}
    for line in commands:
        try:
            q=json.loads(line)
            item=by_row[q["archive"],q["name"],int(q["index"])]
            result=dict(png=thumbnail(source,item))
        except Exception as error:
            result=dict(error=str(error)[:512] or type(error).__name__)
        print(json.dumps(result),file=output,flush=True)


if __name__=="__main__":
    serve(Install(Path(sys.argv[2]),Path(sys.argv[1])),sys.stdin.buffer,sys.stdout)

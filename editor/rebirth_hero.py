"""Follow PC GBNL player -> equipped item -> mesh and texture references."""
from struct import unpack_from
from rebirth_tid import texture


def table(data, stride):
    if len(data)<64 or data[-64:-60]!=b"GBNL":
        raise ValueError("Expected GBNL")
    count, width, _, end, _, strings=unpack_from("<6I", data, len(data)-40)
    if not (width==stride and 0<count<=100000 and count*width<=end<=strings<=len(data)-64):
        raise ValueError("Invalid GBNL layout")
    return [data[i*width:(i+1)*width] for i in range(count)],data[strings:-64]


def unique(rows):
    matches=list(rows)
    if len(matches)!=1:
        raise ValueError(f"Expected one GBNL record, got {len(matches)}")
    return matches[0]


def neptune(source, preview=None):
    if source.app=="571530":
        from sega_hard_girls import neptune as shg_neptune
        return shg_neptune(source,preview)
    if source.app=="460120":
        from megadimension import neptune as vii_neptune
        return vii_neptune(source,preview)
    records=[]
    def load(name):
        record=source.choose(name)
        data=source.read(record)
        records.append(source.provenance(record,data))
        return data
    extra=4 if source.game==3 else 0
    players,_=table(load("database/stcharaplayer.gbin"),1308 if extra else 1288)
    items,strings=table(load("database/stitem.gbin"),292)
    player=unique(p for p in players if p[8+extra:44+extra].partition(b"\0")[0]==b"Neptune")
    hero=unpack_from("<H",player,4+extra)[0]
    portrait=unpack_from("<H",player,48+extra)[0]
    if hero!=1 or portrait!=1:
        raise ValueError("Unrecognized Neptune profile")
    forms={}
    for hdd in (False,True):
        kind="hdd" if hdd else "normal"
        item_id=unpack_from("<I",player,(192 if hdd else 184)+extra)[0]
        item=unique(r for r in items if unpack_from("<I",r,4)[0]==item_id)
        pos=unpack_from("<I",item,8)[0]
        label=strings[pos:strings.index(0,pos)].decode("cp932")
        model=unpack_from("<H",item,16 if hdd else 12)[0]
        variant=unpack_from("<H",item,80 if hdd else 14)[0]
        expected=[(5,315),(5,315),(1,301)][source.game-1][int(hdd)]
        if model!=expected or variant!=1 or unpack_from("<H",item,160)[0]!=(5 if hdd else 3):
            raise ValueError("Unknown PC outfit or processor")
        root=f"model/chara/{model:03}/"
        prefix=root+f"texture/{variant:03}/"
        picture="picture/chara/"+("trans/" if hdd else "")+f"{portrait:03}.tid"
        mesh=root+"002.ism2"
        geometry=load(mesh)
        if geometry[:4]!=b"ISM2" or unpack_from("<I",geometry,16)[0]!=len(geometry):
            raise ValueError(f"Invalid mesh {mesh}")
        textures={}
        for name in sorted(k for k in source.entries if k.startswith(prefix) and k.endswith(".tid")):
            image=texture(load(name))
            textures[name[len(prefix):-4]]=image
        face=texture(load(picture))
        if preview:
            preview(kind,face,textures)
        forms[kind]=dict(itemId=item_id,item=label,modelId=model,mesh=mesh,portrait=picture,
                         textureSet=variant,textureRoot=prefix,
                         textures={k:list(v.size) for k,v in textures.items()})
    return dict(format=1,app=source.app,game=source.game,playerId=hero,player="Neptune",
                forms=forms,sources=records)

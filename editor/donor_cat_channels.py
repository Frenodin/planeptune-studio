"""Material animations and sampled lip movement stored alongside Tamsoft TMO0."""
from collections import defaultdict
import base64
import re
import struct
import numpy as np
from action_u import words
from donor_legacy_model import check,_identity,_records
from donor_structured import fields,record
from import_motion import packed


def lip(name):
    return re.fullmatch(r"(?:lipsync/lipsync_mp(?:en)?|adv/lipsync_mp(?:_l)?)\.cat/9#\d+",name)


def material(name):
    return ".cat/6#" in name


def _bytes(source,archive,name,index):
    _identity(source,archive,name,index)
    _,_,n,p=_records(source)[index]
    check(8<=n<=8<<20,"CAT animation size")
    with source.path(archive).open("rb") as f:
        f.seek(p)
        raw=f.read(n)
        check(len(raw)==n,"CAT animation")
        return raw


def _lips(raw):
    # Both original language banks store 120 bytes per second. The older
    # English bank says two channels, with a zero block alignment. There is
    # still one byte per sample time, as specified by byteRate and chunk size.
    check(len(raw)>=45 and raw[:4]==b"RRRR" and raw[8:16]==b"WAVEfmt " and raw[36:40]==b"data",
          "RRRR header")
    size,fmt,channels,rate,byte_rate,align,bits=struct.unpack_from("<IHHIIHH",raw,16)
    check(words(raw,4)[0]==len(raw)==44+words(raw,40)[0] and
          (size,fmt,rate,byte_rate,bits)==(16,1,120,120,8) and (channels,align) in ((1,1),(2,0))
          and len(raw)<=44+65536,"RRRR samples")
    return np.frombuffer(raw,"u1",offset=44),channels


def _material(raw):
    frames,slots,loop=struct.unpack_from("<fHH",raw)
    check(frames.is_integer() and 2<=frames<=7200 and 1<=slots<=256 and loop in (0,1)
          and len(raw)==8+16*frames*slots,"material header")
    frames=int(frames)
    samples=np.frombuffer(raw,"<f4",offset=8).reshape(-1,4)
    indices=samples[:,0].view("<u4")
    # Some files reserve space for all material IDs but write a tightly
    # packed sequence of only the animated slots, followed by zero padding.
    first=np.flatnonzero(indices[1:slots+1]<=indices[:slots])
    count=int(first[0])+1 if len(first) else slots
    ids=indices[:count]
    size=frames*count
    check(ids[-1]<4096 and np.array_equal(indices[:size],np.tile(ids,frames)) and
          not samples[size:].view("<u4").any(),"material IDs")
    values=samples[:size].reshape(frames,count,4)[:,:,1:]
    check(np.isfinite(values).all() and np.abs(values).max()<100000,"material values")
    return ids.tolist(),values,slots,loop


def _names(source,archive):
    from donor_legacy_motion import _cat_names
    table=getattr(source,"_cat_animation_index",None)
    if table is None:
        table=source._cat_animation_index=defaultdict(list)
        for i,(arc,k,n,p) in _records(source).items():
            if ".cat/" in k and k.partition("#")[0].endswith(("/2","/6","/data")):
                table[arc].append((i,k,p,n))
    cache=getattr(source,"_cat_animation_pairs",None)
    if cache is None:cache=source._cat_animation_pairs={}
    if archive not in cache:
        labels=_cat_names(source,archive)
        motions=defaultdict(list)
        layers=defaultdict(list)
        models=[]
        for i,k,p,n in table[archive]:
            kind,number=k.rsplit("/",1)[1].split("#")
            tag=labels.get((0 if kind=="data" else int(kind),int(number)),"")
            if not tag:continue
            if kind=="data":models.append((i,k,tag,p))
            else:
                role=re.sub(r"_(?:MAT|MOT)$","",tag)
                (motions if kind=="2" else layers)[role].append((i,k))
        pairs={}
        for tag,group in layers.items():
            for a,b in zip(motions.get(tag,()),group):
                pairs[a[1]]=b
                pairs[b[1]]=a
        cache[archive]=labels,models,pairs
    return cache[archive]


def _layer(source,archive,name,index):
    ids,values,_,loop=_material(_bytes(source,archive,name,index))
    return ids,values,loop


def _match(source,archive,name,ids,values):
    from donor_legacy_motion import _select,_keys,_bytes as motion_bytes
    from donor_legacy_rig import plan
    labels,models,pairs=_names(source,archive)
    title=labels.get((6,int(name.rsplit("#",1)[1])),name)
    selected=None
    motion=None
    if name in pairs:
        i,path=pairs[name]
        if _keys(motion_bytes(source,archive,path,i)):
            clip,members,tag,_=_select(source,archive,path,i,None)
            parts=plan(source,archive,path,clip,tag)
            if len(parts)==1:
                selected=parts[0].rig.name
                if clip.last+1==len(values):motion=i,path
    active=[j for j,slot in enumerate(ids) if (values[:,j]!=(0,0,1)).any()]
    highest=max((ids[j] for j in active),default=min(ids))
    choices=[]
    with source.path(archive).open("rb") as f:
        for i,key,tag,p in models:
            base=tag.removesuffix("_MDL")
            exact=title==base or title.startswith(base+"_")
            if not exact and key!=selected:continue
            f.seek(p)
            h=f.read(88)
            if not h.startswith(b"tmd0"):continue
            count,_,draws=words(h,76,3)
            # Some revisions remove a material that was constant at (0,0,1).
            # A single shared material can also have independent draw layers.
            if highest<count or count==1 and key==selected and motion and ids==list(range(draws)):
                score=(key==selected,len(base),count==max(ids)+1)
                choices.append((score,(i,key)))
    if not choices:return title,None,None
    best=max(choices,key=lambda c:c[0])[1]
    return title,best,motion if best[1]==selected else None


def _channel(index,name,start,rate,values):
    from donor_legacy_motion import _channel as line
    times=np.arange(len(values))/rate
    y=values[:,None]
    return line(index,name,12,start,times,y,y)


def describe(source,archive,name,index,member=None):
    raw=_bytes(source,archive,name,index)
    model=None
    skeleton=""
    if lip(name):
        values,_=_lips(raw)
        title=name.rsplit("/",2)[-2]+" · "+name.rsplit("#",1)[1]
        rows=[_channel(0,"RRRR",44,120,values)]
        rate=120
        count=1
    else:
        ids,values,_,_=_material(raw)
        title,target,_=_match(source,archive,name,ids,values)
        rows=[_channel(i,f"{slot} · {tag}",12+16*i+4*j,60,values[:,i,j])
              for i,slot in enumerate(ids) for j,tag in enumerate(("U","V","Alpha"))]
        if target:
            model=name
            skeleton=target[1]
        rate=60
        count=len(ids)
    check(member in (None,title),"CAT motion member")
    return dict(members=[title],member=title,tracks=count,frames=len(values),step=1/rate,
                seconds=len(values)/rate,channels=rows,model=model,skeleton=skeleton)


def _draw_layers(source,archive,model,mesh,ids):
    """Keep palette-split indices for repeated draws with separate fades."""
    from donor_legacy_tmd import _load
    raw,_=_load(source,archive,model)
    w=words(raw,0,40)
    check(w[19]==1 and w[21]==len(ids)==w[17] and ids==list(range(w[21])),"material draw IDs")
    draws=[v & 4095 for v in np.frombuffer(raw,"<u2",w[13],w[12]).tolist() if v>>12==3]
    palettes=[v & 4095 for v in np.frombuffer(raw,"<u2",w[13],w[12]).tolist() if v>>12==4]
    check(draws==palettes==ids,"material draw order")
    source_part,=mesh["parts"]
    faces=base64.b64decode(source_part["indices"])
    layers=[]
    start=0
    for i in ids:
        end=start+12*(words(raw,w[20]+8*i)[0]&65535)
        check(start<end<=len(faces),"material draw range")
        layer=dict(source_part,sourcePart=source_part["sourcePart"]+f" · Draw {i}",
                   indices=base64.b64encode(faces[start:end]).decode("ascii"))
        layers.append(layer)
        start=end
    check(start==len(faces),"material draw size")
    mesh["parts"]=layers


def _attach(scene,ids,values,loop,source=None,archive=None,model=None):
    imported=scene["animation"]["imported"]
    mesh,=scene["meshes"]
    if source and len(mesh["parts"])==1 and len(ids)>1 and (values[:,1:]!=(0,0,1)).any():
        _draw_layers(source,archive,model,mesh,ids)
        layers=ids
    else:
        layers=[]
        for part in mesh["parts"]:
            label=re.search(r"TMD0 \[(\d+)\]",part["sourcePart"])
            check(label,"TMD0 material")
            layers.append(int(label[1]))
    check(0<len(layers)<=256 and imported["frames"]==len(values),"material animation extent")
    channels=np.zeros((len(values),len(layers),3),"<f4")
    channels[:,:,2]=1.
    seen=set()
    for j,slot in enumerate(layers):
        if slot in ids:
            channels[:,j]=values[:,ids.index(slot)]
            seen.add(slot)
    check(seen,"material bindings")
    unused=[slot for j,slot in enumerate(ids) if slot not in seen and (values[:,j]!=(0,0,1)).any()]
    if unused:
        # TITLE_MAIN binds two more texture passes without issuing a draw.
        # Keep their keys in the graph and never apply them to another part.
        from donor_legacy_tmd import _draws,_load
        raw,_=_load(source,archive,model)
        _,_,draws,bindings=_draws(raw,words(raw,0,40),False)
        check(all(slot in bindings and slot not in draws for slot in unused),"material draw target")
        imported.setdefault("missingChannels",[]).extend(f"MAT [{slot}]" for slot in unused)
    imported.update(materialTracks=len(layers),materialValues=packed(channels),materialLoop=bool(loop))
    return scene


def attach_to_motion(source,archive,name,scene):
    if source.game not in (8,9) or not name.startswith("ui/"):return scene
    pair=_names(source,archive)[2].get(name)
    if pair:
        i,key=pair
        try:
            ids,values,loop=_layer(source,archive,key,i)
            if len(values)==scene["animation"]["imported"]["frames"]:
                _,target,motion=_match(source,archive,key,ids,values)
                if motion and motion[1]==name:return _attach(scene,ids,values,loop,source,archive,target[1])
        except (ValueError,struct.error):
            # A damaged optional layer should not prevent native TMO playback.
            scene["animation"]["imported"].setdefault("missingChannels",[]).append(key)
    return scene


def preview(source,archive,name,index):
    from donor_legacy_model import model
    from donor_legacy_motion import model as play
    ids,values,loop=_layer(source,archive,name,index)
    title,target,motion=_match(source,archive,name,ids,values)
    check(target,"CAT material target")
    if motion:
        scene=play(source,archive,motion[1],motion[0])
        check("materialTracks" in scene["animation"]["imported"],"CAT material layer")
        return scene
    i,key=target
    result=model(source,archive,key,i)
    vertices=np.frombuffer(base64.b64decode(result["meshes"][0]["positions"]),"<f4").reshape(-1,3)
    result["animation"]=dict(controller=title,floorY=float(vertices[:,1].min()),
                             imported=dict(frames=len(values),step=1/60,bones=0))
    return _attach(result,ids,values,loop,source,archive,key)


def data_rows(raw,base,name,source):
    from donor_legacy_motion import Clip,_labels,_keys
    archive=name.rsplit("/",1)[0]
    if lip(name):
        values,ch=_lips(raw)
        yield record(0,"RRRR",base,name,fields(dict(byteRate=120,declaredChannels=ch,bits=8,
                     samples=len(values),seconds=len(values)/120)))
        for j in range(0,len(values),120):
            yield record(j,"Lip",base+44+j,f"{j/120:.3f} s",fields(dict(first=j,values=values[j:j+120].tolist())))
        return
    if material(name):
        ids,values,slots,loop=_material(raw)
        title,target,motion=_match(source,archive,name,ids,values)
        yield record("MAT","Material",base,title,fields(dict(frames=len(values),slots=slots,animated=ids,
                     loop=bool(loop),motion=motion[1] if motion else None)),target[1] if target else None)
        for j,slot in enumerate(ids):
            for start in range(0,len(values),64):
                pos=base+8+16*(start*len(ids)+j)
                yield record(slot,"UV · Alpha",pos,f"{title} · {slot} · {start}",fields(dict(first=start,
                             samples=values[start:start+64,j].tolist())),motion[1] if motion else None)
        return
    labels,_,pairs=_names(source,archive)
    code,n=name.rsplit("/",1)[1].split("#")
    title=labels.get((int(code),int(n)),name)
    if not _keys(raw):
        check(raw.startswith(b"tmo0"),"TMO header")
        yield record(0,"TMO0",base,title,fields(dict(keys=0,bytes=len(raw))))
        return
    clip=Clip(raw)
    names=_labels(clip)
    linked=pairs.get(name)
    yield record("TMO0","Camera" if clip.camera else "TMO0",base,title,fields(dict(
            frames=clip.last+1,tracks=clip.count,keys=len(clip.keys),wide=clip.wide)),linked[1] if linked else None)
    for i,ident in enumerate(clip.ids):
        details={}
        for axis,times,v,at in clip.curves(i):
            details[("TX","TY","TZ","RX","RY","RZ","SX","SY","SZ")[axis]]=dict(
                offset=base+at,count=len(times),first=int(times[0]),last=int(times[-1]),
                min=float(v.min()),max=float(v.max()))
        yield record(i,"Channel",base+clip.table+108*i,names[i],fields(dict(id=ident,channels=details)))

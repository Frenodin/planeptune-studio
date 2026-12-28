"""Read the source curves directly, including enemy clips without a player rig."""
import base64
import json
from pathlib import Path
import re
from struct import unpack_from
import sys
import numpy as np
from rebirth_motion import byte_order, clips, motion, region, label
from donor_motion import check, controls, interpolate

PATH = re.compile(r"(?:dl[0-9]{2}\.cpk/)?model/(?:chara|weapon|dungeon/map/object)/\d+/motion/"
                  r"(?:\d{3,4}(?:_\d+)?|base|battle)\.(?:cl3|ism2)|model/map/\d+/object/\d+/motion\.ism2")


def channels(raw):
    clip,sections,count,step,duration=motion(raw,True)
    check(0<count<=1024 and .008<=step<=1 and 0<duration<=60,"timing")
    order=byte_order(clip)
    pos=sections[33]
    kind,width,total=unpack_from(order+"3I",region(clip,pos,12))
    check((kind,width)==(33,12) and 0<total<=65536,"string table")
    strings=unpack_from(order+f"{total}I",region(clip,pos+width,4*total))
    pointers=unpack_from(order+f"{count}I",region(clip,sections[52]+32,count*4))
    budget=20000000
    for i,offset in enumerate(pointers):
        tag,width,n,index=unpack_from(order+"4I",region(clip,offset,16))
        check((tag,width)==(80,32) and 0<=n<=8192 and index<total,"track")
        start=strings[index]
        check(start<len(clip),"name")
        joint=label(clip[start:start+256])
        check(joint,"joint label")
        for q in unpack_from(order+f"{n}I",region(clip,offset+width,4*n)):
            channel=unpack_from(order+"13I",region(clip,q,52))
            axis=channel[12]&65535
            check(channel[:3]==(15,64,1) and axis in (1,2,3,4,5,12),"channel")
            size=unpack_from(order+"I",region(clip,q+72,4))[0]
            budget-=size
            check(budget>=0,"key limit")
            if size==0 and axis==12:
                # A declared, empty control track is a valid part of a VII file.
                check(unpack_from(order+"3I",region(clip,q+64,12))==(68,32,0),"empty control")
                a=np.empty((0,5))
            else:
                a=controls(clip,q,step,order,inspect=True)
            yield i,joint,axis,q,a


def describe(raw,member=None):
    members=clips(raw)
    check(0<len(members)<=1024,"clip directory")
    name=next(iter(members)) if member is None else member
    check(name in members,"member")
    clip=members[name]
    _,_,total,step,duration=motion(clip,True)
    check(.008<=step<=1 and 0<duration<=60,"timing")
    frames=np.arange(max(1,round(duration/step)))*step
    check(len(frames)<=3600,"duration")
    rows=[]
    floats=0
    for i,joint,axis,q,keys in channels(clip):
        values=interpolate(keys,frames) if len(keys) else np.empty((0,1))
        floats+=values.size+keys.size
        check(floats<=4500000,"chart limit")
        variation=float(np.ptp(values,axis=0).max()) if len(values) else 0
        rows.append(dict(track=i,name=joint,axis=axis,offset=q,components=values.shape[1],variation=variation,
                         values=base64.b64encode(values.astype("<f4").tobytes()).decode("ascii"),
                         keys=base64.b64encode(keys.astype("<f4").tobytes()).decode("ascii")))
    check(rows,"no curves")
    return dict(members=list(members),member=name,tracks=total,step=step,seconds=duration,
                frames=len(frames),channels=rows)


def read(root,cli,game,archive,name,index,member=None):
    from donor_model import ism_source
    from rebirth_build import open_donor
    from donor_sample_channels import supported
    import donor_lip
    if game == 22:
        from vita_tamsoft import describe
        source=open_donor(dict(game=game,folder=root),Path(cli).parent)
        return describe(source,archive,name,index,member)
    import donor_sprite_timeline as sprites
    if game in (1,2,3,5,11,15,16,17) and name.partition("#")[0].lower().endswith(".ma"):
        from donor_ma_motion import describe as inspect
        source=open_donor(dict(game=game,folder=root),Path(cli).parent)
        return inspect(source,archive,name,index,member)
    if sprites.supported(game, name):
        source=open_donor(dict(game=game,folder=root),Path(cli).parent)
        return sprites.describe(sprites.read(source,archive,name,index),member)
    if donor_lip.supported(game,name):
        source=open_donor(dict(game=game,folder=root),Path(cli).parent)
        return donor_lip.inspect_samples(source,archive,name,index,member)
    if supported(game,name):
        from donor_sample_channels import inspect_samples
        source=open_donor(dict(game=game,folder=root),Path(cli).parent)
        return inspect_samples(source,archive,name,index,member)
    if game in (6,7,8,9,10,11,12,13,14,18,19,20,21):
        if game in (12,21):
            if name.partition("#")[0].lower().endswith((".msqp",".mtsq")):
                from gx_sequences import describe as inspect
            elif game==21 and name.partition("#")[0].lower().endswith(".key"):
                from viir_samples import describe as inspect
            elif game==12 and name.partition("#")[0].lower().endswith(".bsp"):
                from gx_bsp import describe as inspect
            else:
                from gx_motion_channels import describe as inspect
        elif game in (8,9,10,11):from donor_legacy_motion import describe as inspect
        elif game==13:from donor_ue_motion import describe as inspect
        elif game==14:
            if "@model/" in name:from donor_inner_pssg import describe as inspect
            else:from donor_pssg_channels import describe as inspect
        else:from donor_unity_motion import describe as inspect
        source=open_donor(dict(game=game,folder=root),Path(cli).parent)
        return inspect(source,archive,name,index,member)
    check(game in (1,2,3,4,5,15,16,17),"game")
    if "@model/" in name:
        from donor_cl3_children import describe as inspect
        source=open_donor(dict(game=game,folder=root),Path(cli).parent)
        return inspect(source,archive,name,index,member)
    check(PATH.fullmatch(name.lower().split("#")[0]),"motion path")
    source=open_donor(dict(game=game,folder=root),Path(cli).parent)
    return describe(ism_source(source,archive,name,index)[0],member)


if __name__=="__main__":
    root,cli,game,archive,name,index,*member=sys.argv[1:]
    print(json.dumps(read(root,cli,int(game),archive,name,int(index),*member),
                     allow_nan=False,ensure_ascii=False,separators=(",",":")))

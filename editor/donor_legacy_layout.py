"""Read-only source markers shared by legacy location importers."""
import hashlib
import numpy as np
from PIL import Image
from classic_world import png
from donor_world import check


def layout(ident,path):
    return dict(map=int(ident),path=path,dungeon={},records=[],entries=[],mechanisms=[])


def add(data,game,number,label,position,kind="trigger",*,yaw=0.,tag=None,fields=None):
    """Keep foreign IDs in the source record. Editable links start unassigned."""
    coords={k:float(v) for k,v in zip("xyz",position,strict=True)}
    check(np.isfinite([*coords.values(),yaw]).all() and len(data["entries"])<65536,"layout point")
    ref=f'{game}:{data["map"]}:{data["path"]}:{number}:{len(data["entries"])}'
    key=hashlib.sha256(ref.encode()).hexdigest()[:32]
    locator=dict(number_=int(number),name_=label,position_=coords)
    locator["type_"+(tag or kind)+"_"]=[fields or {}]
    data["records"].append(dict(locator=locator,entryKeys=[key],events=[]))
    data["entries"].append(dict(id=key,kind=kind,record=0,count=1,scale=1,yaw=float(yaw),
                                origin=f"#{number} · {label}",**coords))


def markers(data):
    """For locator-only scenes show original positions as labelled markers."""
    items=data["entries"]
    check(0<len(items)<=4096,"scene locators")
    points=np.array([[e[k] for k in "xyz"] for e in items])
    scale=max(.04,np.linalg.norm(np.ptp(points,axis=0))*.02)
    basis=np.vstack([np.eye(3),-np.eye(3)])
    faces=np.array([[0,1,2],[1,3,2],[3,4,2],[4,0,2],[1,0,5],[3,1,5],[4,3,5],[0,4,5]])
    colours=((85,209,204),(248,188,77),(184,133,244),(102,177,244))
    images={}
    objects=[]
    for i,(entry,p) in enumerate(zip(items,points)):
        name=f"locator_{i%4}.png"
        if name not in images:images[name]=png(Image.new("RGB",(2,2),colours[i%4]))
        view=dict(vertices=p+scale*basis,normals=basis,uv=np.zeros((6,2)),parts={0:faces})
        objects.append((entry["origin"],view,{0:name}))
    return objects,images

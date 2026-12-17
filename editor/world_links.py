"""Resolve user-authored links against installed native IN locators, not raw scene IDs."""
import json
from editor_text import tr
from pathlib import Path
from catalog import game_assets
from donor_world import np,check
from locations import custom_map
from map_detail import semantic,matrices


def resolve(game,placed,ground):
    portals=[v for v in placed if v.get("pass") is not None]
    if not portals:return []
    check(game and len(portals)<=128,"SvS map links")
    result=[]
    maps={}
    seen=set()
    with game_assets(Path(game)) as assets:
        for actor in portals:
            ref=actor["pass"]
            mid,point=ref["map"],ref["point"]
            check(actor["kind"]=="warp" and type(mid)==type(point)==int and mid>0 and point>0 and
                  (mid,point) not in seen,"Duplicate or invalid map link")
            seen.add((mid,point))
            if mid not in maps:
                folder=custom_map(assets,mid)["folder"]
                maps[mid]={r["number"]:r for r in semantic(assets,folder,mid) if r["subtype"]=="in"}
            loc=maps[mid].get(point)
            check(loc and all(abs(ref[k]-v)<.001 for k,v in zip("xyz",loc["pos"])),"Stale map link")
            opt=json.loads(loc["fields"])[0]
            m=matrices(np.array([loc["rot"]+loc["pos"]+[1,1,1]]))[0]
            entry=m@np.array([opt["in_position_"][k] for k in "xyz"]+[1])
            here=[actor[k] for k in "xyz"]
            check(all(abs(x)<=100000 for x in here),"Portal coordinates")
            result.append(dict(map=mid,point=point,source=entry[:3].tolist(),arrival=here))
    # A misplaced exit must not strand the player below the level.
    for link in result:
        project_surface(link["arrival"],ground,"Portal")
    return result


def project_surface(point,ground,label):
    x,y,z=point
    nearest=2.
    for vertices,faces,poses in ground:
        lo,hi=vertices.min(0),vertices.max(0)
        center=poses[:,:3,:3]@((hi+lo)/2)+poses[:,:3,3]
        extent=np.abs(poses[:,:3,:3])@((hi-lo)/2)
        for pose in poses[np.all(np.abs(center-[x,y,z])<=extent+[.001,2,.001],axis=1)]:
            a,b,c=(vertices@pose[:3,:3].T+pose[:3,3])[faces].transpose(1,0,2)
            u,v=b-a,c-a
            d=np.cross(u,v)
            keep=d[:,1]>.6*np.linalg.norm(d,axis=1)
            a,u,v,det=a[keep],u[keep],v[keep],-d[keep,1]
            l=((x-a[:,0])*v[:,2]-(z-a[:,2])*v[:,0])/det
            r=((z-a[:,2])*u[:,0]-(x-a[:,0])*u[:,2])/det
            h=a[:,1]+u[:,1]*l+v[:,1]*r-y
            hits=h[(l>=-.0001)&(r>=-.0001)&(l+r<=1.0001)]
            if len(hits):
                diff=float(hits[np.abs(hits).argmin()])
                if abs(diff)<abs(nearest):nearest=diff
    check(abs(nearest)<2,label+" · "+tr("Нужна поверхность в пределах 2 м","Needs a walkable surface within 2 m"))
    point[1]+=nearest

"""Place a deterministic patch against the current ground, never against the camera layer."""
import json
from pathlib import Path
import math
import sys
import zipfile
import numpy as np
from world_project import manifest
from world_terrain import collision,load
from world_collision import read,check


def plant(groups,x,y,z,yaw,diameter,count,seed):
    check(1<=count<=256 and .1<=diameter<=256 and 0<=seed<=2147483647,"scatter")
    check(all(math.isfinite(v) and abs(v)<=1000000 for v in (x,y,z,yaw)),"coordinates")
    rng=np.random.default_rng(seed)
    distance=np.sqrt((np.arange(count)+rng.uniform(size=count))/count)*diameter*.5
    distance[0]=0
    a=np.arange(count)*math.pi*(3-math.sqrt(5))+rng.uniform(-.22,.22,count)+math.radians(yaw)
    dx,dz=np.sin(a)*distance,np.cos(a)*distance
    xx,zz=x+dx,z+dz
    result=np.full(count,np.inf)
    for v,f,poses in groups:
        lo,hi=v.min(0),v.max(0)
        center=poses[:,:3,:3]@((hi+lo)/2)+poses[:,:3,3]
        extent=np.abs(poses[:,:3,:3])@((hi-lo)/2)
        band=min(10,max(1,diameter*.35))
        near=(np.abs(center-[x,y,z])<=extent+[diameter/2,band,diameter/2]).all(1)
        for t in poses[near]:
            p=v.astype(float)@t[:3,:3].T+t[:3,3]
            for i in range(0,len(f),32768):
                tris=p[f[i:i+32768]]
                low,high=tris.min(1),tris.max(1)
                mask=(low[:,0]<=xx.max())&(low[:,2]<=zz.max())&(high[:,0]>=xx.min())&(high[:,2]>=zz.min())
                if not mask.any():continue
                a,b,c=tris[mask].transpose(1,0,2)
                ab,ac=b-a,c-a
                normal=np.cross(ab,ac)
                good=(abs(normal[:,1])>np.maximum(.5*np.linalg.norm(normal,axis=1),1.e-10))
                if not good.any():continue
                a,ab,ac,den=a[good],ab[good],ac[good],-normal[good,1]
                for j,(sx,sz) in enumerate(zip(xx,zz)):
                    vx,vz=sx-a[:,0],sz-a[:,2]
                    u=(vx*ac[:,2]-vz*ac[:,0])/den
                    w=(vz*ab[:,0]-vx*ab[:,2])/den
                    dh=a[:,1]+u*ab[:,1]+w*ac[:,1]-y
                    dh=dh[(u>=-1.e-6)&(w>=-1.e-6)&(u+w<=1.000001)]
                    if dh.size:
                        best=dh[np.argmin(abs(dh))]
                        if abs(best)<=band and abs(best)<abs(result[j]):result[j]=best
    check(np.isfinite(result[0]),"No ground")
    rows=np.column_stack((dx,result,dz,rng.uniform(0,360,count),rng.uniform(.8,1.2,count)))
    rows[0,3:]=[yaw,1]
    return np.round(rows[np.isfinite(result)],5).tolist()


if __name__=="__main__":
    path,key,x,y,z,yaw,width,count,seed=sys.argv[1:]
    with zipfile.ZipFile(path) as world:
        row,=[r for r in manifest(world)["cells"] if r["id"]==key]
        groups=collision(read(world,row,"ground"),load(Path(path),row))
        print(json.dumps(plant(groups,*map(float,(x,y,z,yaw,width)),int(count),int(seed))))

"""Edit local joints and repack the affected skin data for standalone imported models."""
from model_preview import MeshHandler, local_matrix
import numpy as np
from editor_text import tr


def validate(data):
    if data is None:return {}
    if type(data)!=dict or len(data)>512:raise ValueError("Skeleton")
    for key,v in data.items():
        if not (isinstance(key,str) and key.isascii() and key.isdigit() and key==str(int(key)) and 0<=int(key)<4096 and
                type(v)==list and len(v)==4 and all(type(n)==int for n in v) and
                all(abs(n)<=250 for n in v[:3]) and 0<=v[3]<4096):
            raise ValueError("Joint index / ±250 mm")
    return {k:v for k,v in data.items() if v!=[0,0,0,int(k)]}


def channel(vd,index):
    sizes=[4,2,1,1,2,2,1,1,2,2,4,4]
    channel=vd.m_Channels[index]
    if channel.dimension!=4 or channel.format!=(0 if index==12 else 10):
        raise ValueError("Skin float32 x4 / uint32 x4")
    offset=0
    for i in range(channel.stream+1):
        stride=max((sizes[c.format]*c.dimension+c.offset for c in vd.m_Channels if c.stream==i and c.dimension),default=0)
        if i==channel.stream:break
        offset=(offset+stride*vd.m_VertexCount+15)&~15
    return np.ndarray((vd.m_VertexCount,4),"<f4" if index==12 else "<u4",vd.m_DataSize,offset+channel.offset,(stride,4))


def paint(data):
    if data is None:return {}
    if type(data)!=dict or len(data)>250000:raise ValueError("Vertex count")
    for k,row in data.items():
        if not (type(k)==str and k.isascii() and k.isdigit() and len(k)<=7 and k==str(int(k))
                and type(row)==list and len(row) in (2,4,6,8) and all(type(i)==int for i in row)
                and len(set(row[::2]))==len(row)//2 and all(0<=i<4096 for i in row[::2])
                and min(row[1::2])>0 and sum(row[1::2])==10000):
            raise ValueError("Vertex · 1–4 bones / 10000")
    return data


def apply(skin,params,inspect=False,modified=None,painted=None):
    from hero_shape import floats,bounds
    root=modified or skin.m_Mesh.read()
    h=MeshHandler(root)
    h.process()
    bones=skin.m_Bones
    count=len(bones)
    if not 0<count<=4096 or count!=len(root.m_BindPose):raise ValueError("Skin")
    if len(set(b.path_id for b in bones))!=count:raise ValueError("Duplicate joints")
    indices={b.path_id:i for i,b in enumerate(bones)}
    weights=np.asarray(h.m_BoneWeights)
    old=np.asarray(h.m_BoneIndices)
    if weights.shape!=(len(h.m_Vertices),4) or old.shape!=weights.shape or old.min()<0 or old.max()>=count:
        raise ValueError("Skin weights")
    if inspect=="brush":
        import base64
        def encode(a,dtype):return base64.b64encode(np.asarray(a,dtype).tobytes()).decode("ascii")
        triangles=np.concatenate([np.asarray(x).reshape(-1,3) for x in h.get_triangles() if len(x)])
        if len(old)>250000 or len(triangles)>1000000 or not np.isfinite(weights).all() or (weights<0).any():
            raise ValueError("Brush mesh")
        return dict(xyz=encode(np.asarray(h.m_Vertices)*[-1,1,1],"<f4"),tri=encode(triangles[:,::-1],"<i4"),
                    bone=encode(old,"<i4"),value=encode(weights,"<f4"))
    raw_weights,raw_old=weights,old
    if painted:
        old,weights=old.copy(),weights.copy()
        for key,row in painted.items():
            n=int(key)
            if n>=len(old) or max(row[::2])>=count:raise ValueError("Vertex or bone index")
            old[n]=0
            weights[n]=0
            old[n,:len(row)//2]=row[::2]
            weights[n,:len(row)//2]=np.asarray(row[1::2])*.0001
    remap=np.arange(count)
    changes=np.zeros((count,3))
    for k,v in params.items():
        i=int(k)
        if max(i,v[3])>=count:raise ValueError("Joint index")
        changes[i]=np.array(v[:3])*.001
        remap[i]=v[3]
    if np.any(remap[remap]!=remap):raise ValueError(tr("Цепочка или цикл привязок.","Chained or circular remap."))
    current=remap[old]
    pos=[None]*count
    moved=np.zeros_like(changes)
    nodes=[b.read() for b in bones]
    parents=[indices.get(n.m_Father.path_id,-1) for n in nodes]
    mats=np.array([[[getattr(bind,"e%d%d"%(r,c)) for c in range(4)] for r in range(4)] for bind in root.m_BindPose])
    bind=np.linalg.inv(mats)
    if not np.isfinite(bind).all():raise ValueError("Bind pose")
    def visit(i,depth):
        if depth>256:raise ValueError("Hierarchy")
        if pos[i] is not None:return
        j=parents[i]
        if j>=0:
            visit(j,depth+1)
            moved[i]=moved[j]+bind[j,:3,:3]@changes[i]
        elif np.any(changes[i]):raise ValueError("Root")
        pos[i]=(bind[i,:3,3]+moved[i])*[-1,1,1]
    for i in range(count):visit(i,0)
    if inspect:
        unique=weights>0
        for j in range(1,4):
            for i in range(j):
                unique[:,j]&=~((current[:,j]==current[:,i]) & unique[:,i])
        counts=np.bincount(current[unique],minlength=count)
        return [dict(id=i,name=n.m_GameObject.read().m_Name,parent=parents[i],point=pos[i].tolist(),
                     influences=int(counts[i])) for i,n in enumerate(nodes)]
    if not params and not painted:return
    vd=root.m_VertexData
    vd.m_DataSize=bytearray(vd.m_DataSize)
    labels=channel(vd,13)
    values=channel(vd,12)
    if not np.array_equal(labels,raw_old) or not np.allclose(values,raw_weights):raise ValueError("Channel layout")
    if painted:
        ids=[int(k) for k in painted]
        labels[ids]=old[ids]
        values[ids]=weights[ids]
    if (remap!=np.arange(count)).any():
        labels[:]=current
        for j in range(1,4):
            for i in range(j):
                dup=labels[:,i]==labels[:,j]
                values[dup,i]+=values[dup,j]
                values[dup,j]=0
        order=np.argsort(-values,axis=1,kind="stable")
        values[:]=np.take_along_axis(values,order,axis=1)
        labels[:]=np.take_along_axis(labels,order,axis=1)
        labels[values==0]=0
        if not np.allclose(values.sum(1),weights.sum(1),atol=1e-5):raise ValueError("Weight loss")
    if changes.any():
        xyz=floats(root,0)
        xyz[:]+=np.einsum("ni,nij->nj",values,moved[labels])
        bounds(root.m_LocalAABB,xyz)
        for sub,tri in zip(root.m_SubMeshes,h.get_triangles()):
            if len(tri):bounds(sub.localAABB,xyz[np.unique(tri)])
        for i,b in enumerate(root.m_BindPose):
            b.e03,b.e13,b.e23=map(float,mats[i,:3,3]-mats[i,:3,:3]@moved[i])
            if not np.any(changes[i]):continue
            n=nodes[i]
            p=n.m_LocalPosition
            p.x,p.y,p.z=map(float,changes[i]+local_matrix(n)[:3,3])
            n.save()
    vd.m_DataSize=bytes(vd.m_DataSize)
    root.save()

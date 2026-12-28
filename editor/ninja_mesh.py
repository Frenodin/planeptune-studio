"""PC TMD2 · pl000 character meshes, material bindings and facial TMO2 identifiers."""
import numpy as np
from action_u import require, words, dds
from action_u_mesh import records
from rebirth_rig import MAP


def decode(b,face=False,*,preview=False):
    w=words(b,0,52)
    stride=56 if face or w[1]&0x200000 else 48
    version=w[2]
    stop=w[24]
    if preview:
        # Portraits and stage props omit the tangent frame. The file flag, not
        # "face" in the path, indicates whether a second set of weights exists.
        face=bool(w[1]>>31)
        stride={0x3497:36,0x34b7:44,0x359f:48,0x35bf:56,0xb59f:56,0x35ff:64}.get(w[1]>>16)
        require(stride is not None,"TMD2 vertex format")
        if version==0x02040000 and w[1]>>16 in (0x3497,0x359f) and stop==0:
            version=0x02050000
            stop=len(b)
        require(0<=stop-w[23]-stride*w[39]<16,"TMD2 vertex range")
    n=w[46]
    count=w[39]
    require(b[:4]==b"tmd0" and (version,w[3])==(0x02050000,0xffff0028) and w[10]==208
            and bool(w[1]>>31)==face and n==w[47] and 0<n<256 and
            w[23]+stride*count<=stop<=len(b) and w[43]+24*n<=w[23],"TMD2 layout")
    sk=records(b,w[43],n,"<u4",6)
    parents=sk[:,4].view("<i4").tolist()
    require(parents[0]==-1 and all(0<=p<i for i,p in enumerate(parents[1:],1)),"parent")
    inv=records(b,w[42],n,"<f4",16).reshape(n,4,4).transpose(0,2,1).astype(float)
    require(np.isfinite(inv).all() and np.allclose(inv[:,:3,:3]@inv[:,:3,:3].transpose(0,2,1),np.eye(3),atol=.0001)
            and np.allclose(inv[:,3],[0,0,0,1]),"bind pose")
    raw=records(b,w[23],count,"u1",stride)
    xyz=raw[:,:12].copy().view("<f4").astype(float)
    attr=28 if face else 20
    normals=raw[:,attr:attr+3]/127.5-1
    uv_start=28 if preview and stride in (36,44) else attr+20
    uv=raw[:,uv_start:uv_start+8].copy().view("<f4").astype(float)
    weights=raw[:,12:16].astype(float)
    joints=raw[:,16:20].copy()
    tail=raw[:,20:24] if face else np.zeros_like(weights)
    absent=(raw[:,attr:attr+3]==127).all(axis=1) if preview and stride==36 else np.zeros(count,dtype=bool)
    require(np.isfinite(xyz).all() and np.isfinite(uv).all() and np.allclose(np.linalg.norm(normals[~absent],axis=1),1,atol=.02)
            and np.all(weights.sum(1)+tail.sum(1)==255) and np.all(weights.sum(1)>0)
            and joints.max()<n and (not face or raw[:,24:28].max()<n),"vertex")
    weights/=weights.sum(1,keepdims=True)
    parts=draw_groups(b,w,count)
    if absent.any():
        from classic_world import normals as generate_normals
        normals[absent]=generate_normals(xyz,np.concatenate(list(parts.values())))[absent]
    return dict(vertices=xyz,normals=normals,uv=uv,weights=weights,joints=joints,rest=np.linalg.inv(inv),
                parents=parents,ids=sk[:,0].tolist(),parts=parts,
                reduced=int(np.count_nonzero(tail.sum(1))),textures=w[36])


def draw_groups(b,w,count):
    faces=records(b,w[19],w[35],"<u4" if w[1]&0x8000000 else "<u2",3).astype("<i4")
    require(faces.min()>=0 and faces.max()<count and w[30]<=4096 and w[34]<=4096,"index")
    draws=records(b,w[18],w[34],"<u4",2)
    mats=records(b,w[14],w[30],"<u2",10)
    slots=records(b,w[22],w[38],"<u2",6)
    parts={}
    tex=None
    seen=set()
    end=0
    for cmd in records(b,w[13],w[29],"<u2",1).ravel().tolist():
        op,j=divmod(cmd,4096)
        if op in (5,6):
            require(j<len(mats),"material")
            first,num=map(int,mats[j,4:6])
            if op==5 and not num:
                # A non-textured Lambert draw. Do not borrow the previous material's LDS.
                tex=-1
                continue
            require(num and first+num<=len(slots),"LDS slot")
            tex=int(slots[first,2])
            require(tex<w[36],"texture")
        elif op==3:
            require(tex is not None and j<len(draws) and j not in seen,"draw")
            num,first=map(int,draws[j])
            require(first==end and 0<num<=len(faces)-first,"triangles")
            end+=num
            parts.setdefault(tex,[]).append(faces[first:end])
            seen.add(j)
        else:
            require(op==1 and j==0,"command")
            tex=None
    require(end==len(faces) and len(seen)==len(draws),"draw coverage")
    return {k:np.concatenate(g) for k,g in parts.items()}


def portrait_draws(data,view,mouth=False):
    """Keep the original draw order. Only one alternative in a layer is visible.

    The ADV atlas mixes a base, alternate poses, facial parts and overlays.
    Draws occupy the same plane. Group matching screen regions for this static
    preview only, without modifying triangles or positions in the source.
    """
    w=words(data,0,52)
    require(len(view["parts"])==1 and 0<w[34]<=128, "portrait draw count")
    slot,faces=next(iter(view["parts"].items()))
    groups=[]
    result=[]
    for n,start in records(data,w[18],w[34],"<u4",2).tolist():
        indices=faces[start:start+n]
        require(n>0 and len(indices)==n,"portrait draw bounds")
        xy=view["vertices"][indices.ravel(),:2]
        size=np.ptp(xy,axis=0)
        center=xy.min(axis=0)+size*.5
        # Animated eyelids and eyes share an anchor but not the same topology.
        channel=0 if mouth or n==2 else (1 if n<64 else 2)
        for i,(kind,extent,point) in enumerate(groups):
            if kind!=channel:continue
            if mouth or (channel and np.max(np.abs(center-point))<32):break
            # A large expression (e.g. startled eyes) may extend downwards
            # beyond the normal iris rectangle. Never stack both expressions.
            if not channel and max(extent[1],size[1])<=160 and abs(extent[0]-size[0])<8:
                delta=np.abs(center-point)
                common=np.maximum(0,np.minimum(np.minimum(extent,size),(extent+size)*.5-delta))
                area=np.prod(common)
                if area>0 and area>=.73*(np.prod(extent)+np.prod(size)-area):break
            if np.all(np.abs(size-extent)<=np.maximum(4,extent*.08)) and np.all(
                    np.abs(center-point)<=np.maximum(6,extent*.08)):break
        else:
            i=len(groups)
            groups.append((channel,size,center))
        result.append((i+1,indices))
    return slot,result


def joint_labels():
    from action_u_mesh import joint_labels as base_labels
    names=base_labels()
    for side,extra in (("R",(1598390681,675459343,2974539957,1585965998,696310584,2961803906)),
                       ("L",(2157291642,4153579756,1855703382,2170012237,4132500187,1868145505))):
        for i,k in enumerate(extra):
            names[k]=side+("_ring_" if i<3 else "_pinkey_")+f"{i%3+1:02}"
    return names


def labels(ids):
    names=joint_labels()
    require(len(ids)>8 and ids[8]==165002967 and names.keys()<=set(ids),"Ninja Wars skeleton")
    return [names.get(key,f"NW_{key:08x}") for key in ids]


def facial(b,ids):
    w=words(b,0,16)
    require(b[:4]==b"tmo1" and w[1:3]==(16,1) and w[10]+len(ids)*4<=w[5]<=w[12]<=w[14]<=len(b)
            and list(words(b,w[10],len(ids)))==ids,"TMO2 face joints")
    return dict(signature="tmo1",jointOffset=w[10],matches=len(ids))


def geometry(source,form):
    names=[]
    parents=[]
    matrices=[]
    batch=[]
    parts={}
    images={}
    offset=0
    for field in ("mesh","head","hair"):
        m=decode(source.read(form[field]),field=="head")
        tex=source.read(form[field+"Tex"])
        require(words(tex,4)[0]==m["textures"],"LDS count")
        base=len(names)
        if not base:
            names.extend(labels(m["ids"]))
        else:
            names.extend(f"{field}_{v:08x}" for v in m["ids"])
            m["vertices"]+=matrices[8][:3,3]
            m["rest"][:,:3,3]+=matrices[8][:3,3]
        if field=="head":
            form["facialTable"]=facial(source.read(form["facial"]),m["ids"])
            form["weightsReducedToFour"]=m["reduced"]
        parents.extend((i+base if i>=0 else (8 if base else -1)) for i in m["parents"])
        matrices.extend(m["rest"])
        m["joints"]=m["joints"].astype(int)+base
        batch.append(m)
        for slot,g in m["parts"].items():
            key=field+str(slot)
            if slot<0:
                from PIL import Image
                key=field+"_plain"
                images[key+"_c"]=Image.new("RGBA",(1,1),"white")
            else:
                images[key+"_c"]=dds(tex,slot)
            parts[key]=g+offset
        offset+=len(m["vertices"])
    view={k:np.concatenate([m[k] for m in batch]) for k in ("vertices","normals","uv","joints","weights")}
    # Keep every transform. Put weighted joints first so the legacy byte palette never wraps.
    active=view["weights"]>0
    used=sorted(set(view["joints"][active].tolist()))
    order=used+sorted(set(range(len(names)))-set(used))
    require(len(used)<=256 and len(names)==len(set(names)) and set(MAP)<=set(names),"bone palette")
    dest=np.argsort(order)
    view["joints"]=np.where(active,dest[view["joints"]],0).astype("u1")
    view.update(parts=parts,rest=np.stack(matrices)[order],bones=[names[i] for i in order],
                parents=[int(dest[parents[i]]) if parents[i]>=0 else -1 for i in order],armOnly=True)
    form.update(vertices=offset,materials=list(parts),sourceBones=len(names),weighted=len(used),
                triangles=sum(len(v) for v in parts.values()),textures={k:list(v.size) for k,v in images.items()})
    return view,images

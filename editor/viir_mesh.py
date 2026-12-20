"""VIIR Win64 MDL/MDLX, named surfaces, and player rig assembly."""
from collections import defaultdict
import re
import struct
import numpy as np
from viir import check


def hierarchy(data, text, pal, n, *, bind=False):
    offset = 44+text+pal
    check(0 < text <= 65536 and 0 < n <= 512 and offset+192*n <= len(data), "bones")
    names = data[44:44+text].rstrip(b"\0").decode("ascii").split("\0")
    check(len(names) == len(set(names)) == n, "bone names")
    parents = []
    for i,name in enumerate(names):
        start,parent = struct.unpack_from("<Ih",data,offset+i*64+40)
        check(start < text and data.startswith(name.encode()+b"\0",44+start)
              and (0 <= parent < i if i else parent == -1), "bone links")
        parents.append(parent)
    local = np.frombuffer(data,"<f4",count=n*16,offset=offset).reshape(n,16)[:,:10].astype(float)
    check(np.isfinite(local).all(), "bone transforms")
    if not bind:
        return dict(bones=names,parents=parents)
    # The second block is a pre-rotation. Non-deforming sockets use the
    # same hierarchy but do not have their own inverse bind in block three.
    from pssg_motion import rotation
    raw = np.frombuffer(data,"<f4",count=n*16,offset=offset+64*n).reshape(n,4,4)
    orient = raw[:,:3,:3].transpose(0,2,1)
    rest = np.repeat(np.eye(4)[None],n,axis=0)
    rest[:,:3,:3] = orient@rotation(local[:,:4])
    rest[:,:3,3] = local[:,4:7]
    for k,parent in enumerate(parents):
        if parent>=0:
            rest[k] = rest[parent]@rest[k]
    check(np.isfinite(rest).all() and np.abs(rest).max()<1e5
          and np.allclose(np.linalg.det(rest),1,atol=.002),"world transforms")
    raw = np.frombuffer(data,"<f4",count=n*16,offset=offset+128*n).reshape(n,4,4)
    inverse = np.repeat(np.eye(4)[None],n,axis=0)
    inverse[:,:3] = raw.transpose(0,2,1)[:,:3]
    return dict(bones=names,parents=parents,rest=rest,inverse=inverse,orientation=orient)


def attributes(layout, stride, skin):
    fields = {}
    for off in range(0,min(160,len(layout)-7),8):
        slot,pos,count,fmt,semantic = struct.unpack_from("<HHBBH",layout,off)
        if slot == 65535:
            break
        check(not slot and pos < stride and semantic not in fields, "vertex attribute")
        fields[semantic] = (pos,count,fmt)
    else:
        raise ValueError("VIIR · vertex layout")
    check(fields.get(0)==(0,3,2) and fields.get(2)==(12,3,2)
          and 8 in fields and fields[8][1:]==(2,2) and fields[8][0]+8 <= stride, "UV / normals")
    if skin:
        check(fields.get(7)==(stride-8,4,7) and fields.get(1)==(stride-4,4,4), "skin layout")
    return fields[8][0]


def decode(data, *, rig=False):
    """44-byte header, 368-byte shapes and 52-byte draws, all little endian."""
    check(len(data)>=44, "MDL header")
    text,pal,n,_,_,_,shapes,draws,vb,ib,layouts = struct.unpack_from("<11I",data)
    records = 44+text+pal+192*n+368*shapes
    start = records+52*draws
    check(n <= 512 and text <= 65536 and pal%2==0 and 0 < draws <= shapes <= 4096
          and 0 < layouts <= 160*draws and layouts%8==0 and start+vb+ib+layouts == len(data), "MDL sections")
    palette = np.frombuffer(data,"<u2",count=pal//2,offset=44+text)
    view = hierarchy(data,text,pal,n,bind=True) if rig else {}
    positions, normals, uv, joint_ids, weights = [],[],[],[],[]
    parts = defaultdict(list)
    vo = io = base = 0
    for i in range(draws):
        shape,amount,p,size,stride,q,length,width,layout,at,num,material,_ = struct.unpack_from("<13I",data,records+52*i)
        check(0 < amount <= shapes-shape and p==vo and q==io and 32 <= stride <= 256
              and size and size%stride==0 and p+size <= vb and width in (1,2)
              and length and length%(6*width)==0 and q+length <= ib and 8*layout < layouts, "MDL draw")
        attr = start+vb+ib+8*layout
        tex = attributes(data[attr:attr+160],stride,bool(num))
        raw = np.frombuffer(data,"u1",size,start+p).reshape(-1,stride)
        positions.append(raw[:,:12].view("<f4"))
        normals.append(raw[:,12:24].view("<f4"))
        uv.append(raw[:,tex:tex+8].view("<f4"))
        if rig:
            check(0 < num <= 256 and at+num <= len(palette), "bone palette")
            bones = palette[at:at+num]
            ids = raw[:,-8:-4]
            check(ids.max() < num and bones.max() < n, "joint indices")
            joint_ids.append(bones[ids])
            weights.append(raw[:,-4:])
        f = np.frombuffer(data,"<u"+str(width*2),length//(width*2),start+vb+q).reshape(-1,3)
        check(f.max() < len(raw), "MDL index buffer")
        parts[material].append(f.astype(np.int32)+base)
        vo,io,base = vo+size,io+length,base+len(raw)
    check((vo,io)==(vb,ib) and 0 < base <= 2000000, "MDL coverage")
    attrs = [np.concatenate(a) for a in (positions,normals,uv)]
    # Map 1600 contains two helper quads per section with a repeated,
    # negative V close to -FLT_MAX. They have no fractional component. Reduce only
    # those two observed values modulo 1 before passing them to a GPU.
    v = attrs[2][:,1]
    sentinels = (v.view("<u4")==4286576747)|(v.view("<u4")==4286575465)
    if sentinels.any():
        v[sentinels] %= 1
        view["wrappedUV"] = int(sentinels.sum())
    check(all(np.isfinite(a).all() and abs(a).max() < 1e6 for a in attrs), "MDL vertices")
    view.update(vertices=attrs[0],normals=attrs[1],uv=attrs[2],
                parts={k:np.concatenate(f) for k,f in parts.items()})
    if rig:
        w = np.concatenate(weights).astype(float)/255
        check(np.allclose(w.sum(1),1), "weights")
        check(n<=256, "player joints")
        view.update(joints=np.concatenate(joint_ids).astype("u1"),weights=w)
        used = np.unique(view["joints"][w>0])
        inverse = view.pop("inverse")
        check(np.allclose(inverse[used]@view["rest"][used],np.eye(4),atol=.0002), "inverse bind pose")
    return view


def surface(source,i,j,*,rig=False):
    from viir_material import materials
    _,row = source.entry(i,j)
    check(row[2] in ("mdl","mdlx"), "MDL")
    data = source.read(i,j,row[2])
    view = decode(data,rig=rig)
    labels = materials(source,i,j)
    check(all(k < len(labels) for k in view["parts"]), "MDC material index")
    return view,{k:labels[k] for k in view["parts"]}


def slots(source,archive,name,index):
    i,j,_ = source.resolve(archive,name,index,("mdl","mdlx"))
    view,labels = surface(source,i,j)
    return [dict(name=labels[k][0],triangles=len(f),images=[a["path"] for a in labels[k][1] if a["role"]!="constant"])
            for k,f in view["parts"].items()]


def preview(source,archive,name,index):
    from donor_model import pack
    from classic_world import png
    from viir_material import colour
    i,j,_ = source.resolve(archive,name,index,("mdl","mdlx"))
    view,labels = surface(source,i,j)
    keys,images = {},{}
    for k,(label,refs) in labels.items():
        key = refs[0]["path"] if refs and refs[0]["role"]=="colour" else "slot/"+label
        keys[label] = key
        if key in images:
            continue
        img = colour(source,refs)
        if img is not None:
            images[key] = png(img)
    view["parts"] = {labels[k][0]:indices for k,indices in view["parts"].items()}
    report = pack([(name,view,keys)],images)
    by_name = {label:[r for r in refs if r["role"]!="constant"] for label,refs in labels.values()}
    for part in report["meshes"][0]["parts"]:
        part["sourceMaps"] = by_name[part["sourcePart"]]
    return report


def canonical(names,parents):
    from rebirth_rig import canonical_bones
    result = []
    for name in names:
        if name.startswith("ID_BDBone_"):
            name = name[10:].rsplit("_",1)[0]
        if name == "center":
            name = "root"
        if name == "jointroot_000":
            name = "VIIR"
        result.append(name)
    return canonical_bones(result,parents)


def geometry(source,form):
    from viir_material import colour,variant
    from viir_names import key
    i = form["archive"]
    source.register(i)
    batches,entries,parts,images,maps = [],[],{}, {},{}
    start = 0
    for name in (form["mesh"],form.get("face"),form.get("shoes")):
        if not name:
            continue
        stem,ext = name.rsplit(".",1)
        j = source.find(i,ext,key(stem))
        check(j is not None and source.label(i,j)==name, name)
        view,labels = surface(source,i,j,rig=True)
        if batches:
            body = batches[0]
            # Face and boot exports can reorder joints or omit unused sockets.
            # Match every weighted joint and its bind matrix before sharing a rig.
            lut = np.zeros(len(view["bones"]),dtype="u1")
            used = np.unique(view["joints"][view["weights"]>0])
            for k in used:
                check(view["bones"][k] in body["bones"], "submesh joint")
                lut[k] = body["bones"].index(view["bones"][k])
            check(np.allclose(view["rest"][used],body["rest"][lut[used]],atol=1e-4), "submesh bind pose")
            view["joints"] = lut[view["joints"]]
        for slot,tri in view["parts"].items():
            label,refs = labels[slot]
            refs = variant(source,i,refs,form.get("textureSet",1))
            part = re.sub(r"[^\w-]","_",label)
            if part in parts:
                part = ("shoes_" if name==form.get("shoes") else "face_")+part
            check(part not in parts, "duplicate part")
            img = colour(source,refs)
            check(img is not None, f"{name} · {part}")
            parts[part] = tri+start
            images[part+"_c"] = img
            maps[part] = [r for r in refs if r["role"]!="constant"]
        entries.append(j)
        start += len(view["vertices"])
        batches.append(view)
    view = batches[0]
    for field in ("vertices","normals","uv","joints","weights"):
        view[field] = np.concatenate([b[field] for b in batches])
    view.update(parts=parts,sourceMaps=maps,armOnly=True,nextArmor=form.get("nextArmor",False))
    form["sourceBones"] = view["bones"]
    view["bones"] = canonical(view["bones"],view["parents"])
    for item in [*form.get("modules",[]),*form.get("wearables",{}).values()]:
        for part in item["pieces"]:
            attach(source,view,images,item,part)
    form.update(entries=entries,vertices=len(view["vertices"]),triangles=sum(len(f) for f in parts.values()),
                materials=list(parts),textures={k:list(v.size) for k,v in images.items()})
    return view,images


def bind(view,target,form):
    from rebirth_rig import convert
    return convert(view,target)


def attach(source,view,images,item,piece):
    from donor_static import attach as rigid
    from viir_material import colour,variant
    from viir_names import key
    i = piece["archive"]
    source.register(i)
    name = piece["mesh"]
    stem,ext = name.rsplit(".",1)
    j = source.find(i,ext,key(stem))
    check(j is not None and source.label(i,j)==name,name)
    part,labels = surface(source,i,j)
    kind = item["role"]
    socket = piece["socket"]
    kind += "_"+socket
    check(socket in view["bones"],socket)
    textures = {}
    for k,index in enumerate(part["parts"]):
        _,refs = labels[index]
        refs = variant(source,i,refs,item["variant"])
        image = colour(source,refs)
        check(image is not None,name)
        textures[f"{index}_c"] = image
        label = f"donor_{kind}_{k}"
        check(label not in view["parts"],"duplicate socket")
        view["sourceMaps"][label] = [ref for ref in refs if ref["role"]!="constant"]
        view.setdefault("partLabels",{})[label] = item["title"]+" #"+str(item["id"])
    part["parts"] = {str(k):f for k,f in part["parts"].items()}
    # Keep a rigid grip through the final reach adjustment.
    part["rest"] = np.eye(4)[None]
    rigid(view,images,part,textures,kind,socket)


def assemble(source,person,slot,options=None,selected=None):
    from viir_people import items,select,options as choices
    profile,_ = source.person_profile(person,False)
    form = profile["forms"][slot]
    gear = list(choices(source,profile,slot,items(source)))
    opts = options if options and options.get("slot",slot)==slot else {}
    by_role = {}
    for role in ("costume","weapon","accessory","processor"):
        group = [item for item in gear if item["role"]==role]
        requested = opts.get(role)
        if requested:
            item = next((x for x in group if x["id"]==int(requested)),None)
            check(item is not None,role)
        else:
            item = next((x for x in group if any(p["mesh"]==selected for p in x.get("pieces",[x]))),None)
            if not item and role in ("weapon","accessory"):
                item = next((x for x in group if x["id"]==profile["defaults"][role]),None)
        if item:
            by_role[role] = item
    settings = dict(opts,slot=slot)
    settings.update({role:item["id"] for role,item in by_role.items()})
    select(source,profile,settings)
    view,images = geometry(source,form)
    details = [form["label"]]+[v["title"] for v in form.get("modules",[]) if v["title"]!=form["label"]]
    details.extend(v["title"] for v in form.get("wearables",{}).values())
    return view,images,details

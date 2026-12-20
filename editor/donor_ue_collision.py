"""Read the cooked UE4 PhysX collision meshes, hull polygons, and simple shape parameters."""
from collections import defaultdict
from struct import pack,unpack_from

import numpy as np

from donor_gbin import require
from donor_ue_core import native,read_package,reference
from donor_ue_world import linked_level,FOLIAGE,Level,_foliage,_properties
from world_collision import collider


def _triangles(buf):
    require(len(buf)>=28 and buf[:8]==b"NXS\1MESH", "PhysX triangle header")
    version,flags,epsilon,nv,nf = unpack_from("<IIfII",buf,8)
    width = 1 if flags==7 else 2
    require(version==12 and flags in (7,11) and 0<epsilon<1 and 0<nv<=65536 and 0<nf<=3000000
            and 28+12*nv+3*nf*width<=len(buf), "PhysX triangle dimensions")
    p = np.frombuffer(buf,"<f4",nv*3,28).reshape(nv,3)
    f = np.frombuffer(buf,"u1" if width==1 else "<u2",nf*3,28+12*nv).reshape(nf,3)
    require(f.max()<nv and np.isfinite(p).all(), "PhysX triangle indices")
    return p,f


def _convex(buf):
    require(len(buf)>=56 and buf[:16]==b"NXS\1CVXM\r\0\0\0\0\0\0\0"
            and buf[16:40]==b"ICE\1CLHL\7\0\0\0ICE\1CVHL\7\0\0\0", "PhysX convex header")
    nv,ne,npoly,nidx = unpack_from("<4I",buf,40)
    first = 56+12*nv
    offset = first+20*npoly
    require(4<=nv<=255 and 4<=npoly<=255 and nidx==ne*2 and
            offset+nidx+2*ne+3*nv+100<=len(buf), "PhysX hull dimensions")
    p = np.frombuffer(buf,"<f4",3*nv,56).reshape(nv,3)
    idx = np.frombuffer(buf,"u1",nidx,offset)
    require(idx.max()<nv and np.isfinite(p).all(), "PhysX hull indices")
    triangles = []
    cursor = 0
    for i in range(npoly):
        x,y,z,d,start,n,minimum = unpack_from("<4fHBB",buf,first+20*i)
        require(n>=3 and minimum<nv and cursor==start<=nidx-n and np.isfinite([x,y,z,d]).all(),
                "PhysX hull polygon")
        polygon = idx[start:start+n]
        triangles.extend((polygon[0],polygon[j],polygon[j+1]) for j in range(1,n-1))
        cursor += n
    require(cursor==nidx, "PhysX hull polygon count")
    return p,np.asarray(triangles,dtype="<u4")


def _primitive(name,shape):
    from pssg_motion import rotation
    center = shape.get("Center",{}).get("Vector",(0.,0.,0.))
    orientation = shape.get("Orientation",{}).get("Quat",(0.,0.,0.,1.))
    require(np.isfinite(center).all() and abs(np.linalg.norm(orientation)-1)<.001, "UE4 shape transform")
    if name=="BoxElems":
        lengths = [shape[k] for k in "XYZ"]
        require(min(lengths)>0, "UE4 box lengths")
        v = np.array([[x,y,z] for x in (-.5,.5) for y in (-.5,.5) for z in (-.5,.5)])*lengths
        f = np.array([[0,1,3],[0,3,2],[4,6,7],[4,7,5],[0,4,5],[0,5,1],
                      [2,3,7],[2,7,6],[0,2,6],[0,6,4],[1,5,7],[1,7,3]])
    else:
        require(name in ("SphereElems","SphylElems"), "UE4 primitive")
        radius = shape["Radius"]
        length = shape.get("Length",0)
        require(radius>0 and length>=0, "UE4 primitive size")
        angles = np.linspace(-np.pi/2,np.pi/2,13)
        if length:
            angles = np.insert(angles,6,0)
        rings = np.arange(24)*np.pi/12
        z = np.sin(angles)*radius+np.where(np.arange(len(angles))<len(angles)//2,-.5,.5)*length
        ring = np.cos(angles)[:,None]*radius
        v = np.stack((ring*np.cos(rings),ring*np.sin(rings),np.broadcast_to(z[:,None],(len(z),24))),axis=2)
        v = v.reshape(-1,3)
        a = np.arange((len(z)-1)*24)
        b = a//24*24+(a+1)%24
        f = np.column_stack((a,b,b+24,a,b+24,a+24)).reshape(-1,3)
    return v@rotation(np.asarray([orientation],float))[0].T+center,f


def _cooked(props,raw):
    require(len(raw)>=28 and unpack_from("<I",raw,16)==(1,), "UE4 body header")
    if len(raw)==28:
        require(unpack_from("<2I",raw,20)==(0,0), "UE4 empty body")
        return
    require(len(raw)>=69 and unpack_from("<2I",raw,20)==(1,1) and
            unpack_from("<3I",raw,36)==(72,len(raw)-56,len(raw)-56), "UE4 cooked body extent")
    marker,orig,mirrored,complex_count = unpack_from("<BIII",raw,56)
    require(marker==1 and orig<=65535 and mirrored in (0,orig) and complex_count<=1,
            "UE4 cooked collision counts")
    shapes = props.get("AggGeom",{}).get("KAggregateGeom",{})
    complex_only = props.get("CollisionTraceFlag")=="CTF_UseComplexAsSimple" or not shapes
    # Failed hull cooking leaves a zero flag. Keep the two orientations in
    # lockstep and use the original hull with the instance's own transform.
    p = 69
    present = []
    for i in range(orig+mirrored):
        require(p<len(raw) and raw[p] in (0,1), "UE4 convex presence")
        flag = raw[p]
        if i<orig:
            present.append(flag)
        else:
            require(flag==present[i-orig], "UE4 mirrored hull")
        p += 1
        if not flag:
            continue
        require(p+56<=len(raw) and raw[p:p+8]==b"NXS\1CVXM", "UE4 hull offset")
        nv,ne,npoly,nidx = unpack_from("<4I",raw,p+40)
        end = p+56+15*nv+20*npoly+nidx+2*ne+100
        require(nidx==ne*2 and 4<=nv<=255 and 4<=npoly<=255 and end<=len(raw), "UE4 hull extent")
        if i<orig and not complex_only:
            yield _convex(memoryview(raw)[p:end])
        # The shipped high-vertex cylinders have a cooked Gaussian support map.
        if raw[end-16:end]==b"ICE\1SUPM\0\0\0\0ICE\1":
            require(nv==34 and raw[end:end+16]==b"GAUS"+pack("<3I",0,16,1536)
                    and end+3354<=len(raw), "UE4 convex support map")
            end += 3354
        p = end
    if complex_count:
        require(raw[p:p+8]==b"NXS\1MESH", "UE4 complex collision")
        if complex_only:
            yield _triangles(memoryview(raw)[p:])
    else:
        require(raw[p:]==bytes(12), "UE4 body footer")
    if complex_only:
        return
    for name in ("BoxElems","SphereElems","SphylElems"):
        for values in shapes.get(name,{}).values():
            for value in values:
                yield _primitive(name,value)


def body(pkg,obj):
    props,start = native(pkg,obj)
    vertices,faces = [],[]
    count = 0
    for v,f in _cooked(props,pkg.raw[start:obj.offset+obj.size]):
        vertices.append(v)
        faces.append(np.asarray(f,dtype="<u4")+count)
        count += len(v)
        require(count<=2000000,"UE4 collision vertex limit")
    if not vertices:
        return props,None
    xyz = np.concatenate(vertices).astype("<f4")[:,[0,2,1]]*.01
    return props,(xyz,np.concatenate(faces)[:,::-1])


def layers(inst):
    if inst.get("CollisionProfileName") in ("NoCollision","OverlapAll","OverlapAllDynamic") or (
            inst.get("CollisionEnabled") in ("ECollisionEnabled::NoCollision","ECollisionEnabled::PhysicsOnly")):
        return ()
    rules = inst.get("CollisionResponses",{}).get("CollisionResponse",{}).get("ResponseArray",{}).get("ResponseChannel",[])
    channels = {v["Channel"]:v.get("Response","ECR_Block") for v in rules}
    selected = []
    if channels.get("Playable",channels.get("Pawn","ECR_Block"))=="ECR_Block":
        selected.append("ground")
    if channels.get("Camera","ECR_Block")=="ECR_Block":
        selected.append("camera")
    return tuple(selected)


def _brushes(level):
    for i,obj in enumerate(level.pkg.exports,1):
        if obj.kind!="BlockingVolume":
            continue
        info,_ = _properties(level.pkg,i)
        index = level.paths[info["BrushComponent"]]
        brush,_ = _properties(level.pkg,index)
        source = level.pkg.entry(level.paths[brush["BrushBodySetup"]])
        require(source.kind=="BodySetup","UE4 volume body")
        _,shape = body(level.pkg,source)
        if shape:
            yield layers(brush.get("BodyInstance",{}).get("BodyInstance",{})),collider(*shape,[level.transform(index)])


def scene(source,pkg):
    """Apply per-instance collision channels to the original local body shapes."""
    groups = {"ground":[],"camera":[]}
    shapes = defaultdict(lambda:defaultdict(list))
    def visit(current):
        level = Level(source,current)
        for enabled,solid in _brushes(level):
            for layer in enabled:
                groups[layer].append(solid)
        for i,obj in enumerate(current.exports,1):
            if obj.kind not in ("StaticMeshComponent",FOLIAGE):
                continue
            props,start = _properties(current,i)
            ref = props.get("StaticMesh")
            if not ref or ref=="None":
                continue
            inst = props.get("BodyInstance",{}).get("BodyInstance",{})
            local = None if props.get("bUseDefaultCollision",True) and not inst else layers(inst)
            if local==():
                continue
            path = reference(source,ref)
            require(path,"UE4 collision model")
            name = ref.rsplit(".",1)[-1]
            pose = level.transform(i)
            if obj.kind==FOLIAGE:
                count = props.get("NumBuiltInstances",0)
                if not count:
                    continue
                matrices = pose@_foliage(current.raw[start:obj.offset+obj.size],count)
            else:
                matrices = pose[None]
            shapes[path][name,local].append(matrices)

    visit(pkg)
    for value in pkg.levels:
        visit(linked_level(source,pkg,reference(source,value)))
    for path,objects in shapes.items():
        current = read_package(source,path)
        meshes = {o.name:o for o in current.exports if o.kind=="StaticMesh"}
        cache = {}
        for (name,local),instances in objects.items():
            if name not in cache:
                mesh = meshes[name]
                _,p = native(current,mesh)
                require(p+14<=mesh.offset+mesh.size,"UE4 mesh body index")
                entry = current.entry(unpack_from("<i",current.raw,p+6)[0])
                require(entry and entry.kind=="BodySetup","UE4 mesh body")
                cache[name] = body(current,entry)
            props,geometry = cache[name]
            enabled = layers(props.get("DefaultInstance",{}).get("BodyInstance",{})) if local is None else local
            if geometry and enabled:
                solid = collider(*geometry,np.concatenate(instances))
                for layer in enabled:
                    groups[layer].append(solid)
    return groups

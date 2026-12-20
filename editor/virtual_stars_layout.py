"""Virtual Stars scene components, repeated placements and native collision channels."""
from collections import defaultdict
import re
import struct
import numpy as np
from virtual_stars import check
from virtual_stars_index import namespace,key


# CSD stores each transform as XYZ, XYZW, XYZ strings. A component can
# supply complete instance arrays, whose first entry is the root transform.
TRANSFORM = 0x3493fe2c
INSTANCE = 0xbee9e9f8
OBJECT = {
    "MOBJ":(0x85a5edd2,0x652ee026,0x5b147c81),
    "VOBJ":(0x86e36d9f,0x6668606b,0x5852fccc),
    "GOBJ":(0xa6d72cac,0x465c2158,0x7866bdff),
    "POBJ":(0x6b726af5,0x8bf96701,0xb5c3fba6),
}
FIELDS = ((0x4a520b85,0x031cac3b,3),(0xfec53bea,0x03415e80,4),(0x43980710,0x05a2c64a,3))


def components(raw):
    """The object name follows contiguous, sequential typed properties."""
    check(len(raw)>=12 and struct.unpack_from("<2I",raw)==(110,0x78ee6cef),"CSD header")
    total, = struct.unpack_from("<I",raw,8)
    check(0<total<=1000000 and 12+total*12<=len(raw),"CSD record count")
    end = previous = 0
    fields = []
    for match in re.finditer(rb"\xa0\x5d\xfc\x56",raw):
        pos = match.start()
        check(pos+24<=len(raw),"CSD field header")
        seq,version,component,field,n = struct.unpack_from("<5I",raw,pos+4)
        check(0<seq<=total and version==1 and pos+24+n<=len(raw),"CSD field")
        if pos!=end:
            if fields:
                yield b"",fields
                fields = []
        else:
            check(previous+1==seq,"CSD field order")
        previous,end = seq,pos+24+n
        fields.append((pos,seq,component,field,raw[pos+24:end]))
        if end+4>len(raw):
            continue
        length, = struct.unpack_from("<I",raw,end)
        if 1<=length<=128 and end+4+length<=len(raw):
            yield raw[end+4:end+4+length],fields
            fields = []
    if fields:
        yield b"",fields


def placed(raw):
    from pssg_motion import rotation
    copies = 0
    for name,properties in components(raw):
        fields = {field:(component,v) for _,_,component,field,v in properties}
        m = re.fullmatch(rb"([mvgp]obj)(\d{3})_\d{3}_(\d{4})_\d+(?:_[A-Za-z0-9_]*)?",name)
        if not m:
            continue
        kind,num,zone = m[1].decode("ascii").upper(),int(m[2]),int(m[3])
        owner,group,number = OBJECT[kind]

        def field_value(component,field):
            check(field in fields and fields[field][0]==component,"CSD component")
            return fields[field][1]

        check(int(field_value(owner,group))==zone and int(field_value(owner,number))==num,"CSD object ID")
        repeated = 0x8dd99f32 in fields
        n = int(field_value(INSTANCE,0x8dd99f32)) if repeated else 1
        copies += n
        check(0<n<=200000 and copies<=200000,"CSD placement limit")
        vectors = []
        for field,array,width in FIELDS:
            root = field_value(TRANSFORM,field).split(b",")
            check(len(root)==width,"CSD transform")
            values = root
            if repeated:
                count,sep,body = field_value(INSTANCE,array).partition(b",")
                check(sep and int(count)==n and body.count(b",")==n*width-1,"CSD vector count")
                values = body.split(b",")
                check(values[:width]==root,"CSD first placement")
            vectors.append(np.asarray(values,dtype=float).reshape(n,width))
        pos,q,scale = vectors
        mats = np.repeat(np.eye(4)[None],n,axis=0)
        mats[:,:3,3] = pos
        mats[:,:3,:3] = rotation(q)*scale[:,None,:]
        check(np.isfinite(mats).all(),"CSD transform values")
        yield f"MODEL/MAP/{zone:04}/{kind}_{num:03}/model",mats


def instances(source,archive,scene):
    groups = defaultdict(list)
    for path,mats in placed(scene):
        for i in dict.fromkeys((archive,55,56)):
            j = source.find(i,"mdl",key(namespace(i)+path))
            if j is not None:
                source.register(i)
                check(source.label(i,j)==path+".mdl","CSD model")
                groups[i,j].append(mats)
                break
        else:
            raise ValueError(f"Virtual Stars · {path}")
    return {k:np.concatenate(values) for k,values in groups.items()}


def collision_flags(data):
    check(len(data)>=16,"collision presets")
    version,typ,count,n = struct.unpack_from("<4I",data)
    check((version,typ,count)==(110,0x150964aa,n+1) and 0<n<=512,"collision count")
    pos = 16
    result = {}
    for _ in range(n):
        check(pos+24<=len(data),"collision item")
        kind,_,_,_,_,length = struct.unpack_from("<6I",data,pos)
        pos += 24
        check(kind==0x86608bff and 0<length<=512 and pos+length+4<=len(data),"collision label")
        label = data[pos:pos+length]
        pos += length
        desc, = struct.unpack_from("<I",data,pos)
        pos += 4+desc
        check(label not in result and pos+8<=len(data),"collision description")
        mask, = struct.unpack_from("<I",data,pos)
        pos += 8
        result[label] = mask
    return result


def layers(data,presets):
    from viir_world import cms
    from world_collision import collider
    xyz,indices,counts,labels = cms(data)
    # Patches can reorder the list and keep an unused col_area02 preset.
    flags = collision_flags(presets)
    check(set(labels)<=flags.keys(),"CMS preset links")
    result = {"ground":[],"camera":[]}
    pos = 0
    for name,count in zip(labels,counts):
        end = pos+count//3
        # The low two bits are surface and camera. Footstep, area and
        # fall volumes are separate gameplay triggers, not walkable floors.
        mask = flags[name]
        ground = name in (b"col_ground",b"col_groundR",b"col_slope") and mask&1
        camera = mask&2
        if ground or camera:
            group = collider(xyz,indices[pos:end])
            if group is not None:
                if ground:
                    result["ground"].append(group)
                if camera:
                    result["camera"].append(group)
        pos = end
    check(all(result.values()),"CMS empty")
    return result

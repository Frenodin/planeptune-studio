"""Read the authored Gx MPK tracks in Virtual Stars and VIIR, including camera and prop rigs."""
import base64
import re
import struct
import numpy as np

from donor_gbin import require
from virtual_stars_data import directory

# The editor reads at most 32 MiB of JSON. Preserve every sample of long
# clips, with consecutive ranges small enough for both values and keys.
FPS = 30
MAX_FLOATS = 5350000
MAX_FRAMES = 3600


def sections(span):
    p,q,count,n = span
    fixed = 112*(n+2)  # 9 single-float channels with headers and an empty W
    extra = q-p-fixed
    require(count>0 and extra>=0 and (not extra if count==1 else extra%(4*(count-1))==0),
            "Gx MPK channel lengths")
    moving = extra//(4*max(count-1,1))
    require(moving<=9*(n+2),"Gx MPK channel count")
    vectors = 3*(n+2)
    # A key contains a time and three values. A static vector has just one
    # such key, regardless of the number of frames in the clip.
    limit = min(MAX_FRAMES,(MAX_FLOATS-4*vectors)//(3*vectors+4*min(vectors,moving)))
    start = 0
    while start<count:
        stop = min(count,start+limit)
        if stop+1==count and limit>2:
            stop -= 1
        yield start,stop
        start = stop


def members(spans,labels):
    for k,span in enumerate(spans,1):
        title = labels[k] if len(labels)==len(spans)+1 else "MPK"
        for start,end in sections(span):
            suffix = "" if end-start==span[2] else f"   [{start+1}–{end}]"
            yield f"{k:03}   {title}"+suffix,(span,start,end)


def floats(array):
    return base64.b64encode(np.asarray(array,dtype="<f4").tobytes()).decode("ascii")


def channels(raw,span,start,end,bones):
    """Emit the two preceding MPK tracks and each node, in original order.

    Rotation is not XYZ Euler data. Gx stores azimuth, elevation and half
    the rotation angle in multiples of pi. Keep these coordinates intact.
    """
    p,q,count,n = span
    require(0<=start<end<=count and 0<=p<q<=len(raw) and len(bones)==n,"Gx MPK range")
    frames = end-start
    times = (np.arange(frames,dtype=np.float64)/FPS).astype("<f4")
    total = 0
    for track,bone in enumerate(("MPK [-2]","MPK [-1]",*bones)):
        for kind in (1,7,5):
            if kind==5:
                require(p+4<=q and raw[p:p+4]==bytes(4),"Gx rotation layout")
                p += 4
            offsets = []
            constant = True
            values = np.empty((frames,3),"<f4")
            for axis in range(3):
                require(p+8<=q,"Gx MPK sample header")
                size,length,fmt = struct.unpack_from("<IHH",raw,p)
                require(length==count and ((size==2 and fmt==4) or (size==count+1 and fmt==8))
                        and p+4+size*4<=q,"Gx MPK sample encoding")
                offset = p+8
                if fmt==8:
                    constant = False
                    offset += 4*start
                values[:,axis] = np.frombuffer(raw,"<f4",1 if fmt==4 else frames,offset)
                offsets.append(offset)
                p += 4+4*size
            keys = np.empty((1 if constant else frames,4),"<f4")
            keys[:,0] = times[:len(keys)]
            keys[:,1:] = values[:len(keys)]
            total += values.size+keys.size
            require(total<=MAX_FLOATS and np.isfinite(values).all(),"Gx MPK values")
            variation = float(np.ptp(values.astype(np.float64),axis=0).max())
            yield dict(track=track,name=bone,axis=kind,offset=offsets[0],offsets=offsets,components=3,
                       variation=variation,values=floats(values),keys=floats(keys),keyStride=4)
    require(p==q,"Gx MPK track extent")


def clip_names(source,i,j,count):
    from viir_names import clips
    pair = source.groups.get((i,j))
    if pair:
        index,tag,names = pair
        require(clips(source.read(i,index,"csh"))==names and len(names)==count+1,"Gx MPK clip names")
        return tag,names
    # Additional actor variations can share the preceding CSH. VR cameras,
    # accessories, and room objects also use their own named base poses.
    rows = source.table(i)[1]
    k = j-1
    if k>=0 and rows[k][2]=="mpk":
        k -= 1
    while k>=0 and k>=j-4 and rows[k][2] in ("mip","mik"):
        k -= 1
    candidates = [k]
    if source.game==21 and i in (53,56,60):
        # VIIR skill effects and equipment store the CSH after the MPK.
        candidates.append(j+1)
    for k in candidates:
        if not (0<=k<len(rows) and rows[k][2]=="csh" and rows[k][1]<=1<<20):
            continue
        try:
            names = clips(source.read(i,k,"csh"))
        except ValueError:
            continue
        if match:=re.fullmatch(r"_(\w{1,32})_basepose",names[0]):
            if len(names)==count+1:
                return match[1],names
            if k<j:
                return match[1],[]
    return "",[]


def models(source,i,j,tag):
    """Prefer a direct character key, followed by nearby control or prop models."""
    from viir_names import key,qualified
    from virtual_stars_index import namespace
    from virtual_nodes import SIZES
    stars = source.game==12
    if re.fullmatch(r"[CATW]\d{3,5}",tag):
        owners = (i,7 if tag=="C910" else 9 if tag=="C920" else 54) if stars else (i,55)
        folder = "CHARA" if tag[0]=="C" else "ATTACH"
        for owner in dict.fromkeys(owners):
            if owner not in source.archives:
                continue
            path = f"MODEL/{folder}/{tag}/{tag}"
            address = key(namespace(owner)+path if stars else qualified(owner,path))
            for kind in (("mdl",) if stars else ("mdlx","mdl")):
                k = source.find(owner,kind,address)
                if k is not None:
                    yield owner,k
    if not stars and i in (55,59) and tag=="C112":
        # C112 ships paired MPKs. The shorter one shares the exact 176
        # parent links and local positions of C111's first facial model.
        address = key(qualified(i,"MODEL/CHARA/C111/FA001/C111_FA001"))
        k = source.find(i,"mdlx",address)
        if k is not None:
            yield i,k
    if not stars and i in (58,62) and re.fullmatch(r"\d{3}",tag):
        address = key(qualified(i,f"MODEL/ROOM/LAYOUT/{tag}/model"))
        for kind in ("mdlx","mdl"):
            k = source.find(i,kind,address)
            if k is not None:
                yield i,k
    rows = source.table(i)[1]
    near = range(max(0,j-96),min(len(rows),j+(64 if not stars and i in (58,62) else 7)))
    adjacent = sorted((k for k in near if rows[k][2] in ("mdl","mdlx")),key=lambda k:abs(j-k))
    for k in adjacent:
        yield i,k
    if tag.endswith("Camera"):
        for k,r in enumerate(rows):
            if r[2] not in ("mdl","mdlx"):
                continue
            if (r[3] in SIZES if stars else source.label(i,k).endswith(".nodes")):
                yield i,k


def model(source,i,j):
    """Read only the skeleton prefix, independently of the model's render format."""
    from viir import payload
    from viir_mesh import hierarchy
    from virtual_stars_mesh import skeleton
    archive,rows = source.table(i)
    row = rows[j]
    stars = source.game==12
    if stars:
        row = row[:3]+row[4:]
    with source.path(archive).open("rb") as stream:
        raw = payload(stream,row,262144)
    require(len(raw)>=52,"Gx MDL header")
    text,pal,n = struct.unpack_from("<3I",raw)
    first = 52 if stars else 44
    at = first+text+pal
    require(0<text<=65536 and 0<n<=512 and at+192*n<=len(raw),"Gx MDL bones")
    if stars:
        names = raw[first:first+text].rstrip(b"\0").decode("ascii").split("\0")
        require(len(names)==n,"Gx MDL names")
        parents,_ = skeleton(raw,at,n,names,True,True)
    else:
        rig = hierarchy(raw,text,pal,n)
        names,parents = rig["bones"],rig["parents"]
    start = 8 if stars else 4
    local = np.frombuffer(raw,"<f4",count=n*16,offset=at).reshape(n,16)
    return names,parents,local[:,start:start+3].copy()


def skeleton(source,i,j,tag,raw,n,h,end):
    parents = [struct.unpack_from("<H",raw,h+4+3*k)[0]-1 for k in range(n)]
    positions = np.frombuffer(raw,"<f4",count=n*7,offset=end-n*28).reshape(n,7)[:,:3]
    require(np.isfinite(positions).all() and all(-1<=p<k for k,p in enumerate(parents)),"Gx MPK rig")
    cache = source.__dict__.setdefault("_gx_chart_rigs",{})
    for owner,k in dict.fromkeys(models(source,i,j,tag)):
        key = owner,k
        if key not in cache:
            try:
                cache[key] = model(source,owner,k)
            except (ValueError,struct.error):
                cache[key] = None
        if not cache[key]:
            continue
        bones,links,coords = cache[key]
        stem = source.label(owner,k).rsplit(".",1)[0]
        if len(bones)!=n:
            # C095 and C161 omit trailing locators. C701 has one additional
            # root-level channel without an MDL name. Keep a numerical label
            # for the extra track and require an exact common prefix.
            m = min(n,len(bones))
            if (tag.startswith("C") and stem.endswith(f"/{tag}/{tag}") and abs(n-len(bones))<=2
                    and parents[:m]==links[:m] and np.allclose(positions[:m],coords[:m],atol=.0001,rtol=0)
                    and all(b.startswith("LOC_") for b in bones[m:]) and not any(parents[m:])):
                return bones[:m]+[f"MPK [{t:03}]" for t in range(m,n)],source.name(owner,k)
            continue
        delta = np.max(np.abs(positions-coords),axis=1)
        if not np.isfinite(delta).all():
            continue
        # A camera's neutral MPK stores a 35-degree FOV, while its model
        # holds (1, 0, -5). The play and speech control defaults also differ.
        # Identify this flat control rig by its exact node list and links.
        if (n in (43,52,93,94,205) and bones[:5]==["jointroot_000","FOVY","ROT_Z","LOOK","EYE"]
                and links==parents==[-1]+[0]*(n-1) and np.allclose(positions[1],[35,0,0])):
            return bones,source.name(owner,k)
        # A graph only needs node identities. A matching authored actor code
        # and identical parent list are authoritative even where the neutral
        # pose differs. Motion retargeting retains its stricter bind checks.
        if parents==links and tag and (stem.endswith(f"/{tag}/{tag}") or
                stem.endswith(f"/LAYOUT/{tag}/model") or
                tag=="model" and stem.endswith("/model") and abs(k-j)<=3):
            return bones,source.name(owner,k)
        if (tag=="model" and parents==links and owner==i and i in (58,62) and 0<k-j<=32
                and "/ROOM/LAYOUT/" in stem and delta.max()<.01):
            # The room model's generic animation precedes the named event
            # clips. Confirm the layout code before borrowing the node list.
            following,_ = clip_names(source,i,j+2,0)
            if following and stem.endswith(f"/LAYOUT/{following}/model"):
                return bones,source.name(owner,k)
        if tag=="C112" and "/C111/" in stem:
            if parents==links and delta.max()<=.0001:
                return bones,source.name(owner,k)
            continue
        for a,b in enumerate(bones):
            # Authored patch variants can relocate attachment locators.
            if b.startswith("LOC_") and tag.startswith("C"):
                continue
            limit = .033 if tag=="C510" and ("elbowtrans_" in b or "_CE_center_" in b) else .0001
            if parents[a]!=links[a] or delta[a]>limit:
                break
        else:
            return bones,source.name(owner,k)
    return [],""


def describe(source,archive,name,index,member=None):
    """Return one selected clip, using the editor's sampled motion chart schema."""
    require(source.game in (12,21),"Gx motion source")
    i,j,child = source.resolve(archive,name,index,("mpk",))
    require(child is None,"Gx MPK member")
    raw = source.read(i,j,"mpk")
    n,h,end,spans = directory(raw)
    tag,labels = clip_names(source,i,j,len(spans))
    choices = dict(members(spans,labels))
    require(0<len(choices)<=4096,"Gx MPK clips")
    if member is None:
        member = next(iter(choices))
    require(member in choices,"Gx MPK selection")
    span,start,stop = choices[member]
    actual = span[3]
    # The second actor of a duet may use a shorter set of channels. Do not
    # assign it the other actor's joint names just because it shares a file.
    bones,path = skeleton(source,i,j,tag,raw,n,h,end) if n==actual else ([],"")
    if not bones:
        bones = [f"MPK [{k:03}]" for k in range(actual)]
    rows = list(channels(raw,span,start,stop,bones))
    return dict(members=list(choices),member=member,skeleton=path,coordinates="Gx",
                tracks=actual+2,step=1/FPS,seconds=(stop-start)/FPS,frames=stop-start,
                firstFrame=start,sourceFrames=span[2],channels=rows)

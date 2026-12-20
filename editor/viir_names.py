"""VIIR paths from SSKK/MDC references. Keep the GDAT index when a name is unavailable."""
import re
import struct
from viir import check, payload


def key(path):
    # Same extensionless Gx lookup as virtual_world.key, without loading the scene renderer.
    value = 37
    for ch in path:
        value = (37*value+ord(ch)) & 0xffffffff
    return value


def qualified(i, path):
    if "/CHARA/C023/" in path:
        path = path.replace("/Texture/","/TEXTURE/")
    if path.startswith("ATTACH/"):
        path = "MODEL/"+path
    if re.match(r"[ATW][0-9]{4,5}/",path):
        path = "MODEL/ATTACH/"+path
    if 59 <= i <= 62 and path.startswith("MODEL/"):
        path = "MODEL_L/"+path[6:]
    return path


def model_name(i, data):
    if data[12:23] != b"SSKKArchive":
        return None
    match = re.search(rb"material:(?:original/)?([\w/.-]+)\.mdlx?\.dae:",data)
    if match:
        name = match[1].decode("ascii")
        if not {"..","."}.intersection(name.split("/")):
            return qualified(i,name)
    match = re.search(rb"(MODEL:[\w:]+):Material:",data)
    if match:
        name = match[1].decode("ascii").replace(":","/")
        return qualified(i,name+"/"+(name.split("/")[-1] if "/CHARA/" in name else "model"))


def tex_paths(i, data):
    # SSKK strings are length-prefixed. The field after a four-byte-aligned
    # filename can start immediately, with no trailing NUL.
    for match in re.finditer(rb"([\w/.-][\w/. -]*)\.dds",data):
        if match.start() < 4 or struct.unpack_from("<I",data,match.start()-4)[0] != len(match[0]):
            continue
        name = qualified(i,match[1].decode("ascii"))
        if set(name.split("/")).intersection({"",".",".."}):
            continue
        if "/" in name:
            yield name
    for raw in re.findall(rb"(MODEL(?:_L)?(?:/|:)[\w/:]+)\0",data):
        name = qualified(i,raw.decode("ascii").replace(":","/"))
        if "/TEXTURE/" in name:
            yield name


def clips(data):
    """Gx CSH string array with offsets and padded four-byte lengths."""
    check(len(data) >= 12, "clip list")
    version, n, fields = struct.unpack_from(">3I",data)
    check(version == fields == 1 and 1 <= n <= 2048 and 12+8*n <= len(data), "clip count")
    result = []
    pos = 12+8*n
    for j in range(n):
        off, size = struct.unpack_from(">2I",data,12+j*8)
        check(off == pos and 0 < size <= 128 and off+4*size <= len(data), "clip bounds")
        pos += 4*size
        label = data[off:pos].split(b"\0",1)[0].decode("ascii")
        check(label and label.isprintable(), "clip name")
        result.append(label)
    check(pos == len(data), "clip table")
    return result


def map_names(source, i):
    from rebirth_hero import table
    data = source.read(63,source.find(63,"gbin",0x36d543a7),"gbin")
    names = {}
    for pair in table(data,200)[0]:
        code, area = struct.unpack_from("<HH",pair,8)
        stem = qualified(i, f"MODEL/MAP/{code:04}/{area:03}/collision")
        names[key(stem)] = stem
    return names


def register(source,i):
    from gx_sequences import collect
    archive, rows = source.table(i)
    labels = source.labels
    sequences = {}
    stems = {}
    if i == 51:
        from viir_people import portrait_id,portrait_name
        for slot,count in (("normal",16),("hdd",16),("next",4)):
            for pid in range(1,count+1):
                j = source.find(i,"tex",portrait_id(pid,slot))
                if j is not None:
                    labels[i,j] = portrait_name(pid,slot)
    if i in (57,61):
        stems.update(map_names(source,i))
        for number in (1,6):
            name = qualified(i,f"MODEL/MAP/0100/DOBJ_{number:03}/model")
            stems[key(name)] = name
    if i in (58,62):
        room = qualified(i,"MODEL/ROOM/0100/001/collision")
        stems[key(room)] = room
    refs = set()
    seen = set()
    motion = None
    with source.path(archive).open("rb") as f:
        for j,row in enumerate(rows):
            _, size, kind, address, fmt = row
            if kind in ("sskk","sskkx") and address not in seen:
                seen.add(address)
                data = payload(f,row)
                stem = model_name(i,data)
                if stem and key(stem) == address:
                    stems[address] = stem
                refs.update(tex_paths(i,data))
            elif kind in ("mdc","mdcx") and address not in stems:
                # Most enemy models and some accessories omit SSKK entirely.
                # Their own texture folders identify the MDL only on a key match.
                data = payload(f,row)
                for raw in re.findall(rb"((?:MODEL(?:_L)?|GAME)/[\w/]+)/TEXTURE/([\w/ ]+)\0",data):
                    folder,filename = (part.decode("ascii") for part in raw)
                    folder = qualified(i,folder)
                    stem = folder+"/"+folder.split("/")[-1]
                    if key(stem) == address:
                        stems[address] = stem
                    refs.add(folder+"/TEXTURE/"+filename)
            elif kind in ("mdl","mdlx") and size < 32768:
                data = payload(f,row,128)
                if data.startswith(b"jointroot_000\0FOVY\0",44) and struct.unpack_from("<2I",data,32)==(224,12):
                    labels[i,j] = f"MOTION/CAMERA/{address:08x}-{kind}.nodes"
            elif kind == "msqp":
                collect(source,i,payload(f,row),sequences)
            elif kind == "csh":
                try:
                    names = clips(payload(f,row))
                    base = re.fullmatch(r"_(C[0-9]{3,5}|Camera)_basepose",names[0])
                    motion = (j,base[1],names) if base else None
                except ValueError:
                    motion = None
            elif kind == "mpk" and motion:
                k,code,names = motion
                motion = None
                if j-k <= 5 and struct.unpack_from("<I",payload(f,row,4))[0] == len(names):
                    source.groups[i,j] = (k,code,names)
                    suffix = re.sub(r"[^a-zA-Z0-9_-]","_",names[1] if len(names)>1 else names[0])
                    stem = f"MOTION/{code}/{j:05}_{suffix}"
                    labels[i,k] = stem+".csh"
                    labels[i,j] = stem+".mpk"
            elif kind == "cl3":
                files = source.folder(i,j,f)
                main = next((title for title,_,_ in files if title.lower().endswith("main.dat")),None)
                if main:
                    labels[i,j] = f"SCRIPT/{address:08x}/{main[:-4]}.cl3"
    labels.update((pair,path) for pair,path in sequences.items() if path)
    for j,(_,_,kind,address,_) in enumerate(rows):
        if address in stems and kind in ("sskk","sskkx","mdc","mdcx","mdl","mdlx","cms","collision"):
            labels[i,j] = stems[address]+"."+kind
    for name in refs:
        j = source.find(i,"tex",key(name))
        if j is not None:
            labels[i,j] = name+".tex"
    if i in (55,59):
        for stem in set(stems.values()):
            if "/CHARA/" not in stem:
                continue
            folder = stem.rsplit("/",1)[0]
            name = folder+"/FACE/face"
            j = source.find(i,"anm",key(name))
            if j is not None:
                labels[i,j] = name+".anm"
            for filename in ("parts_00","base_00"):
                name = folder+"/FACE/001/"+filename
                j = source.find(i,"tex",key(name))
                if j is not None:
                    labels[i,j] = name+".tex"

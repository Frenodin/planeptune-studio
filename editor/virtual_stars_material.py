"""Virtual Stars MDC/SSKK material bindings, including patch-local and shared textures."""
import re
import struct
from virtual_stars import check
from virtual_stars_index import namespace
from viir_names import key
from viir_material import bindings,descriptor


def owner_of(path):
    if match:=re.match(r"PATCH/JP/1(\d\d)/",path):
        return int(match[1])
    if path.startswith("MODEL/MAP/"):
        return 56 if path.split("/")[2] in ("EDIT","6100","6200","7000","8000") else 55
    if path.startswith("MODEL/CHARA/C91"):
        return 7
    if path.startswith("MODEL/CHARA/C92"):
        return 9
    if path.startswith("MODEL/ATTACH/A4482/"):
        return 8
    if path.startswith(("MODEL/CHARA/","MODEL/ATTACH/")):
        return 54
    if path.startswith("GAME/RES/"):
        return 53
    if path.startswith("SYSTEM/"):
        return 51


def locate(source,i,path,role):
    # A patch can refer to an older patch or to the base model. The same
    # asset may also be present locally. Check the entire qualified CSH key.
    base = owner_of(path)
    names = [path]
    if path.startswith("RES/DUNGEON/EOD/BG/"):
        names = [path.replace("RES/DUNGEON/EOD/BG/","GAME/RES/DUNGEON/EOD/BG/BG/")]
    if "/MAP/" in path:
        names.append(re.sub(r"/TEXTURE/\d{3}/","/TEXTURE/",path))
    for owner in dict.fromkeys((i,base)):
        if owner is None or owner not in source.archives:
            continue
        for name in dict.fromkeys(names):
            address = name if name.startswith("PATCH/") else namespace(owner)+name
            j = source.find(owner,"tex",key(address))
            if j is not None:
                return reference(source,owner,j,path,role)


def reference(source,i,j,path,role):
    source.register(i)
    return dict(path=source.name(i,j),index=source.starts[i]+j,archive=source.archives[i],
                game=12,role=role,original=path+".dds")


def metadata(source,i,j,mdc,raw):
    """Locate only the descriptor with the same model and material table."""
    rows = source.table(i)[1]
    if j>=2 and rows[j-2][2]=="bin" and rows[j-2][4]==rows[j][4]:
        return i,source.read(i,j-2,"")
    source.register(i)
    stem = source.label(i,j).removesuffix(".mdl")
    if stem.startswith("MODEL/CHARA/"):
        prior = owner_of(stem)
        member = source.find(prior,"mdl",key(namespace(prior)+stem)) if prior and prior!=i else None
        if member is not None and member>=2:
            other = source.table(prior)[1]
            if [r[2] for r in other[member-2:member]]==["bin","mdc"] and len({r[4] for r in other[member-2:member+1]})==1:
                base = source.read(prior,member-1,"mdc")
                size = struct.unpack_from("<I",mdc)[0]
                if mdc[:8]==base[:8] and mdc[48:48+size]==base[48:48+size]:
                    return prior,source.read(prior,member-2,"")
    # One costume has an additional unlabelled copy just before the complete
    # SSKK/MDC/MDL triplet. Require byte-for-byte identical MDL and MDC.
    if (j+3<len(rows) and [r[2] for r in rows[j+1:j+4]]==["bin","mdc","mdl"]
            and len({r[4] for r in rows[j+1:j+4]})==1 and rows[j+3][3]==len(raw)
            and source.read(i,j+2,"mdc")==mdc and source.read(i,j+3,"mdl")==raw):
        return i,source.read(i,j+1,"")
    return i,None


def materials(source,i,j,raw):
    source.register(i)
    rows = source.table(i)[1]
    check(1<=j<len(rows) and rows[j-1][2]=="mdc" and rows[j][2]=="mdl"
          and rows[j-1][4]==rows[j][4],"MDC identity")
    mdc = source.read(i,j-1,"mdc")
    defaults = {}
    slots = bindings(mdc,defaults)
    owner,sskk = metadata(source,i,j,mdc,raw)
    extra = descriptor(owner,sskk,slots) if sskk else {}
    result = {}
    for number,(label,(diffuse,mdc_paths)) in enumerate(slots.items()):
        paths = list(dict.fromkeys(mdc_paths+extra.get(label,[])))
        if not diffuse:
            choices = [p for p in paths if p.lower().endswith("_c") and not p.lower().endswith("_e_c")]
            if len(choices)==1:
                diffuse = choices[0]
        if diffuse:
            paths = [diffuse]+[p for p in paths if p!=diffuse]
        refs = []
        for path in paths:
            role = "colour" if path==diffuse else "reference"
            ref = locate(source,owner,path,role)
            if (not ref and path=="MODEL/MAP/9999/test/TEXTURE/color_c" and i==53 and len(slots)==1
                    and label=="hasyazimen" and rows[j][4]==0xd43280c4 and j+2<len(rows)
                    and rows[j+1][2:5]==("tex",196,0xaca37670) and rows[j+2][2]=="CL3"):
                # Isolated SSKK/MDC/MDL/TEX group. Keep the actual 16x16
                # colour sheet's archive ID since the DAE uses a test path.
                ref = reference(source,i,j+1,path,role)
            if ref:
                if not any(r["index"]==ref["index"] for r in refs):
                    refs.append(ref)
            elif role=="colour":
                raise ValueError(f"Virtual Stars · {path}")
        if not diffuse and label in defaults:
            refs.insert(0,dict(role="constant",path=f"gMaterialColor/{i:03}-{j}-{label}",rgba=defaults[label]))
        result[number] = label,refs
    return result


def colour(source,refs):
    if refs and refs[0]["role"]=="constant":
        from PIL import Image
        return Image.new("RGBA",(4,4),refs[0]["rgba"])
    check(refs and refs[0]["role"]=="colour","surface colour")
    ref = refs[0]
    i = int(ref["path"].split("/",1)[0])
    from viir_image import texture
    return texture(source.read(i,ref["index"]-source.starts[i],"tex"))

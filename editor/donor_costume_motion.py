"""Per-outfit motion folders for PC and console ISM2 players."""
import re
from donor_gbin import require


def directory(mesh):
    return mesh.rsplit("/",1)[0]


def pc_paths(source):
    """Keep DLC-only members and ambiguous overrides out of the default roster."""
    cached = getattr(source,"_pc_motion_paths",None)
    if cached is not None:
        return cached
    index = {}
    chosen = "data/GAME200000.pac" if source.game==5 else None
    for path in source.entries:
        match = re.fullmatch(r"(model/chara/\d+)/motion/([0-9]{3,4})\.cl3",path)
        if not match:
            continue
        try:
            row = source.choose(path,chosen)
        except ValueError:
            continue
        if row.size:
            index.setdefault(match[1],{})[match[2]] = (chosen,path)
    source._pc_motion_paths = index
    return index


def outfit_clips(items,mesh,paths):
    native = set(paths.get(directory(mesh),{}))
    for item in items:
        local = set(paths.get(directory(item["mesh"]),{}))
        # A local clip takes precedence for an ID present in both folders.
        # Only the owning player's database form can supply an absent ID.
        if local!=native:
            item["clips"] = sorted(local | native)
            if native-local:
                item["nativeClips"] = sorted(native-local)


def replace_mesh(form,item):
    if form["mesh"]!=item["mesh"]:
        form["motionOrigin"] = form["mesh"]
    for field in ("mesh","textureRoot","modelId","textureSet"):
        form[field] = item[field]


def locate(paths,form,code):
    require(isinstance(code,str) and re.fullmatch(r"[0-9]{3,4}",code),"Motion ID")
    for field in ("mesh","motionOrigin"):
        if field in form:
            match = paths.get(directory(form[field]),{}).get(code)
            if match:
                return match
    raise ValueError("Unknown motion for character and form")


def pc_entry(source,form,selection):
    code = str(selection)
    require(re.fullmatch(r"[0-9]{1,4}",code),"CL3 ID")
    archive,path = locate(pc_paths(source),form,code.zfill(3))
    require(archive==form.get("meshArchive"),"Motion archive")
    return source.choose(path,archive)

"""Read the paired Gx collision mesh and presets from the exact game section."""
import re
import struct
import numpy as np
from PIL import Image
from classic_world import png
from donor_gbin import require
from donor_structured import fields, record
from viir_world import cms, flags
from virtual_stars_layout import collision_flags


def supported(game, name):
    return game in (12, 21) and name.partition("#")[0].lower().endswith(
        ("/collision.cms", "/collision.bin" if game == 12 else "/collision.collision"))


def presets(data):
    require(len(data) >= 16, "Preset header")
    version, kind, total, count = struct.unpack_from("<4I", data)
    require((version, kind, total) == (110, 0x150964AA, count + 1) and 0 < count <= 512,
            "Preset count")
    result = []
    pos = 16
    for _ in range(count):
        start = pos
        require(pos + 24 <= len(data), "Preset item")
        kind, ident, version, slot, option, n = struct.unpack_from("<6I", data, pos)
        pos += 24
        require(kind == 0x86608BFF and 0 < n <= 512 and pos+n+4 <= len(data), "Preset label")
        name = data[pos:pos+n]
        pos += n
        size, = struct.unpack_from("<I", data, pos)
        pos += 4
        require(size <= 4096 and pos+size+8 <= len(data), "Preset note")
        note = data[pos:pos+size].decode("cp932", "replace")
        pos += size
        mask, group = struct.unpack_from("<2I", data, pos)
        pos += 8
        result.append((name, dict(offset=start, id=ident, version=version, slot=slot,
                                  option=option, description=note, mask=mask, group=group)))
    return result, data[pos:]


def scene_presets(source, archive, name, index):
    """Some VIIR scenes supply presets and a CSD under one path, without a CMS."""
    require(source.game == 21 and not supported(21, name), "Scene preset source")
    i,j,k = source.resolve(archive, name, index, ("collision",))
    require(k is None, "Scene preset identity")
    address, fmt = source.table(i)[1][j][-2:]
    scene = source.find(i, "csd", address)
    require(fmt == 0x150964AA and scene is not None and source.find(i, "cms", address) is None,
            "Scene preset link")
    target = source.name(i, scene)
    settings, tail = presets(source.read(i, j, "collision"))
    require(len(tail) >= 12, "Scene preset footer")
    n, = struct.unpack_from("<I",tail)
    require(0 < n <= 512 and n+12 == len(tail), "Scene preset path")
    path = tail[4:4+n].decode("cp932")
    require(sorted(entry["slot"] for _,entry in settings) == list(range(len(settings))),
            "Scene preset slots")
    yield record("CSD","CSD_PRESETS",0,target,fields(dict(scene=target,preset=path,
        pathId=f"{address:08X}",slots=len(settings),footer=tail[-8:].hex(),cms=None)),target)
    for label,entry in settings:
        title=label.decode("cp932")
        yield record(entry["slot"],"CSD_PRESET",entry["offset"],
                     f"{title}   ·   0x{entry['mask']:X}",fields(dict(entry,label=title)))


def _color(label):
    label = label.lower()
    for prefix, color in (("col_ground", "46AB94"), ("col_camera", "5F89E9"),
                          ("col_wal", "D57264"), ("col_area", "AD81E7"),
                          ("col_slope", "A6CE73"), ("col_fall", "C14E87"),
                          ("col_jump", "F2B344"), ("col_footstep", "68C4CD")):
        if label.startswith(prefix):
            return "#"+color
    return "#8993A4"


class Collision:
    def __init__(self, source, archive, name, index):
        game = source.game
        require(supported(game, name), "Collision source")
        is_mesh = name.partition("#")[0].lower().endswith(".cms")
        preset_type = "bin" if game == 12 else "collision"
        i,j,_ = source.resolve(archive, name, index, ("cms" if is_mesh else preset_type,))
        j += 0 if is_mesh else 1
        table = source.table(i)[1]
        require(0 < j < len(table) and table[j][2] == "cms" and table[j-1][2] == preset_type,
                "Collision pair")
        if game == 12:
            require(table[j-1][-1] == 0x150964AA, "Collision type")
        self.geometry = source.name(i,j)
        self.settings = source.name(i,j-1)
        require(self.geometry.rsplit("/", 1)[0] == self.settings.rsplit("/", 1)[0] and
                supported(game, self.geometry) and supported(game, self.settings), "Collision section")
        self.is_mesh = is_mesh
        data = source.read(i,j,"cms")
        config = source.read(i,j-1,"" if game == 12 else preset_type)
        self.xyz, self.faces, counts, labels = cms(data)
        self.header = struct.unpack_from("<14I",data)
        settings, self.tail = presets(config)
        # Virtual Stars reorders labels, sometimes leaving unused presets.
        # VIIR may repeat a name, so use the explicit slot stored by the game.
        if game == 12:
            masks = collision_flags(config)
            require(set(labels) <= masks.keys(), "CMS labels")
            lookup = dict(settings)
        else:
            flags(config, labels)
            lookup = {v["slot"]: v for _,v in settings}
        self.parts = []
        used = set()
        first = 0
        for slot, (n, label) in enumerate(zip(counts, labels)):
            end = first + n//3
            style = lookup[label if game == 12 else slot]
            used.add(style["offset"])
            self.parts.append((label.decode("cp932","replace"), first, end, style))
            first = end
        self.extra = [(name.decode("cp932", "replace"), row) for name,row in settings
                      if row["offset"] not in used]

    def rows(self):
        v,f,a,b,tree,lo,hi,nv,nf,size,table,n,names,lengths = self.header
        link = self.settings if self.is_mesh else self.geometry
        yield record("CMS","CMS",0,link,fields(dict(geometry=self.geometry,presets=self.settings,
            vertices=nv,triangles=nf//3,groups=n,unusedPresets=len(self.extra),treeOffset=tree,
            treeBytes=size,minimum=self.xyz.min(axis=0).tolist(),maximum=self.xyz.max(axis=0).tolist(),
            trailingBytes=self.tail.hex())),link)
        for slot,(label,start,end,preset) in enumerate(self.parts):
            ids = self.faces[start:end].reshape(-1)
            pts = self.xyz[ids]
            details = dict(preset, label=label, previewColour=_color(label), cmsSlot=slot,
                           triangles=end-start, firstTriangle=start, indexOffset=f+12*start,
                           minimum=pts.min(axis=0).tolist(),maximum=pts.max(axis=0).tolist())
            yield record(slot,"CMS_GROUP",table+4*slot if self.is_mesh else preset["offset"],
                         f"{label}   ·   {end-start}   ·   0x{preset['mask']:X}", fields(details))
        for label,entry in self.extra:
            yield record(entry["id"],"CMS_UNUSED",entry["offset"],label,fields(entry))
        if not self.is_mesh:
            return
        for label,start,end,preset in self.parts:
            for j in range(start,end,64):
                stop = min(j+64,end)
                text = "\n".join(f"{j+k}   {int(x)} {int(y)} {int(z)}"
                                 for k,(x,y,z) in enumerate(self.faces[j:stop]))
                yield record(j,"CMS_FACES",f+12*j,f"{label}   ·   {j}…{stop-1}",text)
        for j in range(0,nv,64):
            stop = min(j+64,nv)
            text = "\n".join(f"{j+k}   {x:.9g} {y:.9g} {z:.9g}"
                             for k,(x,y,z) in enumerate(self.xyz[j:stop]))
            yield record(j,"CMS_XYZ",v+16*j,f"XYZ   ·   {j}…{stop-1}",text)

    def mesh(self, selected=None):
        from donor_model import single
        require(selected is None or 0 <= selected < len(self.parts), "Collision slot")
        parts = {}
        images = {}
        vertices = self.xyz
        for slot,(label,start,end,_) in enumerate(self.parts):
            if selected is not None and slot != selected:
                continue
            key = f"{slot} · {label}"
            faces = self.faces[start:end]
            if selected is not None:
                ids, remap = np.unique(faces,return_inverse=True)
                vertices = vertices[ids]
                faces = remap.reshape(-1,3)
            parts[key] = faces
            images[key] = png(Image.new("RGB",(2,2),_color(label)))
        return single(dict(vertices=vertices,uv=np.zeros((len(vertices),2),np.float32),parts=parts),images)


def model(source, archive, name, index):
    name, sep, key = name.partition("@layer/")
    if sep:
        require(re.fullmatch(r"[0-9]{1,3}",key), "Collision layer")
    return Collision(source,archive,name,index).mesh(int(key) if sep else None)

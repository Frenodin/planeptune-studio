"""Follow Unity's SkeletonDataAsset -> AtlasAsset -> Material -> Texture2D references."""
from dataclasses import dataclass
from struct import unpack_from
import numpy as np

from super_rpg import check, script, material_texture, cached_texture


def payload(obj):
    raw = obj.get_raw_data()
    n = unpack_from("<I", raw, 28)[0]
    start = 32+((n+3) & ~3)
    check(start <= len(raw), "MonoBehaviour")
    return raw[start:]


def skeleton_assets(source, archive):
    cache = getattr(source, "_skeletons", {})
    source._skeletons = cache
    if archive not in cache:
        table = {}
        for o in source.open(archive).assets[0].objects.values():
            if o.type.name != "MonoBehaviour" or "skeletondata" not in (o.peek_name() or "").lower():
                continue
            raw = payload(o)
            n, = unpack_from("<I", raw)
            if not (1 <= n <= 16 and len(raw) >= 20+n*12):
                continue
            file_id, path_id = unpack_from("<iq", raw, 8+n*12)
            if not file_id and path_id:
                table[path_id] = [source.ref(archive, *unpack_from("<iq", raw, 4+i*12)) for i in range(n)]
        cache[archive] = table
    return cache[archive]


def atlas_text(source, key):
    archive, path_id = key
    raw = payload(source.obj(archive, path_id))
    atlas = source.ref(archive, *unpack_from("<iq", raw))
    count, = unpack_from("<I", raw, 12)
    check(1 <= count <= 64 and 16+count*12 <= len(raw), "atlas materials")
    materials = [source.ref(archive, *unpack_from("<iq", raw, 16+12*i)) for i in range(count)]
    obj = source.obj(*atlas)
    return script(obj).decode("utf-8-sig"), materials


@dataclass
class Region:
    page: int
    pos: tuple
    size: tuple
    original: tuple
    offset: tuple
    rotate: bool

    def uv(self, unit, dimensions):
        u, v = unit.T
        w, h = self.size
        local = np.stack((v*h, (1-u)*w) if self.rotate else (u*w, v*h), axis=1)
        return (local+self.pos)/dimensions

    def quad(self, local):
        angle, x, y, sx, sy, width, height = local
        w, h = self.size
        # The region's offset uses a bottom-left origin, the atlas a top-left one.
        p = np.array([[0, h], [w, h], [w, 0], [0, 0]], dtype=float)
        p = ((p+self.offset)/self.original-.5)*(width*sx, height*sy)
        c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        return p @ np.array([[c, s], [-s, c]])+(x, y)


def regions(text):
    chunks = text.replace("\r", "").strip().split("\n\n")
    for page in chunks:
        lines = page.strip().splitlines()
        if not lines:
            continue
        name = lines[0].strip()
        props = {}
        items = []
        current = props
        for line in lines[1:]:
            left, sep, right = line.partition(":")
            if sep:
                current[left.strip()] = right.strip()
            elif line.strip():
                current = {}
                items.append((line, current))
        yield name, props, items


def pair(s):
    x, y = map(int, s.split(","))
    return x, y


def resolve(source, entry, rig):
    assets = skeleton_assets(source, entry.archive)
    links = assets.get(entry.path_id)
    if links is None and entry.name.endswith("FXskel.skel"):
        # Two older FX exports lack a SkeletonData pointer. Their sibling
        # exports reference the same character atlas. Leave obsolete, unused
        # attachments without an atlas region instead of guessing substitutes.
        original = source.obj(entry.archive, entry.path_id).peek_name()
        sibling = original[:-4]+".skel"
        match, = [v for k,v in assets.items() if source.obj(entry.archive, k).peek_name() == sibling]
        links = match
    if links is None:
        # One cutscene copy of Filyn has no SkeletonData pointer. Two nearby
        # atlases have the same title, only one contains every attachment.
        required = {a.path for skin in rig.skins.values() for a in skin.values() if a.kind in (0, 2, 3)}
        title = source.obj(entry.archive, entry.path_id).peek_name().removesuffix(".skel")+"_Atlas"
        links = []
        for obj in source.open(entry.archive).objects:
            if obj.type.name == "MonoBehaviour" and obj.peek_name() == title:
                key = entry.archive, obj.path_id
                text, _ = atlas_text(source, key)
                if required <= {name for _, _, items in regions(text) for name, _ in items}:
                    links.append(key)
        check(len(links) == 1, "SkeletonData · "+entry.name)
    textures, table, materials = [], {}, []
    for key in links:
        text, refs = atlas_text(source, key)
        pages = list(regions(text))
        check(len(pages) == len(refs), "atlas page count")
        for (page, props, entries), ref in zip(pages, refs):
            mat = source.obj(*ref)
            tex = material_texture(source, ref[0], mat)
            r = source.by_id(*tex)
            check(r.kind == "Texture2D", "atlas page")
            index = len(textures)
            textures.append(r)
            materials.append(source.by_id(*ref))
            for name, row in entries:
                size = pair(row["size"])
                original = pair(row.get("orig", row["size"]))
                check(min(*size, *original) > 0, "region dimensions")
                table.setdefault(name, Region(index, pair(row["xy"]), size, original,
                                             pair(row.get("offset", "0,0")), row["rotate"] == "true"))
    rig.textures, rig.materials, rig.regions = textures, materials, table
    rig.page_sizes = []
    for r in textures:
        t = source.obj(r.archive, r.path_id).read()
        rig.page_sizes.append((t.m_Width, t.m_Height))
    for skin in rig.skins.values():
        for (slot, name), a in skin.items():
            if a.kind not in (0, 2, 3) or a.path not in table:
                continue
            reg = table[a.path]
            if a.kind == 0:
                a.uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=float)
                a.faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int32)
                a.vertices = None, rig.slots[slot][1], reg.quad(a.local), None
            a.page = reg.page
            a.uv = reg.uv(a.uv, rig.page_sizes[a.page])
    return rig


def page(source, entry):
    return cached_texture(source, entry.archive, entry.path_id)

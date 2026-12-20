"""Read the native MotionPortrait layer stack and its paired texture atlas in place."""
import re
from statistics import median
from struct import unpack_from

import numpy as np
from PIL import Image

from donor_gbin import require


def supported(game, name):
    if game in (8, 9):
        return bool(re.fullmatch(r"adv/[^/]+/[^/]+\.cat/9#0", name, re.I))
    path = name.partition("#")[0].lower()
    return ((game == 21 and path.endswith(".itom")) or
            (game in (1, 2, 3, 4, 5, 11, 14, 16, 17) and path.endswith(".mpb")))


def _records(source, archive, name, index):
    game = source.game
    require(supported(game, name), "Portrait resource")
    if game == 21:
        from viir_image import texture
        i, j, _ = source.resolve(archive, name, index, ("itom",))
        return source.read(i, j, "itom"), texture(source.read(i, j + 1, "tex"))
    if game in (8, 9, 11):
        from donor_legacy_data import indexed
        from donor_legacy_image import bank, noire
        payload = indexed(source, archive, name, index)[0]
        if game == 11:
            atlas = archive + "/tex_all.tex#1"
            decoder = noire
        else:
            atlas = name[:-1] + "1"
            decoder = bank
        return payload, decoder(indexed(source, archive, atlas, index + 1)[0])
    from donor_model import ism_source
    payload, paths, read = ism_source(source, archive, name, index)
    sibling = name.partition("#")[0].lower().rsplit("/", 1)[0] + "/tex_all"
    if game == 14:
        from donor_legacy_image import pssg
        from ps3_mesh import tree
        node, = tree(read(sibling + ".pssg"))["TEXTURE"]
        return payload, pssg(node)
    path = sibling + ".tid"
    require(path in paths, "Portrait TID")
    if game in (16, 17):
        from console_tid import texture
        return payload, texture(read(path), game)
    from donor_image import decode
    return payload, decode(read(path), game, path, info={})


def _directory(raw, order, stride):
    # The variable-size rig parameters precede a pair of aligned directories.
    # Require both tables to agree on their extent and both native rectangle IDs.
    size = min(len(raw) // 16, 10000)
    words = np.frombuffer(raw, order + "u4", size * 4).reshape(-1, 4)
    for i in np.flatnonzero((words[:, 0] >= 10) & (words[:, 0] <= 300) & ~words[:, 1:].any(axis=1)):
        at = int(i) * 16
        count = int(words[i, 0])
        if at < 4800 or at + 16 + 64 * count > len(raw):
            continue
        if unpack_from(order + "H", raw, at + 80)[0] != 1:
            continue
        u = np.ndarray((count, 16), order + "u4", raw, at + 16)
        f = u.view(order + "f4")
        if u[0, 0] or not (np.all(f[:, 11:13] == 1) and np.all(u[:, 13:] == 0)):
            continue
        for n in range(1, 151):
            begin = at - 16 - stride * n
            if begin < 4800:
                break
            if unpack_from(order + "4I", raw, begin) != (n, 0, 0, 0):
                continue
            layers = np.ndarray((n, stride // 4), order + "u4", raw, begin + 16)
            ids = np.ndarray((count,), order + "u2", raw, at + 16, (64,))
            return begin, layers, at, ids, f[:, 1:13]
    raise ValueError("MotionPortrait directories")


def _pad(size):
    # Arrays occupy the next 16-byte boundary including a stop word. Empty arrays have no payload.
    return (size // 16 + 1) * 16 if size else 0


class Portrait:
    def __init__(self, raw):
        require(5400 <= len(raw) <= 64 << 20 and len(raw) % 4 == 0 and
                raw[:4] in (b"ITOM", b"MOTI"), "MotionPortrait")
        self.raw = raw
        self.order = order = ">" if raw[:4] == b"MOTI" else "<"
        version = self.version = self.word(16)
        require(version in (19, 37, 39), "MotionPortrait version")
        self.stride = 80 if version == 19 else 96
        self.anchors = 4728 if version == 19 else 5328
        self.eyes = np.ndarray((2, 2), order + "f4", raw, self.anchors)
        self.layer_offset, self.layers, self.rect_offset, ids, tiles = _directory(raw, order, self.stride)
        self.ids = list(map(int, ids))
        self.tiles = tiles
        self.rects = dict(zip(self.ids, tiles))
        require(np.isfinite(self.eyes).all() and np.isfinite(tiles).all(), "Portrait coordinates")
        self.q = self.rect_offset + 16 + 64 * len(tiles)
        count = self.q + {19: 304, 37: 384, 39: 416}[version]
        # Some v37 rigs embed a separate 256-byte parameter block before the canvas size.
        if version != 19 and self.word(count - 64):
            count += 256
        self.size = None if version == 19 else (self.word(count - 48), self.word(count - 32))
        self.mesh_offset = count + 16
        self.count = self.word(count)
        require(0 < self.count <= 256 and int(self.layers[:, 3].max()) < self.count,
                "Portrait mesh directory")

    def word(self, at):
        require(0 <= at <= len(self.raw) - 4, "Portrait extent")
        return unpack_from(self.order + "I", self.raw, at)[0]

    def meshes(self):
        at = self.mesh_offset
        for i in range(self.count):
            ident, flags, w, h, n, extra, total = [self.word(at + j * 16) for j in range(7)]
            require(ident == i and w and h and (w + 1) * (h + 1) == n <= total <= 65536,
                    "Portrait mesh grid")
            points = at + 112
            a = points + _pad(8 * total)
            used = self.word(a)
            b = a + 16 + _pad(2 * used)
            indices = self.word(b)
            end = b + 16 + _pad(2 * indices) + (320 if flags else 256)
            require(end <= len(self.raw) and indices % 3 == 0 and indices <= 6 * total and used <= total,
                    "Portrait faces")
            xy = np.ndarray((total, 2), self.order + "f4", self.raw, points)
            active = np.frombuffer(self.raw, self.order + "u2", used, a + 16)
            faces = np.ndarray((indices // 3, 3), self.order + "u2", self.raw, b + 16)
            require(np.isfinite(xy).all() and (not used or active.max() < total) and
                    (not indices or faces.max() < total), "Portrait mesh indices")
            yield dict(index=i, pos=at, grid=(w, h), flags=flags, extra=extra, xy=xy, active=active,
                       faces=faces, offsets=(points, a + 16, b + 16), end=end)
            at = end

    def canvas(self, atlas):
        if self.size:
            w, h = self.size
        else:
            # MOTI v19 stores normalized bounds only. Recover each axis independently.
            def native(axis):
                return round(median(atlas.size[axis] * (float(r[axis + 6]) - r[axis + 4]) /
                                    (float(r[axis + 2]) - r[axis])
                                    for key, r in self.rects.items()
                                    if (key in (0, 1, 5) or key >= 33) and r[axis + 4] >= 0
                                    and r[axis + 6] > r[axis + 4] and r[axis + 2] > r[axis]))
            w, h = native(0), native(1)
        require(0 < w <= 8192 and 0 < h <= 8192 and w * h <= 16777216, "Portrait size")
        return int(w), int(h)

    def layout(self, size, layers=None):
        """Draw in native layer order. Eye and brow tiles use a local quarter-size frame."""
        w, h = size
        def tile(key, control=None, dy=0):
            if key not in self.rects or self.rects[key][4] < 0:
                return
            x, y = 0, 0
            width, height = w, h
            if control is not None:
                width, height = w * .25, h * .25
                x = float(control[0]) * w - width * .5
                y = (float(control[1]) + dy) * h - height * .5
            v = self.rects[key]
            x0, y0, x1, y1 = [round(float(u) * scale + off)
                               for u, scale, off in zip(v[:4], (width, height) * 2, (x, y) * 2)]
            if x1 > x0 and y1 > y0:
                require(x1 - x0 <= w * 2 and y1 - y0 <= h * 2, "Portrait layer size")
                yield key, (x0, h - y1, x1, h - y0)
        for layer in (self.layers if layers is None else layers):
            if layers is None and not layer[0]:
                continue
            kind = int(layer[1])
            if kind == 0:
                for i in (8, 9, 6, 7):
                    yield from tile(i, self.eyes[i % 2])
                yield from tile(0)
            elif kind == 2:
                yield from tile(5)
                for i in (14, 15):
                    yield from tile(i, self.eyes[i % 2], .06)
            else:
                yield from tile(1 if kind == 1 else kind + 30)


def _crop(atlas, rect):
    x0, y0, x1, y1 = [round(float(v) * s) for v, s in zip(rect[4:8], atlas.size * 2)]
    require(0 <= x0 < x1 <= atlas.width and 0 <= y0 < y1 <= atlas.height, "Portrait atlas extent")
    return atlas.crop((x0, y0, x1, y1))


def composite(portrait, atlas):
    canvas = Image.new("RGBA", portrait.canvas(atlas))
    eye_mask = None
    for key, (x0, y0, x1, y1) in portrait.layout(canvas.size):
        tile = _crop(atlas, portrait.rects[key])
        if tile.size != (x1 - x0, y1 - y0):
            tile = tile.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
        if portrait.version == 19:
            # The early PS3 rigs attach solid skin shading to the face between
            # the open-eye cutout and the front hair. Respect the source mask.
            if key == 0:
                eye_mask = Image.new("L", canvas.size, 255)
                eye_mask.paste(tile.getchannel("A"), (x0, y0))
            elif key in (1, 5, 14, 15):
                eye_mask = None
            elif eye_mask is not None:
                from PIL import ImageChops
                tile.putalpha(ImageChops.multiply(tile.getchannel("A"), eye_mask.crop((x0,y0,x1,y1))))
        canvas.alpha_composite(tile, (x0, y0))
    return canvas


def load(source, archive, name, index):
    key = archive, name, index
    if getattr(source, "_portrait", (None,))[0] != key:
        raw, atlas = _records(source, archive, name, index)
        portrait = Portrait(raw)
        if atlas.mode != "RGBA":
            atlas = atlas.convert("RGBA")
        # TID, PSSG and Noire TEX store the atlas from the bottom. CAT DDS
        # and the VIIR texture reader already use top-left image coordinates.
        if source.game not in (8, 9, 21):
            atlas = atlas.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        # These two atlas writers differ from the ordinary game textures.
        if source.game in (14, 21):
            red, green, blue, alpha = atlas.split()
            atlas = Image.merge("RGBA", (blue, green, red, alpha))
        source._portrait = key, portrait, atlas
    return source._portrait[1:]


def image(source, archive, name, index, level=0, info=None, layer=0):
    require(level == 0 and layer >= 0, "MotionPortrait level")
    portrait, atlas = load(source, archive, name, index)
    entries = [(key, rect) for key, rect in zip(portrait.ids, portrait.tiles)
               if rect[4] >= 0 and rect[6] > rect[4] and rect[7] > rect[5]]
    require(layer < len(entries) + 2, "MotionPortrait layer")
    codec = f"{portrait.raw[:4].decode()} v{portrait.version}"
    if layer == 0:
        im = composite(portrait, atlas)
    elif layer == 1:
        codec += " · Atlas"
        im = atlas.copy()
    else:
        key, rect = entries[layer - 2]
        codec += f" · #{key}"
        im = _crop(atlas, rect)
    if info is not None:
        info.update(levels=1, layers=len(entries) + 2, layer=layer, codec=codec)
    return im


def data_rows(raw):
    """Report source order, exact byte positions and each indexed mesh, including inactive layers."""
    from donor_structured import fields, record
    p = Portrait(raw)
    desc = dict(version=p.version, byteOrder=p.order, canvas=p.size, layers=len(p.layers),
                frames=len(p.tiles), meshes=p.count, eyeCenters=p.eyes.tolist())
    title = f"{raw[:4].decode()} {p.version}   ·   {len(p.layers)} / {len(p.tiles)} / {p.count}"
    yield record("H", "MP_HEADER", 0, title, fields(desc))
    for j, layer in enumerate(p.layers):
        key = int(layer[1])
        mesh = int(layer[3])
        plate = 5 if key == 2 else key if key < 2 else key + 30
        desc = dict(layer=key, visible=bool(layer[0]), atlas=plate, mesh=mesh,
                    group=int(layer[2]), parameters=layer[4:].tolist())
        title = f"#{j}   ·   {key} → {plate}   ·   mesh {mesh}   ·   {int(bool(layer[0]))}"
        yield record(j, "MP_LAYER", p.layer_offset + 16 + j * p.stride, title, fields(desc))
    variant = 1
    for j, (key, r) in enumerate(zip(p.ids, p.tiles)):
        valid = r[4] >= 0 and r[6] > r[4] and r[7] > r[5]
        variant += int(valid)
        label = f"#{key}   ·   " + (" ".join(f"{v:.5g}" for v in r[4:8]) if valid else "—")
        desc = dict(id=key, layer=variant if valid else None, xy=r[:4].tolist(),
                    uv=r[4:8].tolist(), transform=r[8:].tolist())
        yield record(key, "MP_RECT", p.rect_offset + 16 + 64 * j, label, fields(desc))
    for mesh in p.meshes():
        i = mesh["index"]
        w, h = mesh["grid"]
        total = len(mesh["xy"])
        count = len(mesh["faces"])
        desc = dict(grid=[w, h], vertices=total, flags=mesh["flags"], extra=mesh["extra"],
                    active=len(mesh["active"]), triangles=count)
        title = f"#{i}   ·   {w}×{h}   ·   {total} V   ·   {count} △"
        yield record(i, "MP_MESH", mesh["pos"], title, fields(desc))
        for kind, at in zip(("xy", "active", "faces"), mesh["offsets"]):
            table = mesh[kind].reshape(len(mesh[kind]), 2 if kind == "xy" else 3 if kind == "faces" else 1)
            for start in range(0, len(table), 64):
                data = table[start:start + 64].tolist()
                title = f"#{i}   ·   {kind}  [{start}…{start + len(data) - 1}]"
                detail = "\n".join(f"[{start + k}]   " + "   ".join(map(str, row))
                                   for k, row in enumerate(data))
                yield record(f"{i}.{start}", "MP_" + kind.upper(), at + start * table.strides[0],
                             title, detail)


def cat_rows(raw, base, name):
    """Keep CAT links in the parent directory and convert local offsets to physical offsets."""
    from donor_structured import fields, record
    group = name.partition("#")[0]
    model = group + "#0"
    if name == model:
        from donor_data_vii import itom
        yield record("T", "MP_ATLAS", base, group + "#1", group + "#1", group + "#1")
        rows = itom(raw)
    elif name == group + "#1":
        require(len(raw) >= 144 and raw[16:20] == b"DDS ", "MotionPortrait DDS")
        start, count, size, offset = unpack_from("<4I", raw)
        require((start, count, size, offset) == (16, 1, len(raw), 0), "MotionPortrait DDS extent")
        h, w, pitch, depth, levels = unpack_from("<5I", raw, 28)
        require(0 < w <= 8192 and 0 < h <= 8192, "MotionPortrait DDS size")
        codec = raw[100:104].decode("ascii").strip("\0") or "RGB"
        title = f"{w}×{h}   ·   {codec}"
        desc = dict(width=w, height=h, pitch=pitch, depth=depth, levels=levels or 1,
                    codec=codec, bytes=size - 16)
        yield record(0, "MP_ATLAS", base + 16, title, fields(desc), model)
        return
    else:
        from donor_legacy_tables import amb
        yield record("M", "MP_MODEL", base, model, model, model)
        rows = amb(raw)
    for row in rows:
        row["offset"] += base
        yield row

"""Read the AMB opacity and vertex controls on the original MPB layer meshes."""
import json
import re
import sys
from struct import pack, unpack_from

import numpy as np
from PIL import Image

from donor_gbin import require
from donor_motion_portrait import _crop, load
from super_rpg_render import _fragments, encode


def _pairs(source, archive, name, index):
    """Resolve within the same archive. The same MPB path can exist in several DLCs."""
    game = source.game
    models, animations = [], {}
    if game in (8, 11):
        from donor_legacy_data import _catalog, indexed
        for i, key, group, *_ in _catalog(source):
            if group != archive:
                continue
            path = key.partition("#")[0].lower()
            if game == 8:
                if not re.fullmatch(r"adv/[^/]+/[^/]+\.cat/9#\d+", key):
                    continue
                slot = int(key.rsplit("#", 1)[1])
                model = slot == 0
                clip = slot >= 2
            else:
                model, clip = path.endswith(".mpb"), path.endswith(".amb")
            if model:
                models.append((group, key, i))
            elif clip:
                animations[key] = i
        def read(key):
            return indexed(source, archive, key, animations[key])[0]
    else:
        require(game in (1, 2, 3, 5, 16, 17), "MotionPortrait source")
        root, sep, leaf = name.partition("#")[0].lower().rpartition("/anm/")
        require(sep and leaf.endswith(".amb") and "/" not in leaf, "AMB directory")
        if game <= 5:
            records = ((r.name, r.index) for path, group in source.entries.items()
                       if path.startswith(root + "/") for r in group if r.archive == archive)
        else:
            arc, = (a for a, path in source.archives.items() if path.name == archive)
            records = ((p + "#" + str(row), ident)
                       for p, (row, ident, *_) in source.table(arc).items() if p.lower().startswith(root + "/"))
        for key, i in records:
            path = key.partition("#")[0].lower()
            if path == root + "/face.mpb":
                models.append((archive, key, i))
            if path.startswith(root + "/anm/") and path.endswith(".amb"):
                animations[key] = i
        def read(key):
            from donor_model import ism_source
            return ism_source(source, archive, key, animations[key])[0]
    require(len(models) == 1 and animations.get(name) == index, "AMB identity / portrait")
    labels = {path.rsplit("/", 1)[-1]: path for path in animations}
    require(len(labels) == len(animations), "AMB clip names")
    return models[0], labels, read


def _groups(portrait):
    # The first face pass and the ordinary layer pass have separate controls.
    keys = [(int(r[3]), int(r[4]), portrait.version > 19 and r[1] == 0)
            for r in portrait.layers]
    return keys, list(dict.fromkeys(keys))


def coefficients(portrait, meshes):
    """Decode XY deltas per authored point and channel. Cross-check every channel mask."""
    raw, order = portrait.raw, portrait.order
    keys, groups = _groups(portrait)
    count = len(groups)
    marker = pack(order + "II", 512, 512)
    # The lookup origin follows the sub-mesh and controller directories.
    end = meshes[-1]["end"]
    origin = raw.find(marker, end)
    while origin >= 0:
        if origin % 16 == 0 and origin >= end + 32:
            for width in (16, 32):
                table = origin - 32 - width * count
                if table < end or unpack_from(order + "4I", raw, table) != (count, 0, 0, 0):
                    continue
                flags = np.ndarray((count, width), "u1", raw, table + 16)
                if np.max(flags) > 1:
                    continue
                v = np.frombuffer(raw, order + "f4", offset=origin + 8)
                sizes = [len(mesh["xy"]) for mesh in meshes]
                # Two depth arrays precede the deformation matrices.
                start = sum(sizes[int(r[3])] for r in portrait.layers if r[1] in (0, 2))
                extent = sum(sizes[k] for k, _, _ in groups)
                nominal = round((len(v) - extent - sum(sizes)) / (2 * extent))
                if not 0 < nominal <= width or start + extent * 2 * nominal > len(v):
                    continue
                arrays = {}
                invalid = 0
                pos = start
                for flag, key in zip(flags, groups):
                    n = sizes[key[0]]
                    q = pos + n * nominal * 2
                    d = v[pos:q].reshape(n, nominal, 2)
                    finite = np.isfinite(d)
                    if np.any(np.abs(d[finite]) > 4):
                        break
                    if not finite.all():
                        # Re;Birth3 0571 has NaNs for one control in one grid.
                        # Keep its bind coordinates without dropping the other grids.
                        invalid += int(d.size - finite.sum())
                        d = np.where(finite, d, 0)
                    if np.any(np.abs(d[:, flag[:nominal] == 0]) > 1e-14):
                        break
                    arrays[key] = d.astype(np.float32, copy=False)
                    pos = q
                else:
                    return nominal, [arrays[key] for key in keys], invalid
        origin = raw.find(marker, origin + 1)
    return 0, [None] * len(portrait.layers), 0


class Clip:
    def __init__(self, raw, portrait, controls):
        from donor_legacy_tables import amb_samples
        values = list(amb_samples(raw))
        self.fps = round(values[0][2])
        self.frames = len(values[0][3])
        data = np.asarray([s[3] for s in values], dtype=np.float32)
        order = "<" if raw[:4] == b"BMAM" else ">"
        n, m = unpack_from(order + "II", raw, 16)
        require(n + m + 29 == len(values) and 0 < self.fps <= 120 and m <= 150 and n <= 64,
                "AMB libraries")
        self.channels = len(values)
        self.controls = np.zeros((self.frames, controls), dtype=np.float32)
        use = min(controls, n)
        self.controls[:, :use] = data[12:12 + use].T
        visible = (portrait.layers[:, 0] != 0).astype(np.float32)
        self.opacity = np.broadcast_to(visible, (self.frames, len(visible))).copy()
        count = min(m, len(visible))
        self.opacity[:, :count] = data[12 + n:12 + n + count].T.clip(0, 1)
        self.same = controls == n and len(visible) == m


def _warp(tile, mesh, offsets):
    """Rasterize only the authored triangles. Interpolate source positions in premultiplied RGBA."""
    if offsets is None or not len(mesh["faces"]) or np.max(np.abs(offsets)) * tile.width < .01:
        return tile
    pixels = tile.width
    points = mesh["xy"].astype(np.float32)
    scale = np.array((pixels, -pixels), dtype=np.float32)
    base = points * scale + np.array((-.5, pixels - .5), dtype=np.float32)
    positions = base + offsets * scale
    faces = mesh["faces"]
    require(np.isfinite(positions).all() and np.abs(positions).max() < pixels * 16, "AMB positions")
    src = np.asarray(tile.convert("RGBa"))
    dest = np.zeros((pixels * pixels, 4), dtype=np.uint8)
    for tri, xy, a, b in _fragments(positions, faces, pixels):
        i, j, k = faces[tri].T
        coords = base[i] * (1 - a - b)[:, None] + base[j] * a[:, None] + base[k] * b[:, None]
        coords = coords.clip(0, pixels - 1)
        ix = coords.astype(np.int32)
        x, y = ix.T
        rx, ry = np.minimum(x + 1, pixels - 1), np.minimum(y + 1, pixels - 1)
        fx, fy = (coords - ix.astype(np.float32)).T[:, :, None]
        dest[xy] = np.rint(((1 - fx) * src[y, x] + fx * src[y, rx]) * (1 - fy) +
                           ((1 - fx) * src[ry, x] + fx * src[ry, rx]) * fy)
    return Image.frombytes("RGBa", tile.size, dest.tobytes()).convert("RGBA")


class Player:
    def __init__(self, source, archive, name, index, pixels=384):
        target, self.labels, self.read = _pairs(source, archive, name, index)
        self.portrait, self.atlas = load(source, *target)
        self.meshes = list(self.portrait.meshes())
        self.count, self.arrays, self.invalid = coefficients(self.portrait, self.meshes)
        self.selected = name.rsplit("/", 1)[-1]
        self.clip = None
        self.tiles = {}
        self.pixels = pixels
        self.size = self.portrait.canvas(self.atlas)

    def select(self, label):
        label = label or self.selected
        require(label in self.labels, "AMB selection")
        if label != self.selected or self.clip is None:
            self.clip = Clip(self.read(self.labels[label]), self.portrait, self.count)
            self.selected = label

    def _tile(self, index):
        if index not in self.tiles:
            layer = self.portrait.layers[index]
            dest = None
            for key, rect in self.portrait.layout(self.size, (layer,)):
                x, y, x1, y1 = [round(v * self.pixels / max(self.size)) for v in rect]
                if x1 <= x or y1 <= y:
                    continue
                part = _crop(self.atlas, self.portrait.rects[key])
                part = part.resize((x1 - x, y1 - y), Image.Resampling.LANCZOS)
                if dest is None:
                    dest = Image.new("RGBA", (self.pixels, self.pixels))
                dest.alpha_composite(part, (x, y))
            self.tiles[index] = dest
        return self.tiles[index]

    def render(self, frame):
        require(self.clip and 0 <= frame < self.clip.frames, "AMB frame")
        canvas = Image.new("RGBA", (self.pixels, self.pixels))
        channels = self.clip.controls[frame]
        for j, alpha in enumerate(self.clip.opacity[frame]):
            if alpha < .002:
                continue
            tile = self._tile(j)
            if tile is None:
                continue
            mesh = self.meshes[int(self.portrait.layers[j, 3])]
            matrix = self.arrays[j]
            d = None if matrix is None else np.einsum("ijk,j->ik", matrix, channels)
            tile = _warp(tile, mesh, d)
            if alpha < .998:
                tile = tile.copy()
                tile.putalpha(tile.getchannel("A").point(lambda x: x * float(alpha)))
            canvas.alpha_composite(tile)
        return canvas

    def batch(self, args):
        start, count = args.get("start", 0), args.get("count", 1)
        self.select(args.get("clip"))
        require(type(start) is int and type(count) is int and 0 <= start < self.clip.frames
                and 1 <= count <= 12, "AMB range")
        return dict(clip=self.selected, clips=list(self.labels), skin="MPB", skins=["MPB"],
                    fps=self.clip.fps, total=self.clip.frames, start=start,
                    pages=len(self.portrait.layers), bones=self.count,
                    partial=bool(self.invalid) or not self.clip.same, invalid=self.invalid,
                    frames=[encode(self.render(i)) for i in range(start, min(start + count, self.clip.frames))])


def serve(player, commands, output):
    for line in commands:
        try:
            require(len(line) <= 32768, "AMB request")
            reply = player.batch(json.loads(line))
        except Exception as error:
            reply = dict(error=str(error)[:512] or type(error).__name__)
        print(json.dumps(reply, separators=(",", ":"), allow_nan=False), file=output, flush=True)


if __name__ == "__main__":
    from donor_image import source_for
    root, cli, game, archive, name, index = sys.argv[1:]
    sel = Player(source_for(root, cli, int(game)), archive, name, int(index))
    serve(sel, sys.stdin.buffer, sys.stdout)

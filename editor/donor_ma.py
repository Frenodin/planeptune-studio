"""Mesh directories and image slots of the MAL/MAB layered illustrations."""
import math
import re
import struct
import numpy as np

from donor_gbin import require
from donor_legacy_tables import ma, label, record
from donor_sprite_assets import directory, ma_pages
from donor_ma_motion import Motions


def supported(game, name):
    return game in (1, 2, 3, 5, 11, 14, 15, 16, 17) and name.partition("#")[0].lower().endswith(".ma")


def _lines(tag, key, title, offset, stride, items, describe):
    for start in range(0, len(items), 128):
        stop = min(start + 128, len(items))
        text = f"{title}   ·   {start}–{stop-1}"
        fields = "\n".join(f"[{j}]   {describe(items[j])}" for j in range(start, stop))
        yield record(tag, f"{key}.{start}", offset + start*stride, text, f"{title}\n{fields}")


def _values(row):
    return "   ".join(f"{n:.8g}" for n in row)


class Mesh:
    def __init__(self, raw, order, pos, begin, end, layer, sub, slot, bones):
        self.offset = pos
        self.slot = slot
        self.key = f"{layer}.{sub}"
        self.name = label(raw[pos:pos+32])
        self.title = f"#{self.key}   {self.name}"
        v, nv, _, q, nq, _, e, ne = struct.unpack_from(order + "8I", raw, pos + 300)
        self.x, self.y, z, self.w, self.h, tail = struct.unpack_from(order + "5fI", raw, pos + 356)
        require(begin <= v and v + 64*nv == q and q + 32*nq == e and e + 12*ne == tail <= end and
                0 < nv <= 65536 and 0 < nq <= 65536 and ne <= 300000, "MA mesh spans")
        require(abs(self.x) <= 1e6 and abs(self.y) <= 1e6 and 0 < self.w <= 1e6 and 0 < self.h <= 1e6, "MA mesh origin")
        self.tail = tail
        self.control_end = unpack_end = struct.unpack_from(order+"I", raw, pos+400)[0] or end
        require(tail <= unpack_end <= end, "MA controls span")
        self.vertex, self.quad, self.edge = v, q, e
        self.vertices = np.ndarray((nv, 4), order+"f4", raw, offset=v, strides=(64, 4))
        self.delta = np.ndarray((nv, 2), order+"f4", raw, offset=v+16, strides=(64,4))
        self.weights = np.ndarray((nv, 8), order+"f4", raw, offset=v+24, strides=(64,4))
        self.indices = np.ndarray((nv, 8), "u1", raw, offset=v+56, strides=(64,1))
        require(np.isfinite(self.delta).all() and np.isfinite(self.weights).all() and
                np.all((self.indices == 255) | (self.indices < bones)), "MA vertex bindings")
        self.quads = np.ndarray((nq, 4), order+"i4", raw, offset=q, strides=(32, 4))
        self.edges = np.frombuffer(raw, np.dtype([("pair", order+"i4", 2), ("length", order+"f4")]), ne, offset=e)
        require(np.isfinite(self.vertices).all() and np.abs(self.vertices).max() < 1e6 and
                self.quads.min() >= 0 and self.quads.max() < nv, "MA faces")
        require(not ne or (self.edges["pair"].min() >= 0 and self.edges["pair"].max() < nv and
                np.isfinite(self.edges["length"]).all()), "MA edges")
        self.uv = self.vertices[:, :2]
        self.xy = self.vertices[:, 2:]
        # MAB0001 stores final pixel positions. Later layouts can repeat
        # normalized coordinates, with size and origin in the mesh header.
        if np.array_equal(self.uv, self.xy):
            self.xy = self.uv*(self.w, self.h) + (self.x, self.y)

    def rows(self):
        title = f"{self.title}   ·   F{self.slot}"
        desc = (f"{title}\nX Y W H   {_values([self.x, self.y, self.w, self.h])}\n" +
                f"UV XY   0x{self.vertex:X} × {len(self.vertices)}\n" +
                f"ABCD   0x{self.quad:X} × {len(self.quads)}\n" +
                f"AB   0x{self.edge:X} × {len(self.edges)}")
        yield record("MA_MESH", self.key, self.offset, title, desc)
        yield from _lines("MA_VERTEX", self.key, self.title+"   ·   U V X Y", self.vertex, 64,
                          self.vertices, _values)
        if self.delta.any() or (self.indices != 255).any():
            def controls(i):
                refs = "   ".join(f"N{n} × {v:.6g}" for n, v in zip(self.indices[i], self.weights[i]) if n != 255)
                return _values(self.delta[i]) + "   " + refs
            yield from _lines("MA_WEIGHT", self.key, self.title+"   ·   XY   ·   N", self.vertex+16, 64,
                              range(len(self.vertices)), controls)
        yield from _lines("MA_QUAD", self.key, self.title+"   ·   A B C D", self.quad, 32, self.quads, _values)
        yield from _lines("MA_EDGE", self.key, self.title+"   ·   A B |AB|", self.edge, 12, self.edges,
                          lambda edge: _values(edge["pair"]) + f"   {edge['length']:.8g}")


class Scene:
    def __init__(self, raw, source, archive, name):
        require(len(raw) <= 8 << 20, "MA size")
        self.base = list(ma(raw))
        order = ">" if raw[2:3] == b"B" else "<"
        _, n, layers, m, nodes, count = struct.unpack_from(order + "6I", raw, 16)
        if raw[:8] == b"MAB0001\0":
            nodes, count = layers, 0
        require(0 < n <= 256 and nodes + count*592 <= layers, "MA nodes")
        self.files = [r["text"] for r in self.base[1:n+1]]
        self.nodes, self.bones, controls = [], [], []
        for j in range(count):
            at = nodes + j*592
            title = label(raw[at:at+32])
            pos, _, x, y, z, a, b, c, i0, i1, i2 = struct.unpack_from(order+"2I6f3i", raw, at+32)
            require(nodes+count*592 <= pos <= layers and all(math.isfinite(v) for v in (x,y,z,a,b,c)), "MA control")
            require(-1 <= i1 < j, "MA parent")
            self.bones.append((x, y, i1))
            stop = struct.unpack_from(order+"I",raw,at+592+32)[0] if j+1<count else layers
            controls.append((pos, stop, f"N{j}", title))
            self.nodes.append(record("MA_NODE", j, at, title,
                              f"{title}   ·   0x{pos:X}\n{_values([x,y,z])}\n{_values([a,b,c])}\n{i0}   {i1}   {i2}"))
        self.meshes = []
        slots = [struct.unpack_from(order+"3I", raw, layers+j*180+36) for j in range(m)]
        stops = [record[1] for record in slots[1:]] + [len(raw)]
        for j, ((slot, pos, count), end) in enumerate(zip(slots, stops)):
            begin = pos + 512*count
            require(slot < n and 0 < count <= 1024 and layers + 180*m <= pos < begin <= end, "MA layer")
            self.base[n+1+j]["fields"] += f"\nF{slot}   {self.files[slot]}"
            for sub in range(count):
                mesh = Mesh(raw, order, pos + sub*512, begin, end, j, sub, slot, len(self.nodes))
                self.meshes.append(mesh)
                if raw[:8] != b"MAB0001\0":
                    controls.append((mesh.tail, mesh.control_end, mesh.key, mesh.name))
                begin = mesh.tail
        self.motions = Motions(raw, order, controls)
        self.pages = ma_pages(source, archive, name, self.files)
        self.faces = []
        if source.game == 15 and any(page and page.stem == "face" for page in self.pages):
            folder = name.partition("#")[0].rsplit("/", 1)[0]
            self.faces = [p for p in directory(source, archive, folder) if re.fullmatch(r"face\d{2}", p.stem)]

    def rows(self):
        for j, row in enumerate(self.base):
            if 1 <= j <= len(self.pages) and self.pages[j-1] is not None:
                row = self.pages[j-1].attach(dict(row, kind="MA_IMAGE"))
            yield row
        yield from self.nodes
        yield from self.motions.rows()
        for i, face in enumerate(self.faces):
            yield face.attach(record("MA_IMAGE",f"A{i}",0,face.leaf,face.leaf))
        for mesh in self.meshes:
            yield from mesh.rows()


class LayerView:
    """Static composition, individual meshes and an optional wire overlay."""
    def __init__(self, source, scene, pixels=768):
        from editor_text import tr
        from collections import OrderedDict
        self.source = source
        self.scene = scene
        self.cache = OrderedDict()
        self.pixels = pixels
        self.skins = [tr("Изображение", "Image"), tr("Сетка поверх", "Wire overlay"), tr("Сетка", "Wireframe")]
        self.all = tr("Все слои", "All layers")
        self.layers = {self.all: scene.meshes}
        self.layers.update((mesh.title, [mesh]) for mesh in scene.meshes)

    def _page(self, slot):
        page = self.scene.pages[slot]
        if page is None:
            return None
        if slot not in self.cache:
            atlas = page.image(self.source)
            # Preview copies are bounded. The texture button opens original levels.
            if max(atlas.size) > 2048:
                atlas.thumbnail((2048, 2048))
            self.cache[slot] = atlas.convert("RGBa")
            while len(self.cache) > 4:
                self.cache.popitem(last=False)
        self.cache.move_to_end(slot)
        return self.cache[slot]

    def render(self, clip, skin):
        from PIL import Image, ImageChops, ImageDraw
        meshes = self.layers[clip]
        if clip == self.all and skin != self.skins[2]:
            # Layout guides are still selectable individually and on the wire view.
            guides = ("area", "left", "up", "right", "down")
            meshes = [m for m in meshes if m.name.lower() not in guides] or meshes
        xy = np.concatenate([m.xy for m in meshes])
        minimum, maximum = xy.min(axis=0), xy.max(axis=0)
        size = maximum - minimum
        scale = (self.pixels-8) / max(1, size.max())
        pixels = tuple(np.ceil(size*scale).astype(int) + 8)
        canvas = Image.new("RGBA", pixels)
        wire = Image.new("RGBA", pixels) if skin != self.skins[0] else None
        for mesh in meshes:
            points = (mesh.xy - minimum)*scale + 4
            x, y = np.floor(points.min(axis=0)).astype(int)
            r, b = np.ceil(points.max(axis=0)).astype(int)
            if wire is not None:
                draw = ImageDraw.Draw(wire)
                for edge in mesh.edges["pair"]:
                    draw.line(tuple(points[edge].ravel()), fill=(82, 212, 255, 175))
            if skin == self.skins[2] or x >= r or y >= b:
                continue
            atlas = self._page(mesh.slot)
            if atlas is None:
                continue
            sx = atlas.width / (scale*mesh.w)
            sy = atlas.height / (scale*mesh.h)
            origin = (minimum - (mesh.x, mesh.y))*scale + (x-4, y-4)
            matrix = (sx, 0, sx*origin[0], 0, sy, sy*origin[1])
            tile = atlas.transform((r-x, b-y), Image.Transform.AFFINE, matrix, Image.Resampling.BILINEAR).convert("RGBA")
            mask = Image.new("L", tile.size)
            draw = ImageDraw.Draw(mask)
            coords = np.rint(points - (x,y)).astype(int)
            for face in mesh.quads:
                draw.polygon(coords[face].ravel().tolist(), fill=255)
            tile.putalpha(ImageChops.multiply(tile.getchannel("A"), mask))
            canvas.alpha_composite(tile, (x, y))
        if wire is not None:
            canvas.alpha_composite(wire)
        return canvas

    def batch(self, args):
        from super_rpg_render import encode
        clip = args.get("clip") or self.all
        skin = args.get("skin") or self.skins[0]
        require(clip in self.layers and skin in self.skins and args.get("start", 0) == 0, "MA selection")
        meshes = self.layers[clip]
        return dict(clip=clip, clips=list(self.layers), skin=skin, skins=self.skins, fps=1, total=1, start=0,
                    pages=len({m.slot for m in meshes}), bones=len(meshes),
                    vertices=sum(len(m.vertices) for m in meshes), quads=sum(len(m.quads) for m in meshes),
                    partial=any(self.scene.pages[m.slot] is None for m in meshes),
                    frames=[encode(self.render(clip, skin))])

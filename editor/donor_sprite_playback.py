"""Read-only SSA player and MA layer browser for the import pane."""
import sys

import numpy as np
from PIL import Image, ImageChops

from donor_gbin import require
from donor_sprite_assets import sprite_pages
from donor_sprite_timeline import Timeline, read, supported
from editor_text import tr
from super_rpg_render import encode


def _scalar(part, key, default=0.0):
    return part.samples[key][:, 0].astype(np.float64) if key in part.samples else default


def _pose(timeline):
    """Bake the authored hierarchy once. A -1 parent uses the motion root."""
    frames, count = timeline.frames, len(timeline.parts)
    require(count*frames <= 500000, "SSA poses")
    matrices = np.empty((count, frames, 2, 3), dtype=np.float64)
    alpha = np.empty((count, frames), dtype=np.float32)
    sprites = {}
    for j, part in enumerate(timeline.parts):
        meta = part.meta
        angle = _scalar(part, "ANGL")
        c, s = np.cos(angle), np.sin(angle)
        sx = _scalar(part, "SCAX", 1)
        sy = _scalar(part, "SCAY", 1)
        mat = matrices[j]
        mat[:, 0, 0], mat[:, 1, 0] = sx*c, sx*s
        mat[:, 0, 1], mat[:, 1, 1] = -sy*s, sy*c
        mat[:, 0, 2] = _scalar(part, "POSX")
        mat[:, 1, 2] = _scalar(part, "POSY")
        alpha[j] = np.clip(_scalar(part, "TRAN", 1), 0, 1)*(1-_scalar(part, "HIDE"))
        if j:
            parent = meta["PAID"] + 1
            base = matrices[parent]
            mat[:] = base[:, :, :2] @ mat
            mat[:, :, 2] += base[:, :, 2]
            alpha[j] *= alpha[parent]
        require(np.abs(mat).max() < 1e9, "SSA transform")
        if meta["PART"] != 0:
            continue
        x, y, r, b = meta["AREA"]
        w, h = abs(r-x), abs(b-y)
        if not w or not h:
            continue
        # Order is TL, TR, BR, BL. Animated displacements are in source pixels.
        xy = np.empty((frames, 4, 2), dtype=np.float64)
        xy[:] = ((0,0), (w,0), (w,h), (0,h))
        for axis, key in enumerate("XY"):
            xy[:, :, axis] -= meta.get("ORG"+key, 0)
            if "ORF"+key in part.samples:
                xy[:, :, axis] -= part.samples["ORF"+key]
        for corner in range(4):
            key = f"VERT[{corner}] XY"
            if key in part.samples:
                xy[:, corner] += part.samples[key]
        sprites[j] = xy @ mat[:, :, :2].transpose(0, 2, 1) + mat[:, None, :, 2]
    return sprites, alpha


def _page_scale(game, name, size, regions):
    w, h = size
    path = name.partition("#")[0].lower()
    if path.startswith(("symbol/texture/", "town/avatar/texture/")):
        x, y, right, bottom = regions[0]
        if x == y == 0 and right > 0 and bottom > 0:
            return w/right, h/bottom, False
    # Some releases include high resolution pages with the original logical
    # rectangles. Prefer their native ratio within one pixel of edge padding.
    nominal = 2 if game in (5, 11) and not path.startswith("data/test/") else 1
    right = max(max(r[0],r[2]) for r in regions)
    bottom = max(max(r[1],r[3]) for r in regions)
    if right <= 0 or bottom <= 0:
        return nominal, nominal, True
    fit = min(w/right, h/bottom)
    ratio = next((v for v in (4, 2, 1, .5) if v <= nominal and fit >= v*.95), None)
    if ratio is None:
        return nominal, nominal, True
    return ratio, ratio, fit < ratio


def _tint(image, part, frame):
    samples = part.samples
    if "PCOL mode" not in samples:
        return image
    kind, blend = map(int, samples["PCOL mode"][frame])
    if not kind:
        return image
    if kind == 2:
        corners = np.array([samples[f"PCOL[{i}] RGBA"][frame] for i in (0,1,3,2)])
        tint = Image.fromarray(corners.clip(0,255).astype(np.uint8).reshape(2,2,4))
        rgba = np.asarray(tint.resize(image.size, Image.Resampling.BILINEAR), dtype=np.float32)
    else:
        rgba = samples["PCOL[0] RGBA"][frame].clip(0,255)
    weight = rgba[...,3:4]/255
    rgb = rgba[...,:3]
    data = np.array(image)
    src = data[...,:3]
    if blend == 1:
        rgb = src*rgb/255
    elif blend == 2:
        rgb = src + rgb
    elif blend == 3:
        rgb = src - rgb
    data[...,:3] = (src*(1-weight) + rgb*weight).clip(0,255).astype(np.uint8)
    return Image.fromarray(data)


def _draw(canvas, pic, corners, part, frame, opacity):
    # Clip work to the projected tile, independent of coordinates in the file.
    x, y = np.maximum(0, np.floor(corners.min(axis=0))).astype(int)
    r, b = np.minimum(canvas.size, np.ceil(corners.max(axis=0))).astype(int)
    if x >= r or y >= b:
        return
    x0, y0, x1, y1 = part.meta["AREA"]
    for axis, key, reverse in ((0, "FLPH", x0>x1), (1, "FLPV", y0>y1)):
        flipped = key in part.samples and bool(part.samples[key][frame,0])
        if flipped != reverse:
            corners = corners[[1,0,3,2] if axis == 0 else [3,2,1,0]]
    pts = corners - (x,y)
    pic = _tint(pic, part, frame)
    if np.max(np.abs(pts[2]-pts[1]-pts[3]+pts[0])) < .01:
        a, c = (pts[1]-pts[0])/pic.width
        b1, d = (pts[3]-pts[0])/pic.height
        determinant = a*d - b1*c
        if abs(determinant) < 1e-10:
            return
        px, py = pts[0]
        matrix = np.array((d,-b1,b1*py-d*px,-c,a,c*px-a*py))/determinant
        tile = pic.transform((r-x,b-y), Image.Transform.AFFINE, matrix, Image.Resampling.BILINEAR)
    else:
        # VERT may move corners independently. An inverse projective map
        # keeps all four anchors rather than replacing them by a rectangle.
        coeffs, target = [], []
        for (u,v), (s,t) in zip(pts, ((0,0), (pic.width,0), (pic.width,pic.height), (0,pic.height))):
            coeffs += [(u,v,1,0,0,0,-u*s,-v*s), (0,0,0,u,v,1,-u*t,-v*t)]
            target.extend((s,t))
        try:
            coeff = np.linalg.solve(coeffs, target)
        except np.linalg.LinAlgError:
            return
        if not np.isfinite(coeff).all():
            return
        tile = pic.transform((r-x,b-y), Image.Transform.PERSPECTIVE, coeff, Image.Resampling.BILINEAR)
    if opacity < .999:
        tile.putalpha(tile.getchannel("A").point(lambda p: p*float(opacity)))
    if part.meta.get("TBDT") == 2:
        back = canvas.crop((x,y,r,b))
        both = ImageChops.add(back.convert("RGBa"), tile.convert("RGBa"))
        canvas.paste(both.convert("RGBA"), (x,y))
    else:
        canvas.alpha_composite(tile, (x,y))


class Player:
    def __init__(self, source, archive, name, index, pixels=448):
        require(supported(source.game, name), "SSA source")
        self.source = source
        self.track = Timeline(read(source, archive, name, index))
        self.frames, self.fps = self.track.frames, self.track.fps
        self.pixels = pixels
        self.positions, self.alpha = _pose(self.track)
        self.parts = self.track.parts
        self.all = tr("Все части", "All parts")
        self.clips = {self.all: list(self.positions)}
        self.regions = {}
        for j in self.positions:
            part = self.parts[j]
            self.clips[f"#{j}  {part.name}"] = [j]
            self.regions.setdefault(part.meta.get("PCID",0), []).append(part.meta["AREA"])
        require(self.regions, "SSA sprites")
        self.variants = {}
        for pages in sprite_pages(source, archive, name, self.regions):
            label = pages[0].leaf if len(pages)==1 else f"PCID × {len(pages)}"
            self.variants[label] = pages
        require(self.variants, "SSA pages")
        self.skin = self.clip = None

    def _select_pages(self, skin):
        self.skin = self.clip = None
        self.tiles, self.missing, self.partial = {}, [], False
        self.cropped = {}
        pages = self.variants[skin]
        cache = {}
        area = 0
        for slot, rects in self.regions.items():
            if slot >= len(pages):
                self.missing.append(slot)
                continue
            page = pages[slot]
            atlas = page.image(self.source)
            sx, sy, issue = _page_scale(self.source.game, page.name, atlas.size, rects)
            self.partial |= issue
            for j in self.positions:
                meta = self.parts[j].meta
                if meta.get("PCID", 0) != slot:
                    continue
                x, y, r, b = meta["AREA"]
                rect = (round(min(x,r)*sx), round(min(y,b)*sy), round(max(x,r)*sx), round(max(y,b)*sy))
                x0,y0,x1,y1 = rect
                if x0>=x1 or y0>=y1 or x0>=atlas.width or y0>=atlas.height or x1<=0 or y1<=0:
                    self.partial = True
                    continue
                if x0<0 or y0<0 or x1>atlas.width or y1>atlas.height:
                    # Intersect the actual page, adjusting all four projected
                    # corners. One menu rectangle is 16 times the page width.
                    self.partial = True
                    rect = (max(0,x0),max(0,y0),min(x1,atlas.width),min(y1,atlas.height))
                    a,b,r,d = rect
                    u0,u1 = (a-x0)/(x1-x0),(r-x0)/(x1-x0)
                    v0,v1 = (b-y0)/(y1-y0),(d-y0)/(y1-y0)
                    u = np.array([u0,u1,u1,u0])[None,:,None]
                    v = np.array([v0,v0,v1,v1])[None,:,None]
                    p = self.positions[j]
                    top = (1-u)*p[:,0:1] + u*p[:,1:2]
                    bottom = (1-u)*p[:,3:4] + u*p[:,2:3]
                    self.cropped[j] = top*(1-v) + bottom*v
                    x0,y0,x1,y1 = rect
                key = (slot, rect)
                if key not in cache:
                    area += (x1-x0)*(y1-y0)
                    require(area <= 32000000, "SSA atlas regions")
                    tile = atlas.crop(rect)
                    if max(tile.size) > 1024:
                        tile.thumbnail((1024,1024))
                    cache[key] = tile
                self.tiles[j] = cache[key]
            del atlas
        self.partial |= bool(self.missing)
        self.skin = skin

    def select(self, clip=None, skin=None):
        skin, clip = skin or next(iter(self.variants)), clip or self.all
        require(clip in self.clips and skin in self.variants, "SSA selection")
        if skin != self.skin:
            self._select_pages(skin)
        if clip == self.clip:
            return
        active = [j for j in self.clips[clip] if j in self.tiles]
        draws = []
        for j in active:
            visible = self.alpha[j] > .001
            if visible.any():
                draws.append(self.cropped.get(j,self.positions[j])[visible])
        if not draws:
            draws = [self.positions[j] for j in self.clips[clip]]
        lo = np.min([xy.min(axis=(0,1)) for xy in draws], axis=0)
        hi = np.max([xy.max(axis=(0,1)) for xy in draws], axis=0)
        self.scale = (self.pixels-12)/max(1, max(hi-lo))
        self.offset = 6 - lo*self.scale
        self.size = tuple(np.ceil((hi-lo)*self.scale).astype(int) + 12)
        self.active = active
        self.clip = clip

    def render(self, frame):
        require(0 <= frame < self.frames and self.clip in self.clips, "SSA frame")
        canvas = Image.new("RGBA", self.size)
        visible = [j for j in self.active if self.alpha[j,frame] > .001]
        def priority(j):
            track = self.parts[j].samples.get("PRIO")
            return track[frame,0] if track is not None else 0
        for j in sorted(visible, key=priority):
            pts = self.cropped.get(j,self.positions[j])[frame]*self.scale + self.offset
            _draw(canvas, self.tiles[j], pts, self.parts[j], frame, self.alpha[j,frame])
        return canvas

    def batch(self, args):
        first, count = args.get("start",0), args.get("count",1)
        require(type(first) is int and 0 <= first < self.frames and type(count) is int and 1 <= count <= 12, "SSA range")
        self.select(args.get("clip"), args.get("skin"))
        return dict(clip=self.clip, clips=[k for k,ids in self.clips.items() if k==self.all or ids[0] in self.tiles],
                    skin=self.skin, skins=list(self.variants),
                    fps=self.fps, total=self.frames, start=first, pages=len(self.variants[self.skin]),
                    bones=len(self.active), partial=self.partial, missing=self.missing,
                    frames=[encode(self.render(t)) for t in range(first,min(first+count,self.frames))])


def create(source, archive, name, index):
    from donor_ma import supported as is_layout, Scene, LayerView
    if is_layout(source.game, name):
        return LayerView(source, Scene(read(source, archive, name, index), source, archive, name))
    return Player(source, archive, name, index)


if __name__ == "__main__":
    from donor_image import source_for
    from donor_portrait_playback import serve
    root, cli, game, archive, name, index = sys.argv[1:]
    player = create(source_for(root, cli, int(game)), archive, name, int(index))
    serve(player, sys.stdin.buffer, sys.stdout)

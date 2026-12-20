"""CPU rasterizer for the small transparent animation preview in the import pane."""
import base64
import io
import math
import numpy as np
from PIL import Image

from super_rpg_spine import check
from super_rpg_pose import Pose


def straight_alpha(image):
    # Spine pages are premultiplied. The 3D viewer and the Unity cutout shader
    # consume straight alpha. Convert only on the way out of the preview.
    if image.mode != "RGBA":
        image = image.convert("RGBA")
    raw = np.array(image)
    alpha = raw[..., 3]
    partial = (alpha > 0) & (alpha < 255)
    if np.any(partial):
        px = raw[partial]
        scale = px[:, 3:4].astype(np.uint32)
        px[:, :3] = np.minimum(255, (px[:, :3].astype(np.uint32)*255+scale//2)//scale)
        raw[partial] = px
    return Image.fromarray(raw)


def bounds(frame):
    points = [v for i,a,v,c in frame.visible() if c[3] > .01]
    if points:
        p = np.concatenate(points)
        return p.min(0), p.max(0)


def camera(rig, clip, skin, pixels):
    # Use one view across chunks. Every sample is evaluated with the same skin
    # and constraints as the eventual frames, including weapon and FX vertices.
    views = []
    for t in np.linspace(0, clip.duration, min(15, 1+math.ceil(clip.duration*15))):
        view = bounds(Pose(rig, clip, float(t), skin))
        if view is not None:
            views.append(view)
    if not views:
        view = bounds(Pose(rig, skin=skin))
        if view is not None:
            views.append(view)
    if not views:
        # A hide-all timeline can legitimately consist of transparent frames.
        radius = max(1., rig.width, rig.height)*.5
        views.append((np.full(2, -radius), np.full(2, radius)))
    lo = np.min([v[0] for v in views], axis=0)
    hi = np.max([v[1] for v in views], axis=0)
    scale = pixels*.9/max(1e-4, max(hi-lo))
    return (lo+hi)*.5, np.array((scale, -scale)), pixels


def _fragments(points, triangles, pixels):
    # Evaluate all triangles in batches. This avoids thousands of small PIL
    # transforms per frame and keeps memory bounded during full-screen flashes.
    p, q, r = (points[k] for k in triangles.T)
    u, v = q-p, r-p
    det = u[:, 0]*v[:, 1]-u[:, 1]*v[:, 0]
    mn = np.ceil(np.minimum(np.minimum(p, q), r)).clip(0, pixels).astype(np.int32)
    mx = (np.floor(np.maximum(np.maximum(p, q), r))+1).clip(0, pixels).astype(np.int32)
    w, h = (mx-mn).T
    n = np.where(np.abs(det) > 1e-5, w*h, 0)
    acc = np.cumsum(n, dtype=np.int64)
    check(len(acc) and acc[-1] <= 20_000_000, "raster size")
    start = 0
    while start < len(n):
        pos = acc[start-1] if start else 0
        stop = int(np.searchsorted(acc, pos+360000, side="right"))
        check(stop > start, "triangle size")
        ids = np.repeat(np.arange(start, stop, dtype=np.int32), n[start:stop])
        if not len(ids):
            break
        j = np.arange(len(ids), dtype=np.int32)-np.repeat((acc[start:stop]-n[start:stop]-pos).astype(np.int32), n[start:stop])
        x = mn[ids, 0]+j % w[ids]
        y = mn[ids, 1]+j // w[ids]
        dx, dy = x.astype(np.float32)-p[ids, 0], y.astype(np.float32)-p[ids, 1]
        a = (dx*v[ids, 1]-dy*v[ids, 0])/det[ids]
        b = (dy*u[ids, 0]-dx*u[ids, 1])/det[ids]
        inside = (a >= -1e-5) & (b >= -1e-5) & (a+b <= 1.00001)
        if inside.any():
            yield ids[inside], (y*pixels+x)[inside], a[inside], b[inside]
        start = stop


def render(frame, atlas, view):
    center, scale, pixels = view
    positions, coords, triangles, tints, layers = [], [], [], [], []
    n = 0
    for layer, (slot, a, p, tint) in enumerate(frame.visible()):
        if tint[3] <= .001:
            continue
        positions.append(p)
        coords.append(a.uv)
        triangles.append(a.faces+n)
        layers.append(np.full(len(a.faces), layer, dtype=np.int32))
        tints.append((a.page, tint, frame.rig.slots[slot][4]))
        n += len(p)
    if not positions:
        return Image.new("RGBA", (pixels, pixels))
    pos = ((np.concatenate(positions)-center)*scale+pixels*.5-.5).astype(np.float32)
    faces = np.concatenate(triangles)
    uv = np.concatenate(coords).astype(np.float32)
    layers = np.concatenate(layers)
    ids, values, fragments = [], [], []
    for tri, xy, a, b in _fragments(pos, faces, pixels):
        i, j, k = faces[tri].T
        coords = uv[i]*(1-a-b)[:, None]+uv[j]*a[:, None]+uv[k]*b[:, None]
        ids.append(xy)
        values.append(coords)
        fragments.append(layers[tri])
    if not ids:
        return Image.new("RGBA", (pixels, pixels))
    dest = np.concatenate(ids)
    values = np.concatenate(values)
    layers = np.concatenate(fragments)
    colours = np.empty((len(dest), 4), dtype=np.float32)
    pages = np.array([v[0] for v in tints], dtype=np.int32)[layers]
    for i in np.unique(pages):
        tex = atlas[i]
        h, w = tex.shape[:2]
        mask = pages == i
        xy = values[mask]*np.array((w, h), dtype=np.float32)-.5
        xy[:, 0] = xy[:, 0].clip(0, w-1)
        xy[:, 1] = xy[:, 1].clip(0, h-1)
        x, y = xy.astype(np.int32).T
        rx, ry = np.minimum(x+1, w-1), np.minimum(y+1, h-1)
        fx = (xy[:, 0:1]-x[:, None]).astype(np.float32)
        fy = (xy[:, 1:2]-y[:, None]).astype(np.float32)
        colours[mask] = ((tex[y,x]*(1-fx)+tex[y,rx]*fx)*(1-fy)+(tex[ry,x]*(1-fx)+tex[ry,rx]*fx)*fy)
    tint = np.array([v[1] for v in tints], dtype=np.float32)
    tint[:, :3] *= tint[:, 3:4]
    colours *= tint[layers]/255.
    # An additive layer contributes light without occluding the layers below.
    additive = np.array([v[2] == 1 for v in tints])[layers]
    glow = np.zeros(pixels*pixels, dtype=np.float32)
    if additive.any():
        np.maximum.at(glow, dest[additive], colours[additive, 3])
        colours[additive, 3] = 0
    order = np.argsort(dest, kind="stable")
    dest = dest[order]
    colours = colours[order]
    layers = layers[order]
    keep = np.r_[True, (dest[1:] != dest[:-1]) | (layers[1:] != layers[:-1])]
    dest, colours = dest[keep], colours[keep]
    start = np.flatnonzero(np.r_[True, dest[1:] != dest[:-1]])
    pos = np.r_[start[1:], len(dest)]-1
    result = np.zeros((pixels*pixels, 4), dtype=np.float32)
    while len(pos):
        i = dest[pos]
        result[i] += colours[pos]*(1-result[i, 3:4])
        more = (pos > start) & (result[i, 3] < .999)
        pos, start = pos[more]-1, start[more]
    result[:, 3] = np.maximum(result[:, 3], glow)
    result[:, :3] /= np.maximum(result[:, 3:4], 1./255)
    return Image.fromarray(np.rint(result.reshape(pixels, pixels, 4)*255).clip(0,255).astype("uint8"))


def encode(image):
    buf = io.BytesIO()
    image.save(buf, "PNG", compress_level=1)
    return base64.b64encode(buf.getvalue()).decode("ascii")

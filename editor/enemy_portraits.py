"""Bake the catalogue atlas from the same textured game prefabs as the model viewer."""
import base64
import io
from pathlib import Path

from model_preview import Image, geometry, np
from catalog import game_assets
from stand import RESOURCE_CACHE, SOURCE, PORTABLE, MOD, BUILD

TILE = 112
COLUMNS = 16
ATLAS = (RESOURCE_CACHE if PORTABLE else Path(__file__).parent)/"enemy-portraits.png"


def decode(encoded, dtype, columns):
    return np.frombuffer(base64.b64decode(encoded), dtype).reshape(-1, columns)


def render(model, basis=None):
    size = TILE * 2
    if basis is None:
        yaw, pitch = np.deg2rad([17, 7])
        right = np.array([np.cos(yaw), 0, -np.sin(yaw)])
        forward = np.array([np.sin(yaw)*np.cos(pitch), np.sin(pitch), np.cos(yaw)*np.cos(pitch)])
        basis = np.stack([right, -np.cross(forward, right), forward], axis=1)
    meshes = [(part, decode(part["positions"], "<f4", 3) @ basis) for part in model["meshes"]]
    points = np.concatenate([p[:, :2] for _, p in meshes])
    low, high = points.min(0), points.max(0)
    scale = (size - 12) / max(high - low)
    default = np.array([[[172, 168, 189, 255]]], dtype=np.uint8)
    textures = {k: np.asarray(Image.open(io.BytesIO(base64.b64decode(v))).convert("RGBA"))
                for k, v in model["textures"].items()}
    pixels = np.zeros((size*size, 4), dtype=np.uint8)
    depth = np.full(size*size, -np.inf)
    for mesh, vertices in meshes:
        screen = vertices.copy()
        screen[:, :2] = (screen[:, :2] - (low+high)*.5)*scale + size*.5
        uv = decode(mesh["uv"], "<f4", 2)
        for material in mesh["parts"]:
            texture = textures.get(material["texture"], default)
            faces = decode(material["indices"], "<i4", 3)
            for start in range(0, len(faces), 128):
                inds = faces[start:start+128]
                tri = screen[inds]
                lo = np.maximum(0, np.floor(tri[:, :, :2].min(1)).astype(int))
                hi = np.minimum(size-1, np.ceil(tri[:, :, :2].max(1)).astype(int))
                widths, heights = (hi-lo+1).T
                area = widths*heights
                face = np.repeat(np.arange(len(tri)), area)
                index = np.arange(len(face)) - np.repeat(area.cumsum()-area, area)
                x = lo[face, 0] + index % widths[face]
                y = lo[face, 1] + index // widths[face]
                a, b, c = tri.transpose(1, 0, 2)
                ab, ac = b-a, c-a
                det = ab[:, 0]*ac[:, 1]-ab[:, 1]*ac[:, 0]
                divisor = np.where(abs(det)>1e-8, det, np.inf)[face]
                px, py = x+.5-a[face, 0], y+.5-a[face, 1]
                u = (px*ac[face, 1]-py*ac[face, 0])/divisor
                v = (ab[face, 0]*py-ab[face, 1]*px)/divisor
                inside = np.isfinite(divisor) & (u>=0) & (v>=0) & (u+v<=1)
                face, u, v, pixel = face[inside], u[inside], v[inside], (y*size+x)[inside]
                z = a[face, 2]+u*ab[face, 2]+v*ac[face, 2]
                tex = uv[inds[face]]
                sample = tex[:, 0]*(1-u-v)[:, None]+tex[:, 1]*u[:, None]+tex[:, 2]*v[:, None]
                h, w = texture.shape[:2]
                rgba = texture[(sample[:, 1]*h).astype(int)%h, (sample[:, 0]*w).astype(int)%w]
                visible = (rgba[:, 3]>72) & (z>depth[pixel])
                ids = np.flatnonzero(visible)
                if ids.size:
                    order = ids[np.lexsort((-z[ids],pixel[ids]))]
                    nearest = order[np.r_[True, np.diff(pixel[order])!=0]]
                    pixels[pixel[nearest]] = rgba[nearest]
                    depth[pixel[nearest]] = z[nearest]
    picture = Image.fromarray(pixels.reshape(size, size, 4))
    if not picture.getbbox():
        raise ValueError("The prefab rendered an empty portrait")
    return picture.resize((TILE, TILE), Image.Resampling.LANCZOS)


def bake(game=SOURCE, target=ATLAS,cancel=None):
    with game_assets(game) as assets:
        rows = assets.rows("DbCharaEnemy")[1]
        keys = sorted({f"C{r['base_model_num_']:04}_{r['base_color_num_']:03}" for r in rows})
        paths = {k: next(p["asset"] for p in assets.character_prefabs[k] if "/Language/" not in p["asset"]) for k in keys}
    atlas = Image.new("RGBA", (COLUMNS*TILE, ((len(keys)+COLUMNS-1)//COLUMNS)*TILE))
    for i, key in enumerate(keys):
        if cancel:cancel()
        atlas.paste(render(geometry(game, paths[key])), (i%COLUMNS*TILE, i//COLUMNS*TILE))
        if not PORTABLE and i%16==15: print(f"{i+1}/{len(keys)}", flush=True)
    atlas.save(target, pnginfo=atlas_metadata(keys))


def atlas_metadata(keys):
    from PIL.PngImagePlugin import PngInfo
    info = PngInfo()
    info.add_text("models", " ".join(keys))
    return info


if __name__ == "__main__":
    bake()

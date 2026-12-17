"""Use the actual normal-form weapon prefab and color variant for each catalogue thumbnail."""
import base64
import io
from pathlib import Path, PurePosixPath

from catalog import game_assets
from enemy_portraits import COLUMNS, TILE, atlas_metadata, decode, render
from item_catalog import item_models, item_tables
from model_preview import Image, assembled, np
from stand import RESOURCE_CACHE, SOURCE, PORTABLE, MOD, BUILD

ATLAS = (RESOURCE_CACHE if PORTABLE else Path(__file__).parent)/"weapon-portraits.png"


def weapon_view(model):
    # Frame the broad side, including flat blades and guns authored along different axes.
    points = np.unique(np.concatenate([decode(m["positions"], "<f4", 3) for m in model["meshes"]]), axis=0)
    _, axes = np.linalg.eigh(np.cov(points.T))
    length, normal = axes[:, 2], axes[:, 0]
    along = points @ length
    if abs(along.min()) > abs(along.max()):
        length = -length  # The grip is at the prefab origin.
    if normal[np.argmax(abs(normal))] < 0:
        normal = -normal
    side = np.cross(normal, length)
    tilt = np.deg2rad(10)
    width = side * np.cos(tilt) - normal * np.sin(tilt)
    depth = normal * np.cos(tilt) + side * np.sin(tilt)
    return np.column_stack(((width-length) / np.sqrt(2), (-width-length) / np.sqrt(2), depth))


def bake(game=SOURCE, target=ATLAS,cancel=None):
    with game_assets(game) as assets:
        fittings = {r["id_"]: r for r in assets.rows("DbAttach")[1]}
        weapons = {m["asset"] for _, rows in item_tables(assets) for r in rows if r["category_"] == 1
                   for m in item_models(r, fittings, assets.equipment_models) if m["role"] == "normal"}
        paths = sorted(weapons, key=lambda p: PurePosixPath(p).stem)
        keys = [PurePosixPath(p).stem for p in paths]
        atlas = Image.new("RGBA", (COLUMNS*TILE, ((len(paths)+COLUMNS-1)//COLUMNS)*TILE))
        for i, path in enumerate(paths):
            if cancel:cancel()
            model = assembled(assets, path, ())
            atlas.paste(render(model, weapon_view(model)), (i % COLUMNS*TILE, i // COLUMNS*TILE))
            assets.bundles.clear()
        atlas.save(target, pnginfo=atlas_metadata(keys))


def portraits():
    result = {}
    with Image.open(ATLAS) as atlas:
        for i, key in enumerate(atlas.info["models"].split()):
            x, y = i % COLUMNS*TILE, i // COLUMNS*TILE
            with io.BytesIO() as data:
                atlas.crop((x,y,x+TILE,y+TILE)).save(data, "PNG")
                result[key] = base64.b64encode(data.getvalue()).decode("ascii")
    return result


if __name__ == "__main__":
    bake()

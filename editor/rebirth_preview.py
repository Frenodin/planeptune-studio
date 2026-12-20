"""Preview source geometry without Unity or writing extracted assets."""
import argparse
from pathlib import Path
import io
import base64
import json
from rebirth import Install
from rebirth_hero import neptune
from rebirth_ism import parse


def cell_entry(source, game, index, path):
    """Some base PACs contain the same map paths at different catalogue indices."""
    matches = [r for r in source.entries.get(path.lower(), ()) if not r.dlc and r.index == index]
    if source.game != game or len(matches) != 1:
        raise ValueError("Map ID")
    return matches[0]


def scene(view, textures):
    def binary(x):
        return base64.b64encode(x.astype("<f4" if x.dtype.kind=="f" else "<i4",copy=False).tobytes()).decode("ascii")
    parts=[]
    images={}
    for key,indices in view["parts"].items():
        buf=io.BytesIO()
        textures[key+"_c"].save(buf,"PNG")
        images[key]=base64.b64encode(buf.getvalue()).decode("ascii")
        parts.append(dict(texture=key,indices=binary(indices),sourcePart=view.get("partLabels",{}).get(key,key),
                          sourceMaps=view.get("sourceMaps",{}).get(key,[])))
    return dict(textures=images,missingParts=view.get("missingParts",[]),meshes=[dict(positions=binary(view["vertices"]),
                normals=binary(view["normals"]),uv=binary(view["uv"]),parts=parts)])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--game",required=True)
    p.add_argument("--reader",required=True)
    p.add_argument("--asset",required=True)
    opts=p.parse_args()
    if opts.asset.startswith("@pose/"):
        from donor_pose import preview
        try:
            if len(opts.asset)>26000:raise ValueError("Motion request length")
            request=json.loads(base64.b64decode(opts.asset[6:],altchars=b"-_",validate=True))
            result=preview(opts.game,opts.reader,request)
            print(json.dumps(result,allow_nan=False,separators=(",",":")))
        except (ValueError,TypeError,KeyError,IndexError,StopIteration,OSError) as exc:
            raise SystemExit("3D · "+(str(exc) or "Motion selection"))
        raise SystemExit
    if opts.asset.startswith("@motion/"):
        from import_motion import preview
        request=json.loads(base64.urlsafe_b64decode(opts.asset[8:]))
        try:result=preview(opts.game,Path(opts.reader).parent,request)
        except (ValueError,KeyError,IndexError,OSError) as exc:
            raise SystemExit(str(exc) or "Motion")
        print(json.dumps(result,separators=(",",":")))
        raise SystemExit
    if opts.asset.startswith("@item/"):
        from donor_items import preview
        print(json.dumps(preview(opts.game,opts.reader,opts.asset),separators=(",",":")))
        raise SystemExit
    if opts.asset.startswith("@file/"):
        from donor_model import preview_file
        try:
            result=preview_file(opts.game,opts.reader,opts.asset)
            print(json.dumps(result,separators=(",",":")))
        except (ValueError,KeyError,IndexError,StopIteration,OSError) as exc:
            raise SystemExit("3D · "+(str(exc) or "Unsupported mesh layout"))
        raise SystemExit
    if opts.asset=="@world.glb":
        from donor_world import open_scene
        if "|@cell/" in opts.game:
            from donor_world import collect, encode, overview
            root, key = opts.game.rsplit("|@cell/", 1)
            game, index, path = key.split("/", 2)
            source = Install(opts.reader, root)
            entry = cell_entry(source, int(game), int(index), path)
            objects, images, meta = collect(source, entry.name)
            print(json.dumps(open_scene(encode(overview(objects), images, meta)), separators=(",",":")))
            raise SystemExit
        if "|" in opts.game:
            from world_project import read_cell
            path,key=opts.game.rsplit("|",1)
            print(json.dumps(read_cell(Path(path),key),separators=(",",":")))
            raise SystemExit
        file=Path(opts.game)
        if file.suffix.lower()!=".glb" or file.stat().st_size>260<<20:raise ValueError("GLB")
        print(json.dumps(open_scene(file.read_bytes()),separators=(",",":")))
        raise SystemExit
    if opts.asset.startswith("@player/"):
        from donor_sets import assemble
        from rebirth_build import open_donor
        selection,_,fit=opts.asset.partition("?fit=")
        _,number,person,slot,path=selection.split("/",4)
        install=open_donor(dict(game=int(number),folder=opts.game),Path(opts.reader).parent)
        options=None
        if "?options=" in opts.asset:
            outfit,hat,weapon,pose,kind=selection.split("?options=",1)[1].split(",")
            options=dict(costume=int(outfit),accessory=int(hat),weapon=int(weapon),pose=int(pose or 0),slot=kind)
        view,images,details=assemble(install,person,slot,options,path.split("?",1)[0])
        if fit:
            from cross_fitting import apply
            parts=json.loads(base64.urlsafe_b64decode(fit))
            fitted=apply(install.game,view,images,parts,Path(opts.reader).parent)
            details=([] if any(x["kind"]=="costume" for x in parts) else details[:1])+fitted
        print(json.dumps(dict(scene(view,images),equipment=details),separators=(",",":")))
        raise SystemExit
    if opts.asset.startswith("Data/StreamingAssets/aa/Switch/") or opts.asset in ("MODEL/CHARA/005/002.ism2","MODEL/CHARA/315/002.ism2"):
        switch=opts.asset.startswith("Data/")
        if switch:
            from svs_switch import Switch,geometry
            from game_maker_mesh import preview
            if "/chara_c" in opts.asset:
                from unlimited_switch import Unlimited
                game=Unlimited(opts.game)
            else:game=Switch(opts.game)
        else:
            from reverse_ps5 import Reverse,geometry
            game=Reverse(opts.game,opts.reader)
        form,=(f for f in game.profile(False)[0]["forms"].values() if f["mesh"]==opts.asset)
        view,images=geometry(game,form)
        print(json.dumps(scene(preview(view) if switch else view,images),separators=(",",":")))
        raise SystemExit
    if opts.asset.lower().endswith(".pssg") or opts.asset.startswith("MODEL/CHARA/") and opts.asset.endswith(".ism2"):
        from ps3_disc import Disc
        from ps3_mesh import geometry
        game=Disc(opts.game,opts.reader)
        form,=(f for f in game.profile(False)[0]["forms"].values() if f["mesh"]==opts.asset)
        view,images=geometry(game,form)
        print(json.dumps(scene(view,images),separators=(",",":")))
        raise SystemExit
    if opts.asset.endswith(".uasset"):
        from four_go import FourGO
        from four_go_mesh import geometry
        game=FourGO(opts.game,opts.reader)
        form,=(f for f in game.profile(False)[0]["forms"].values() if f["mesh"]==opts.asset)
        view,images=geometry(game,form)
        print(json.dumps(scene(view,images),separators=(",",":")))
        raise SystemExit
    if opts.asset.endswith(".mdl"):
        from virtual_stars import VirtualStars
        from virtual_stars_mesh import geometry
        game=VirtualStars(opts.game,opts.reader)
        form,=(f for f in game.profile(False)[0]["forms"].values() if f["mesh"]==opts.asset)
        view,images=geometry(game,form)
        print(json.dumps(scene(view,images),separators=(",",":")))
        raise SystemExit
    if opts.asset.endswith(".pck"):
        from noire import Noire
        from noire_mesh import geometry
        game=Noire(opts.game)
        form,=(f for f in game.profile(False)[0]["forms"].values() if f["mesh"]==opts.asset)
        view,images=geometry(game,form)
        print(json.dumps(scene(view,images),separators=(",",":")))
        raise SystemExit
    if opts.asset.endswith(".tmd2"):
        from ninja_wars import NinjaWars, BODY
        from ninja_mesh import geometry
        if opts.asset!=BODY:raise ValueError("Ninja Wars · pl000")
        game=NinjaWars(opts.game)
        view,images=geometry(game,game.profile(False)[0]["forms"]["hdd"])
        print(json.dumps(scene(view,images),separators=(",",":")))
        raise SystemExit
    if opts.asset.endswith(".cat"):
        from action_u import ActionU
        from action_u_mesh import geometry
        from megatag import MegaTag
        game=(MegaTag if opts.asset.startswith("chara/") else ActionU)(opts.game)
        form,=(f for f in game.profile(False)[0]["forms"].values() if f["mesh"]==opts.asset)
        view,images=geometry(game,form)
        print(json.dumps(scene(view,images),separators=(",",":")))
        raise SystemExit
    if opts.asset.endswith(".prefab"):
        from game_maker import GameMaker
        from game_maker_mesh import geometry,preview
        from riders import Riders, TITLE
        game=(Riders if Path(opts.game,TITLE+"_Data").is_dir() else GameMaker)(opts.game)
        form,=(f for f in game.profile(False)[0]["forms"].values() if f["mesh"]==opts.asset)
        view,images=geometry(game,form)
        print(json.dumps(scene(preview(view),images),separators=(",",":")))
        raise SystemExit
    install=Install(opts.reader,opts.game)
    images={}
    profile=neptune(install,lambda key,portrait,imageset:images.update({key:imageset}))
    kind=next((k for k,v in profile["forms"].items() if v["mesh"]==opts.asset),None)
    if kind is None:
        raise ValueError("This asset is not an equipped Neptune form")
    record=install.choose(opts.asset,profile["forms"][kind].get("meshArchive"))
    print(json.dumps(scene(parse(install.read(record),vii=install.app=="460120"),images[kind]),separators=(",",":")))

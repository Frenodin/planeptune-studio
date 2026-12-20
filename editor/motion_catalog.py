"""Per-form motion choices. Always re-resolve selections from the installed game."""
import re
from donor_motion import sample,validate

GAMES={15,16,17}
UNITY={6,7,18,19}


def indexed_paths(source):
    archive="GAME2" if source.game==17 else "game"
    ext="ism2" if source.game==15 else "cl3"
    grouped={}
    for path in source.table(archive):
        match=re.fullmatch(r"(MODEL/CHARA/\d+)/MOTION/(\d{3,4})\."+ext,path)
        if match:
            grouped.setdefault(match[1],{})[match[2]]=(archive,path)
    return grouped


def choices(source,rows):
    if source.game==20:
        import super_rpg
        return super_rpg.choices(source,rows)
    if source.game in UNITY:
        import unity_motion
        return unity_motion.choices(source,rows)
    if source.game in (8,9,10,11,12,13,14,21):
        if source.game==21:from viir_motion import entries
        elif source.game==14:from pssg_motion import entries
        elif source.game==12:from virtual_stars_motion import entries
        elif source.game==13:from four_go_motion import entries
        elif source.game==11:from sd_motion import entries
        else:from cat_motion import entries
        for row in rows:
            options={k:[i for i,_ in entries(source,f)] for k,f in row["forms"].items()}
            if any(options.values()):row["clips"]=options
        if source.game==12:
            from virtual_stars_gear import choices as stars_choices
            return stars_choices(source,rows)
        if source.game==21:
            from viir_people import choices as viir_choices
            return viir_choices(source,rows)
        return rows
    if source.game not in GAMES:return rows
    paths=indexed_paths(source)
    for row in rows:
        clips={kind:sorted(paths.get(mesh.rsplit("/",1)[0],{})) for kind,mesh in row["forms"].items()}
        if any(clips.values()):row["clips"]=clips
    return rows


def build_motion(source,form,view,target,selection,animation):
    if source.game in UNITY:
        import unity_motion
        return unity_motion.build_motion(source,form,selection,animation)
    if source.game in (8,9,10,11,12,13,14,20,21):
        if source.game==20:from super_rpg import build_motion as build
        elif source.game==21:from viir_motion import build_motion as build
        elif source.game==14:from pssg_motion import build_motion as build
        elif source.game==12:from virtual_stars_motion import build_motion as build
        elif source.game==13:from four_go_motion import build_motion as build
        elif source.game==11:from sd_motion import build_motion as build
        else:from cat_motion import build_motion as build
        return build(source,form,view,target,selection)
    if source.game not in GAMES or not isinstance(selection,str):raise ValueError("Motion source")
    paths=indexed_paths(source).get(form["mesh"].rsplit("/",1)[0],{})
    if selection not in paths:raise ValueError("Unknown motion for character and form")
    archive,path=paths[selection]
    data=source.read(archive,path)
    if source.game==15:
        from ps3_mesh import mk2_name
        from donor_motion import sample_tracks,tracks
        dt,frames,channels=tracks(data)
        # Match the aliases already used for the mesh. Otherwise forearm and
        # toe curves were silently replaced by the reference pose on mk2 rigs.
        mapped={mk2_name(k):v for k,v in channels.items()}
        if len(mapped)!=len(channels):raise ValueError("mk2 joint alias")
        clip=sample_tracks(view,target,dt,frames,mapped)
    else:clip=sample(data,view,target)
    validate(clip)
    return clip

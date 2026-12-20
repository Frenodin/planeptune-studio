"""Per-form motion choices. Always re-resolve selections from the installed game."""
import re
from donor_motion import sample,validate

GAMES={15,16,17}
UNITY={6,7,18,19}


def indexed_paths(source):
    if hasattr(source,"_console_motion_paths"):
        return source._console_motion_paths
    archive="GAME2" if source.game==17 else "game"
    ext="ism2" if source.game==15 else "cl3"
    grouped={}
    table=source.table(archive)
    for path in table:
        match=re.fullmatch(r"(MODEL/CHARA/\d+)/MOTION/(\d{3,4})\."+ext,path)
        if match and table[path][-1]>0:
            grouped.setdefault(match[1],{})[match[2]]=(archive,path)
    source._console_motion_paths=grouped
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
    from donor_console_gear import choices as console_choices
    return console_choices(source,rows,paths)


def mk2_channels(view,channels,selection):
    """Resolve the source clip's own toe and spine conventions before retargeting."""
    from ps3_mesh import mk2_name
    from rebirth_rig import canonical_bones
    source=set(view["mk2Bones"])
    unused=set()
    for side in "LR":
        pair={side+"_foot_02",side+"_toe"}
        if pair<=channels.keys():
            # Some 9xx files have the bound toe plus a separate tip. Only
            # one of these two exact names occurs in the selected bind pose.
            if len(pair & source)!=1:raise ValueError("mk2 toe alias")
            unused.update(pair-source)
    labels=[mk2_name(k) for k in channels if k not in unused]
    canonical=canonical_bones(labels)
    if len(set(canonical))!=len(labels):raise ValueError("mk2 joint alias")
    mapped=dict(zip(canonical,(v for k,v in channels.items() if k not in unused)))
    # Blanc's second take set explicitly names the head joint neck_head,
    # next to the neck and its separate Head_Collision helper.
    if ("head" not in mapped and {"neck","neck_head","Head_Collision"}<=mapped.keys()
            and {2,3,4}<=mapped["neck_head"].keys()):
        mapped["head"]=mapped.pop("neck_head")
    # Mesh and motion can start their spine numbering at different offsets.
    # Keep manual bone remaps on the mesh while resolving each side once.
    local=dict(view,sourceBones=canonical_bones(view["bones"],view["parents"]))
    if (selection in ("901","930","931","932","933","934","935")
            and view.get("motionScale")==71):
        root=mapped.get("root",{}).get(1)
        # These takes use the metre-scale authoring rig even on a 1:100
        # character. Confirm the authored pelvis height before scaling travel.
        if root is not None and .5<=root[0,1]<=1.5:
            local["motionScale"]=.71
    return local,mapped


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
    from donor_costume_motion import locate
    archive,path=locate(indexed_paths(source),form,selection)
    data=source.read(archive,path)
    if source.game==15:
        from donor_motion import sample_tracks,tracks
        dt,frames,channels=tracks(data,mesh=view)
        local,mapped=mk2_channels(view,channels,selection)
        clip=sample_tracks(local,target,dt,frames,mapped)
    else:clip=sample(data,view,target)
    validate(clip)
    return clip

"""Spine previews and layered 2D meshes for Studio's character wizard."""
from collections import defaultdict
from pathlib import Path
import math
import re
from struct import pack
import numpy as np

from super_rpg import check, script, SKIN
from super_rpg_atlas import resolve, page
from super_rpg_spine import Reader
from super_rpg_pose import Pose
from super_rpg_render import camera, render, encode, straight_alpha

FPS = 24
SIZE = 384


def skeleton(source, entry):
    if source._rig and source._rig[0] == entry:
        return source._rig[1]
    is_json = entry.name.startswith("effects/") and entry.name.endswith(".json")
    check(entry.kind == "TextAsset" and (is_json or entry.name.endswith(".skel")), "Spine skeleton")
    data = script(source.obj(entry.archive, entry.path_id))
    if is_json:
        from super_rpg_json import JsonRig
        rig = JsonRig(data)
    else:
        rig = Reader(data).setup().scan()
    resolve(source, entry, rig)
    rig.selected_clip = None
    source._rig = (entry, rig)
    return rig


def idle(rig):
    for name in ("Idle_battle", "Idle", "Idle_explo", "CS_Idle", "idle", "Animation"):
        if name in rig.clips:
            return name
    if len(rig.clips) > 1:
        if not hasattr(rig, "visible_clip"):
            rig.visible_clip = next((name for name in rig.clips
                                     if _has_picture(rig, rig.selected(name))), None)
        if rig.visible_clip:
            return rig.visible_clip
    return next(iter(rig.clips), None)


def _has_picture(rig, clip):
    return any(any(True for _ in Pose(rig, clip, t*clip.duration).visible())
               for t in (0., .25, .5, .75))


def playback(source, entry, clip=None, start=0, count=30, skin=None):
    """Return one bounded range. A long-lived CLI keeps the rig, pages and camera."""
    rig = skeleton(source, entry)
    variants = [n for n in rig.skins if n != "default"] or ["default"]
    skin = skin or ("normal" if "normal" in variants else variants[0])
    clip = clip or idle(rig)
    check(clip in rig.clips and skin in variants and 0 <= count <= 60, "clip / skin / count")
    total = max(1, math.ceil(rig.clips[clip][1]*FPS-1e-4))
    check(0 <= start < total, "frame range")
    if rig.selected_clip != (clip, skin):
        timeline = rig.selected(clip)
        rig.view = camera(rig, timeline, skin, SIZE)
        rig.timeline = timeline
        rig.selected_clip = clip, skin
    result = dict(clips=list(rig.clips), clip=clip, skins=variants, skin=skin, fps=FPS, total=total,
                  start=start, frames=[], bones=len(rig.bones), slots=len(rig.slots), pages=len(rig.textures))
    if count:
        if not hasattr(rig, "atlas"):
            rig.atlas = [np.asarray(page(source, r)) for r in rig.textures]
        for j in range(start, min(total, start+count)):
            frame = Pose(rig, rig.timeline, j/FPS, skin)
            result["frames"].append(encode(render(frame, rig.atlas, rig.view)))
    return result


def choose_pose(rig):
    name = idle(rig)
    if name:
        anim = rig.selected(name)
        for t in (0., .5, .25, .75, .1, .9):
            pose = Pose(rig, anim, t*anim.duration)
            if any(True for _ in pose.visible()):
                return pose
    return Pose(rig)


def slots(source, entry):
    rig = skeleton(source, entry)
    out = []
    for i, mat in enumerate(rig.materials):
        n = sum(len(a.faces) for skin in rig.skins.values() for a in skin.values()
                if getattr(a, "page", None) == i)
        out.append(dict(name=Path(mat.name).stem, triangles=n, images=[rig.textures[i].name]))
    return out


def _links(rig):
    """Assign the closest named limb, including alternate hands and profile legs."""
    from rebirth_rig import MAP
    names = [re.sub("[^a-z0-9]", "", n.lower()) for n in rig.bones]
    if_rig = "bicepl" in names
    compa = "lthigh1" in names and "lleg1ik" in names
    candidates = defaultdict(list)
    for i, name in enumerate(names):
        if name in ("pelvis", "hip", "hips", "spine0", "spine00"):
            candidates["root"].append(i)
        elif re.fullmatch("spine0?[1-4]", name):
            candidates["spine_%02d" % min(2, int(name[-1])-1)].append(i)
        elif name in ("neck", "neck1", "neck01", "neck2", "neck02"):
            candidates["neck"].append(i)
        elif name == "head":
            candidates["head"].append(i)
        for side in "LR":
            k = side.lower()
            rules = {
                "arm": (k+"arm", "arm"+k, "bicep"+k),
                "elbow": (k+"forearm", "arm"+k+"forearm", "forearm"+k),
                "hand": (k+"hand", "arm"+k+"hand", "hand"+k),
                "leg_01": (k+("thigh" if compa else "leg"), "leg"+k+"lap", "thigh"+k),
                "leg_02": (k+("leg" if compa else "tibiat"), "leg"+k, "shin"+k),
                "foot_01": (k+"foot", "foot"+k),
            }
            for joint, prefixes in rules.items():
                suffix = "[0-9fpol]*" if not if_rig else ""
                if any(name.startswith(p) and re.fullmatch(suffix, name[len(p):]) for p in prefixes):
                    candidates[side+"_"+joint].append(i)
    anchors = {key: candidates[key][0] for key in MAP if key in candidates}
    check({"root", "head", "neck", "spine_02", "L_arm", "R_arm", "L_hand", "R_hand",
           "L_leg_01", "R_leg_01", "L_leg_02", "R_leg_02", "L_foot_01", "R_foot_01"} <= anchors.keys(),
          "Spine body "+str(sorted(anchors)))
    names = list(MAP)
    assigned = {i:names.index(k) for k, ids in candidates.items() for i in ids}
    remap = []
    for i, p in enumerate(rig.parents):
        remap.append(assigned.get(i, remap[p] if p >= 0 else 0))
    return anchors, np.asarray(remap, dtype=np.uint8)


def _weights(item, remap):
    from rebirth_rig import MAP
    vertices, joints, _, weight = item.vertices
    weights = np.zeros((len(item.uv), len(MAP)))
    if vertices is None:
        weights[:, remap[joints]] = 1.
    else:
        np.add.at(weights, (vertices, remap[joints]), weight)
    top = np.argsort(-weights, axis=1, kind="stable")[:, :4]
    w = np.take_along_axis(weights, top, axis=1)
    check((w.sum(1) > 0).all(), "skin weights")
    return top.astype(np.uint8), w/w.sum(1)[:, None]


def geometry(source, entry):
    """Preserve the visible, deformed triangles and their atlas UVs in draw order."""
    rig = skeleton(source, entry)
    pose = choose_pose(rig)
    actor = entry.name.startswith("fighters/characters/")
    if actor:
        source.record(entry.archive)
        anchors, remap = _links(rig)
    xyz, uv, joint_ids, weights = [], [], [], []
    batches = defaultdict(list)
    n = 0
    for i, item, coords, colour in pose.visible():
        slot = rig.slots[i]
        if actor and (slot[0].lower() == "shadow" or slot[4] != 0 or colour[3] < .05):
            continue
        xyz.append(np.column_stack((coords, np.full(len(coords), len(xyz)))))
        uv.append(item.uv)
        batches[item.page].append(item.faces+n)
        n += len(coords)
        if actor:
            j, w = _weights(item, remap)
            joint_ids.append(j)
            weights.append(w)
    check(0 < n <= 250000, "visible vertices")
    p = np.concatenate(xyz)
    height = np.ptp(p[:, 1])
    check(height > .01, "mesh height")
    center = (pose.world[anchors["root"], 0, 2] if actor else (p[:, 0].max()+p[:, 0].min())*.5)
    origin = np.array([center, p[:, 1].min()])
    scale = 1.65/height
    p[:, :2] = (p[:, :2]-origin)*scale
    p[:, 2] = (p[:, 2]-len(xyz)*.5)*.0004
    parts, images, labels, links = {}, {}, {}, {}
    for page_id, faces in batches.items():
        key = f"atlas_{page_id}"
        r = rig.textures[page_id]
        parts[key] = np.concatenate(faces)
        images[key+"_c"] = straight_alpha(page(source, r))
        labels[key] = Path(rig.materials[page_id].name).stem
        links[key] = [dict(game=20, path=r.name, archive=r.archive, index=r.index, role="colour",
                           original=rig.materials[page_id].name)]
    out = dict(vertices=p, uv=np.concatenate(uv), normals=np.tile((0., 0., 1.), (n, 1)),
               parts=parts, partLabels=labels, sourceMaps=links)
    if actor:
        out.update(spine=rig, anchors=anchors, pose=pose.world, origin=origin, unit=scale,
                   weights=np.concatenate(weights), joints=np.concatenate(joint_ids))
    return out, images


def preview(source, entry):
    from rebirth_preview import scene
    if entry.kind == "Mesh":
        from UnityPy.helpers.MeshHelper import MeshHandler
        from donor_model import single
        h = MeshHandler(source.obj(entry.archive, entry.path_id).read())
        h.process()
        p = np.asarray(h.m_Vertices)[:, :3]
        uv = np.asarray(h.m_UV0)[:, :2] if h.m_UV0 else np.zeros((len(p), 2))
        return single(dict(vertices=p, uv=uv, parts={str(i):np.asarray(v).reshape(-1, 3)
                      for i, v in enumerate(h.get_triangles())}), {})
    return scene(*geometry(source, entry))


def bind(view, target, form):
    from rebirth_rig import MAP, convert
    names = list(MAP)
    anchors = view["anchors"]
    reflection = np.diag([-1., 1., 1., 1.])
    reference = ["Character1_"+MAP[k] for k in names]
    rest, parents = [], []
    for i, name in enumerate(names):
        parent, world = target[reference[i]]
        parent_id = reference.index(parent) if parent in reference else -1
        check(-1 <= parent_id < i, "target hierarchy")
        parents.append(parent_id)
        mat = reflection @ world @ reflection
        if name in anchors:
            xy = view["pose"][anchors[name], :2, 2]
            mat[:3, 3] = [*((xy-view["origin"])*view["unit"]), 0.]
        else:
            mat[:3, 3] = rest[parent_id][:3, 3]
        rest.append(mat)
    mesh = dict(view, bones=names, parents=parents, rest=np.asarray(rest))
    spec, data, info = convert(mesh, target, own_rest=True)
    info.update(sourceToTarget={view["spine"].bones[v]:MAP[k] for k,v in anchors.items()},
                sourceType="Spine 2D", sourceBones=len(view["spine"].bones))
    form["scale"] = 1.
    return spec, data, info


def _body_clip(key, duration):
    # The standard SvS rig represents body motion. Face, slot-only and pose
    # clips remain available in full in the dedicated Spine player.
    return (.04 < duration <= 60 and len(key) <= 160 and not
            re.match(r"^(?:Blink|Eyes?|Eyebrows?|Brows?|Lips?|Mouth|Option\d|Expression|Head_|"
                     r"CS_LightOrb_|Dash-(?:in|out)_loop$|FX_|Break_attack_FX_3$)", key, re.I))


def choices(source, rows):
    for row in rows:
        clips = {}
        for slot, path in row["forms"].items():
            arc = SKIN+Path(path).parent.name+".default"
            entry, = [r for r in source.table(arc).values() if r.name == path]
            rig = Reader(script(source.obj(arc, entry.path_id))).setup().scan()
            clips[slot] = [name for name, (_, duration) in rig.clips.items() if _body_clip(name, duration)]
        row["clips"] = clips
    return rows


def build_motion(source, form, view, target, selection):
    """Project the 2D world angles onto the standard avatar's joints and socket hierarchy."""
    from rebirth_rig import MAP
    from donor_motion import quat, validate
    rig = view["spine"]
    check(selection in rig.clips and _body_clip(selection, rig.clips[selection][1]), "body clip")
    clip = rig.selected(selection)
    anchors = view["anchors"]
    n = max(2, round(clip.duration*30))
    dt = clip.duration/n
    bases = [target["Character1_"+MAP[k]][1][:3, :3] for k in anchors]
    joints = list(anchors.values())
    start = view["pose"][joints]
    samples = np.stack([Pose(rig, clip, i*dt).world[joints] for i in range(n)])
    angles = np.arctan2(start[:, 1, 0], start[:, 0, 0])-np.arctan2(samples[:, :, 1, 0], samples[:, :, 0, 0])
    rot = np.zeros((n, len(anchors), 3, 3))
    rot[..., 0, 0] = rot[..., 1, 1] = np.cos(angles)
    rot[..., 1, 0] = np.sin(angles)
    rot[..., 0, 1] = -rot[..., 1, 0]
    rot[..., 2, 2] = 1.
    q = quat((rot @ np.asarray(bases)).reshape(-1, 3, 3)).reshape(n, len(joints), 4)
    root = samples[:, list(anchors).index("root"), :2, 2]
    travel = np.zeros((n, 3), dtype="<f4")
    travel[:, :2] = (root-root[0])*(-view["unit"], view["unit"])
    header = pack("<4sHHf", b"SVM4", len(joints), n, dt)
    header += b"".join(pack("<64s", ("Character1_"+MAP[k]).encode()) for k in anchors)
    result = header+np.rint(q*32767).astype("<i2").tobytes()+travel.tobytes()+b"\0"
    validate(result)
    return result

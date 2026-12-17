"""Two-phase conversion of one Blender armature into a Studio hero form."""
import hashlib
import json
import tempfile
from pathlib import Path
import numpy as np
from blender_bridge import blender, png
from editor_text import tr
from hero_assets import inspect_bundle, import_bundle
from rebirth_rig import layout, resolved_bones, prototype, convert, MAP, OPTIONAL
from studio_bundle import compile_form
from catalog import game_assets


def encoded(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def axis(key):
    if key not in ("+X", "-X", "+Y", "-Y", "+Z", "-Z"):
        raise ValueError("Axis")
    return np.eye(3)["XYZ".index(key[1])] * (1 if key[0] == "+" else -1)


def skeleton(mesh, errors):
    data = layout(mesh)
    mesh.setdefault("boneMap", dict(version=1, signature=data["signature"], changes={}))
    saved = mesh["boneMap"]
    if (not isinstance(saved, dict) or saved.get("version") != 1 or saved.get("signature") != data["signature"]
            or not isinstance(saved.get("changes"), dict)
            or any(not isinstance(value, str) for value in saved["changes"].values())):
        errors.append(tr("Откройте и пересохраните карту костей.", "Reopen and save the bone map."))
        return data
    try:
        names = resolved_bones(mesh)
    except ValueError as exc:
        changes = mesh["boneMap"].get("changes", {})
        targets = [changes.get(str(r["index"]), r["auto"]) for r in data["rows"]]
        missing = sorted(set(data["required"]) - set(targets))
        dup = sorted({n for n in targets if n and targets.count(n) > 1})
        if missing:
            errors.append(tr("Назначьте кости", "Assign bones") + " · " + ", ".join(MAP[n] for n in missing))
        if dup:
            errors.append(tr("Повторное назначение", "Duplicate assignment") + " · " + ", ".join(dup))
        if not (missing or dup):
            errors.append(str(exc))
        return data
    required = set(MAP) - OPTIONAL
    # Extra helper bones are allowed, but a hand cannot be driven by the other arm.
    chains = [["root", "spine_02", "neck", "head"]]
    for side in ("L_", "R_"):
        chains += [["spine_02", side+"arm", side+"elbow", side+"hand"],
                   ["root", side+"leg_01", side+"leg_02", side+"foot_01"]]
    for chain in chains:
        for parent, key in zip(chain, chain[1:]):
            i = mesh["parents"][names.index(key)]
            while i >= 0 and names[i] not in required:
                i = mesh["parents"][i]
            if i < 0 or names[i] != parent:
                errors.append(tr("Проверьте иерархию", "Check hierarchy") + " · " + MAP[parent] + " → " + MAP[key])
    pos = lambda k: mesh["rest"][names.index(k), :3, 3]
    if pos("head")[1] <= pos("root")[1] or pos("L_hand")[0] <= pos("R_hand")[0]:
        errors.append(tr("Проверьте оси и стороны рук.", "Check axes and left/right hands."))
    if len(names) + 2 + len(set(MAP)-set(names)) > 512:
        errors.append(tr("Вместе с узлами SvS превышен предел в 512 костей.", "Over 512 bones including SvS drivers."))
    return data


def prepare(folder, source, options):
    front, up = axis(options["front"]), axis(options["up"])
    if front @ up:
        raise ValueError(tr("Оси должны различаться.", "Use different axes."))
    basis = np.stack((np.cross(up, front), up, front))
    scale = options["scale"]
    if type(scale) not in (int, float) or not .0001 <= scale <= 10000:
        raise ValueError(tr("Масштаб от 0,0001 до 10000.", "Scale must be 0.0001–10000."))
    meta = blender(source, "hero", folder)
    scale *= meta["unit"]
    v = np.fromfile(folder / "hero.vtx", "<f4").reshape(-1, 16)
    faces = np.fromfile(folder / "hero.idx", "<i4").reshape(-1, 4)
    if not np.isfinite(v).all():
        raise ValueError("NaN / Infinity")
    pos = (v[:, :3] @ basis.T) * scale
    raw = np.array(meta["rest"])
    # Discard armature object scale after baking it into the pivots and geometry.
    u, s, t = np.linalg.svd(basis @ raw[:, :3, :3])
    if s.min() <= 1e-10 or np.linalg.det(u @ t).min() < 0:
        raise ValueError(tr("Примените масштаб скелета в Blender.", "Apply armature scale in Blender."))
    rest = np.tile(np.eye(4), (len(raw), 1, 1))
    rest[:, :3, :3] = u @ t
    rest[:, :3, 3] = raw[:, :3, 3] @ basis.T * scale
    offset = np.array([rest[0, 0, 3], pos[:, 1].min(), rest[0, 2, 3]])
    pos -= offset
    rest[:, :3, 3] -= offset
    errors = []
    height = float(pos[:, 1].max())
    if not .05 <= height <= 25:
        errors.append(tr("Проверьте рост модели в метрах.", "Check model height in metres."))
    if meta["unweighted"]:
        errors.append(tr("Вершины без веса", "Unweighted vertices") + " · " + " / ".join(meta["problems"][:8]))
    if (np.linalg.norm(v[:, 3:6], axis=1) < .5).any():
        errors.append(tr("Исправьте нулевые нормали.", "Fix zero normals."))
    mesh = dict(bones=meta["names"], parents=meta["parents"], rest=rest, vertices=pos,
                normals=v[:, 3:6] @ basis.T, uv=v[:, 6:8].copy(),
                joints=v[:, 8:12].astype("u1" if len(raw) <= 256 else "<u2"),
                weights=v[:, 12:], parts={})
    mesh["uv"][:, 1] = 1 - mesh["uv"][:, 1]
    if options.get("boneMap") is not None:
        mesh["boneMap"] = options["boneMap"]
    layout_data = skeleton(mesh, errors)
    images = {}
    for i, mat in enumerate(meta["materials"]):
        label = "m" + str(i)
        mesh["parts"][label] = faces[faces[:, 0] == i, 1:]
        images[label] = png(None, mat["color"]) if "color" in mat else (folder / (label + ".png")).read_bytes()
    report = dict(skeleton=layout_data, errors=errors, height=height, factor=scale,
                  vertices=len(pos), triangles=len(faces), **{k:meta[k] for k in
                  ("armature", "materials", "parts", "unweighted", "normalized", "peak", "reduced")})
    return report, mesh, images


def command(game, store, request):
    options = request["blender"]
    hero = options["prototype"]
    if type(hero) != int or not 1 <= hero <= 8 or options["form"] not in ("normal", "hdd", "next"):
        raise ValueError("Prototype / form")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        report, mesh, images = prepare(folder, Path(request["path"]), options)
        if report["errors"]:
            if options.get("confirm"):
                raise ValueError(" · ".join(report["errors"]))
            return report
        with game_assets(game) as assets:
            target, _ = prototype(assets, options["form"] != "normal", hero)
        spec, geometry, rig = convert(mesh, target, own_rest=True)
        spec["jointBytes"] = mesh["joints"].itemsize
        digest = hashlib.sha256(encoded(spec))
        digest.update(geometry)
        for label, blob in images.items():
            digest.update(hashlib.sha256(blob).digest())
        key = spec["key"] = "bl_" + digest.hexdigest()[:32]
        (folder / (key + ".bin")).write_bytes(geometry)
        for label, blob in images.items():
            (folder / (key + "-" + label + ".png")).write_bytes(blob)
        report["quality"] = compile_form(folder, spec)
        path = folder / "Output" / (key + ".bundle")
        _, info = inspect_bundle(path.read_bytes())
        report["drivers"] = len(rig["prototypeOnly"])
        report["token"] = hashlib.sha256(encoded([info["sha"], report, hero, options["form"],
                                                 options["front"], options["up"], mesh["boneMap"]])).hexdigest()
        if options.get("confirm"):
            if options["confirm"] != report["token"]:
                raise ValueError(tr("Модель изменилась. Повторите проверку.", "Model changed. Check again."))
            report["bundle"] = import_bundle(store, dict(path=path))
        return report

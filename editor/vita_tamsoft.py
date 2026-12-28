"""Only admit verified layouts. A shared file extension does not establish a Tamsoft version."""
from pathlib import PurePosixPath
from action_u import require
from tamsoft_tables import cat, cat_labels, cat_rows, table
from tamsoft_assets import mesh


def clip(raw):
    from donor_legacy_motion import Clip
    result = Clip(raw)
    require(0 < result.last and result.count*(result.last+1) <= 460800 and
            0 < result.tracks[:,:,1].astype("int64").sum() <= 460800, "TMO limits")
    result.graph_only = ""
    if not result.camera and len(set(result.ids)) != result.count:
        result.graph_only = "duplicate"
    for j in range(result.count):
        for _, times, _, _ in result.curves(j):
            # Keep raw keys for inspection but never extend or play a
            # mismatched timeline on a character automatically.
            require(times[-1] <= result.last+8, "TMO key time")
            if times[-1] > result.last:
                result.graph_only = "tail"
    return result


def inspect(row, raw):
    ext = PurePosixPath(row.name).suffix.lower()
    if ext in (".fnm", ".ifo"):
        lines = table(raw, ext)
        row.details.update(Rows=str(len(lines)), Layout=ext[1:].upper())
        row.status = "table"
    elif raw.startswith(b"tmd0"):
        view = mesh(raw)
        row.ids = tuple(view["ids"])
        row.slots = tuple(view["parts"])
        row.details.update(Bones=str(len(row.ids)), Vertices=str(len(view["vertices"])),
                           Materials=str(len(view["parts"])), Layout=view["layout"])
        if view.get("geometryOnly"):
            row.details["Geometry only"] = "1"
        if view.get("reduced"):
            row.details["Reduced weights"] = str(view["reduced"])
        row.status = "model"
    elif raw.startswith((b"tmo0", b"tmo1")):
        from tamsoft_assets import unkeyed
        summary = unkeyed(raw)
        if summary:
            row.details.update(summary)
            row.status = "table"
            return
        anim = clip(raw)
        if anim.graph_only:
            row.details["Graph only"] = anim.graph_only
        if anim.camera:
            row.details["Camera"] = "1"
        row.ids = tuple(anim.ids)
        row.details.update(Tracks=str(anim.count), Frames=str(anim.last+1), Layout=raw[:4].decode().upper())
        row.status = "motion"


def link(assets):
    models = {}
    local = {}
    for i, row in enumerate(assets):
        if row.status == "model" and row.ids:
            key = frozenset(row.ids)
            models.setdefault(key, []).append(i)
            local.setdefault((row.archive, key), []).append(i)
    for row in assets:
        if row.status == "motion" and "Camera" not in row.details and "Graph only" not in row.details:
            key = frozenset(row.ids)
            options = local.get((row.archive, key), models.get(key, ()))
            if len(options) == 1:
                row.details["Rig"] = str(options[0])
            else:
                row.details["Matches"] = str(len(options))


def model(source, archive, name, index):
    import numpy as np
    from donor_model import single
    from donor_legacy_rig import _skin
    from import_motion import packed
    row = source.selected(archive, name, index)
    anim = None
    if row.status == "motion" and "Rig" in row.details:
        anim = clip(source.payload(row))
        row = source.assets[int(row.details["Rig"])]
    require(row.status == "model", "TMD0 match")
    view = mesh(source.payload(row))
    from vita_bindings import textures
    result = single(view, textures(source, row))
    if anim is not None:
        ids = view["ids"]
        require(set(ids) == set(anim.ids), "TMO joint mismatch")
        bind = view["rest"]
        lookup = {i:anim.ids.index(code) for i,code in enumerate(ids)}
        identity = np.broadcast_to(np.eye(4), (anim.last+1, 4, 4))
        skin = _skin((bind,np.linalg.inv(bind),view["parents"]),anim,lookup,identity,1.0 if view["layout"] == "TMD2" else .01)
        matrices = np.stack(skin,axis=1)[:,:,:3,:]
        require(np.isfinite(matrices).all() and abs(matrices).max()<1e9, "TMO matrices")
        imported = dict(frames=anim.last+1, step=1/60, bones=len(skin), influences=4,
                        points=result["meshes"][0]["positions"], joints=packed(view["joints"]),
                        weights=packed(view["weights"]), matrices=packed(matrices))
        result["animation"] = dict(controller=name, floorY=float(view["vertices"][:,1].min()), imported=imported)
    return result


def describe(source, archive, name, index, member=None):
    from donor_legacy_motion import _curves
    row = source.selected(archive, name, index)
    require(row.status == "motion" and member in (None, "", name), "TMO selection")
    animation = clip(source.payload(row))
    channels = list(_curves(animation))
    require(channels and sum(len(r["values"])+len(r["keys"])+256 for r in channels)<=30<<20, "TMO channels")
    rig = row.details.get("Rig")
    return dict(members=[name], member=name, tracks=animation.count, frames=animation.last+1,
                step=1/60, seconds=(animation.last+1)/60, channels=channels,
                skeleton=source.assets[int(rig)].name if rig else "", model=name if rig else None)


def data_rows(source, archive, name, index):
    from donor_structured import fields, record
    row = source.selected(archive, name, index)
    if row.status == "table" and row.details.get("Keys") == "0":
        from tamsoft_assets import unkeyed
        summary = unkeyed(source.payload(row))
        require(summary, "TMO metadata")
        yield record(0, summary["Layout"], 0, name, fields(summary))
    elif row.status == "table":
        yield from table(source.payload(row), PurePosixPath(name).suffix.lower(),
                         (entry.name for entry in source.assets if not entry.dlc))
    elif row.status == "sfo" and row.dlc and "IFO rows" in row.details:
        yield from table(source.companion(row), ".ifo")
    elif row.status == "model":
        view = mesh(source.payload(row))
        import numpy as np
        if not view["ids"]:
            for i, (slot, faces) in enumerate(view["parts"].items()):
                yield record(i, "Material", 0, str(slot), fields(dict(triangles=len(faces))))
            return
        vertex_counts = np.bincount(view["joints"][view["weights"]>0], minlength=len(view["ids"]))
        from vita_bindings import skeleton
        targets, _ = skeleton(view["ids"])
        for i,code in enumerate(view["ids"]):
            yield record(i, "Bone", 0, f"0x{code:08X}", fields(dict(svsTarget=targets.get(code, ""), parent=view["parents"][i],
                         bind=view["rest"][i].tolist(), influences=int(vertex_counts[i]))))
    elif row.status == "cat":
        yield from cat_rows(source, row, source.payload(row))
    else:
        raise ValueError("Vita table identity")

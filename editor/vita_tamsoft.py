"""Only admit verified layouts. A shared file extension does not establish a Tamsoft version."""
import io
from pathlib import PurePosixPath
from types import SimpleNamespace
from action_u import directory, require, words


def cat(raw):
    from itertools import islice
    # The extended directory reader also checks the 32/256 alignment tags.
    # An empty placeholder does not represent a browsable archive.
    entries = list(islice(directory(io.BytesIO(raw), len(raw), ninja=True), 50001))
    require(0 < len(entries) <= 50000, "CAT size")
    # Child paths use tag#slot, so a repeated section kind would alias
    # distinct members in the browser and in a comparison report.
    require(len({(kind, slot) for kind, slot, _, _ in entries}) == len(entries), "CAT duplicate slot")
    return entries


def table(raw, ext):
    from donor_action_data import filenames, dlc_info
    if ext == ".fnm":
        # Validate all group spans before materializing any rows. An empty
        # group is valid, an entirely empty table cannot be displayed.
        require(len(raw) <= 12 << 20, "FNM size")
        groups, version, width, slot = words(raw, 0, 4)
        require(0 < groups <= 64 and (version, width, slot) == (0, 32, 64), "FNM layout")
        end = 16
        for _ in range(groups):
            count, = words(raw, end + width)
            end += width + 4 + count * (4 * width + 3 * slot + 4)
            require(end <= len(raw), "FNM group bounds")
        require(end == len(raw), "FNM trailing data")
        rows = list(filenames(raw, SimpleNamespace(_structured_paths={})))
    else:
        require(ext == ".ifo" and len(raw) <= 2 << 20, "IFO size")
        # dlc_info repeats the full ID list in each description. Limit
        # expansion even for a small table with two large counts.
        ids, _, descriptions, _ = words(raw, 0, 4)
        require(ids * descriptions <= 65536, "IFO expanded ID count")
        rows = list(dlc_info(raw))
    require(0 < len(rows) <= 50000, "table count")
    return rows


def mesh(raw):
    from action_u_mesh import decode
    import numpy as np
    # Guard the allocations and repeated draw work in the existing PC-layout reader.
    require(raw[:8] == b"tmd0\0\0\xe7\x08", "TMD0 variant")
    commands = words(raw, 52)[0]
    idx, draws, _, faces, vertices = words(raw, 80, 5)
    require(0 < commands <= 65536 and 0 < draws <= 4096 and 0 < faces <= 600000
            and 0 < vertices <= 300000 and idx + draws*8 <= len(raw), "TMD0 limits")
    require(sum(words(raw, idx + i*8)[0] & 65535 for i in range(draws)) == faces, "TMD0 ranges")
    try:
        view = decode(raw)
    except np.linalg.LinAlgError as error:
        raise ValueError("TMD0 bind") from error
    require(len(set(view["ids"])) == len(view["ids"]) and np.isfinite(view["rest"]).all()
            and np.abs(view["vertices"]).max() < 1e6 and len(view["parts"]) <= 256, "TMD0 skeleton")
    return view


def clip(raw):
    from donor_legacy_motion import Clip
    result = Clip(raw)
    require(not result.camera and len(set(result.ids)) == result.count and
            0 < result.last and result.count*(result.last+1) <= 460800 and
            0 < result.tracks[:,:,1].astype("int64").sum() <= 250000, "TMO limits")
    for j in range(result.count):
        for _, times, _, _ in result.curves(j):
            require(times[-1] <= result.last, "TMO key time")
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
                           Materials=str(len(view["parts"])), Layout="TMD0")
        row.status = "model"
    elif raw.startswith((b"tmo0", b"tmo1")):
        anim = clip(raw)
        row.ids = tuple(anim.ids)
        row.details.update(Tracks=str(anim.count), Frames=str(anim.last+1), Layout=raw[:4].decode().upper())
        row.status = "motion"


def link(assets):
    models = {}
    local = {}
    for i, row in enumerate(assets):
        if row.status == "model":
            key = frozenset(row.ids)
            models.setdefault(key, []).append(i)
            local.setdefault((row.archive, key), []).append(i)
    for row in assets:
        if row.status == "motion":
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
        skin = _skin((bind,np.linalg.inv(bind),view["parents"]),anim,lookup,identity,.01)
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
    if row.status == "table":
        yield from table(source.payload(row), PurePosixPath(name).suffix.lower())
    elif row.status == "sfo" and row.dlc and "IFO rows" in row.details:
        yield from table(source.companion(row), ".ifo")
    elif row.status == "model":
        view = mesh(source.payload(row))
        import numpy as np
        vertex_counts = np.bincount(view["joints"][view["weights"]>0], minlength=len(view["ids"]))
        from vita_bindings import skeleton
        targets, _ = skeleton(view["ids"])
        for i,code in enumerate(view["ids"]):
            yield record(i, "Bone", 0, f"0x{code:08X}", fields(dict(svsTarget=targets.get(code, ""), parent=view["parents"][i],
                         bind=view["rest"][i].tolist(), influences=int(vertex_counts[i]))))
    elif row.status == "cat":
        for tag, slot, offset, length in cat(source.payload(row)):
            yield record(f"{tag}/{slot}", "CAT", offset, f"{tag} · #{slot}", fields(dict(size=length, offset=offset)))
    else:
        raise ValueError("Vita table identity")

"""Suggest bindings for verified Tamsoft PC layouts only. No SvS export is implied."""
from collections import defaultdict
from pathlib import PurePosixPath as Path


def skeleton(ids, targets=None):
    """Match stable joint IDs to Studio's SvS names; never guess by array position."""
    from action_u_mesh import joint_labels
    from rebirth_rig import MAP, OPTIONAL
    from collections import Counter
    labels = joint_labels()
    counts = Counter(ids)
    allowed = Counter(targets) if targets is not None else None
    mapped = {}
    for value in ids:
        name = labels.get(value)
        target = "Character1_" + MAP[name] if name in MAP else None
        if target and counts[value] == 1 and (allowed is None or allowed[target] == 1):
            mapped[value] = target
    required = {"Character1_" + target for name, target in MAP.items() if name not in OPTIONAL}
    return mapped, sorted(required - set(mapped.values()))


def prepare(assets):
    images = defaultdict(list)
    for i, row in enumerate(assets):
        if row.status == "image" and row.details.get("layers", "1") == "1":
            path = Path(row.name.lower())
            images[row.archive, path.parent, path.stem].append(i)
    for row in assets:
        if row.status != "model":
            continue
        path = Path(row.name.lower())
        slots = row.slots
        row.bindings = {}
        ambiguous = []
        for slot in slots:
            stems = [f"{path.stem}.slot{slot}"]
            if len(slots) == 1:
                stems.extend([path.stem + "_c", path.stem])
            for stem in stems:
                choices = images.get((row.archive, path.parent, stem), ())
                if len(choices) == 1:
                    row.bindings[slot] = choices[0]
                    break
                if choices:
                    ambiguous.append(slot)
                    break
        matches, missing = skeleton(row.ids)
        row.details["SvS matches"] = f"{len(matches)} / {len(row.ids)}"
        row.details["SvS missing"] = ", ".join(missing)
        row.details["Diffuse"] = f"{len(row.bindings)} / {len(slots)}"
        if row.bindings:
            row.details["Diffuse files"] = "\n".join(f"{k} → {assets[i].name}" for k,i in row.bindings.items())
        if ambiguous:
            row.details["Ambiguous slots"] = ", ".join(map(str, ambiguous))


def textures(source, row):
    from classic_world import png
    from PIL import Image
    result = {}
    budget = 32 << 20
    for slot, i in row.bindings.items():
        tex = source.assets[i]
        try:
            if tex.status != "image" or tex.archive != row.archive:
                continue
            cost = int(tex.details["width"]) * int(tex.details["height"])
            if not 0 < cost <= budget:
                continue
            budget -= cost
            image = source.image(tex.archive, tex.name, i, 0, {}, 0)
            result[slot] = png(image)
        except (ValueError, KeyError, OSError, Image.DecompressionBombError, SyntaxError, NotImplementedError):
            continue
    return result

"""Reproducible, read-only inventory for the cross-game viewer. Game numbers are 1-based."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re


def indexed_rows(source):
    if source.game <= 5:
        for entries in source.entries.values():
            for e in entries:
                yield e.index, e.name, e.archive, e.size, e.offset, e.stored
    else:
        yield from source.index()


def kind(game, name):
    """Match CrossGame.Row.Classify, keeping empty records for a separate count."""
    path = name.split("#")[0].replace("\\", "/").lower()
    ext = path.rsplit(".", 1)[-1]
    if ext in ("tid", "png", "jpg", "bmp", "dds") or game==21 and ext=="tex":
        return "texture"
    if (ext in ("ism2", "tmd2", "tmd0", "mdl")
        or game==21 and ext=="mdlx"
        or game==20 and (ext=="skel" or ext=="json" and path.startswith("effects/"))
        or ext == "pssg" and path.rsplit("/", 1)[-1].startswith("model")
        or ext == "prefab" and "/model/" in path
        or game == 13 and (re.fullmatch(r"wep/([ng]\d\d)/[^/]+/[^/]+/\1wep\d\d_\d\d(?:_[lr])?\.uasset", path)
            or re.fullmatch(r"pl/[ng]\d\d/[^/]+/[^/]+/[ng]\d\d(?:cos|hair|face)\d\d_\d\d(?:_base00|_nreye00)?\.uasset", path))
        or game == 18 and re.search(r"/chara_quality_low_c(?:0[1-8][01]0|3[01]00|550[45]|5516)_assets_all\.bundle$", path)
        or game == 19 and re.search(r"/chara_c\d{4}__qual_(?:low|high)_assets_all\.bundle$", path)
        or game in (8, 9) and path.endswith(".cat/data") and path.startswith(("bg/", "weapon/", "chara/", "cos/"))):
        return "model"
    return "other"


def inventory(source):
    counts = Counter()
    digest = hashlib.sha256()
    samples = []
    for row in indexed_rows(source):
        digest.update((json.dumps(row, ensure_ascii=False, separators=(",", ":"))+"\n").encode())
        index, name, archive, size, *_ = row
        category = kind(source.game, name)
        counts[category] += 1
        if category != "other":
            samples.append([category, archive, index, name, size])
    if not counts:
        raise ValueError("Empty donor index")
    return dict(game=source.game, index_sha256=digest.hexdigest(), total=sum(counts.values()),
                counts=counts, samples=samples)


def preview(source, row):
    from donor_model import ism, other
    category, archive, index, name, size = row
    if category != "model" or source.game not in range(1, 22):
        raise ValueError("Invalid model selection")
    reader = ism if source.game <= 5 or source.game in (15, 16, 17) else other
    return reader(source, archive, name, index)


def preview_metrics(data):
    import base64
    def length(blob):
        return len(base64.b64decode(blob, validate=True))
    vertices = sum(length(m["positions"]) // 12 for m in data["meshes"])
    faces = sum(length(p["indices"]) // 12 for m in data["meshes"] for p in m["parts"])
    if not vertices or not faces:
        raise ValueError("Empty geometry")
    result = dict(vertices=vertices, triangles=faces, missing=data["missingDiffuse"])
    if data.get("skippedTriangles"):
        result["skippedTriangles"] = data["skippedTriangles"]
    return result


def save(path, result):
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False), "utf-8")
    tmp.replace(path)

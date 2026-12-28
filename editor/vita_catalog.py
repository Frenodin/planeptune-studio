"""PCSE00400 catalogue facets, conservative companion links and scan comparisons."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath as Path

COSTUMES = {"NEPPCOS%09d" % n: name for n, name in
            ((1, "Neptune"), (3, "Noire"), (5, "Blanc"), (7, "Vert"))}
FNM = dict(act="actions", adv="story", bg="background", chara="characters",
           common="common", cpk="archives", livefile="concert", menuui="ui",
           script="scripts", sound="audio")
PREVIEWS = {"image", "media", "motion", "model"}


def categories(row):
    if row.dlc:
        yield "dlc"
        if row.archive in COSTUMES:
            yield "outfits"
            yield COSTUMES[row.archive]
        elif row.archive in ("NEPPCOS000000020", "NEPPOBJ000000001"):
            yield "items"
            if row.archive == "NEPPOBJ000000001":
                yield "concert"
                yield "stage"
        return
    name = row.name.lower()
    path = Path(name)
    if name == "sce_sys/param.sfo":
        yield "edition"
    elif name.startswith("sce_sys/"):
        yield "manual" if "/manual/" in name else "interface"
    elif name.startswith("romdata/font/"):
        yield "fonts"
    elif name.startswith("romdata/movie/"):
        yield "movies"
    elif name.startswith("romdata/sound/"):
        yield "audio"
        stem = path.stem
        if stem.startswith("vo_"):
            yield "en" if name.startswith("romdata/sound/en/") else "default"
        elif stem.startswith("se_"):
            yield "effects"
        elif stem in ("bgm", "song"):
            yield stem
        if stem in ("song", "vo_live", "se_live"):
            yield "concert"
            if stem != "song":
                yield "live"
    elif path.suffix == ".fnm":
        yield "tables"
        if path.stem in FNM:
            yield FNM[path.stem]
    elif path.suffix in (".cpk", ".cat"):
        yield "archives"
    elif name.startswith("romdata/") and path.suffix == ".png":
        yield "save"
    if row.status in PREVIEWS:
        yield row.status


def catalogue(assets):
    audio = defaultdict(list)
    for i, row in enumerate(assets):
        row.details["Groups"] = " ".join(dict.fromkeys(categories(row)))
        if row.dlc and row.archive in COSTUMES:
            row.details["Owner"] = COSTUMES[row.archive]
        path = Path(row.name.lower())
        if path.suffix in (".acb", ".awb"):
            audio[(row.archive, path)].append(i)
    for (archive, path), indexes in audio.items():
        ext = ".awb" if path.suffix == ".acb" else ".acb"
        matches = audio.get((archive, path.with_suffix(ext)), ())
        for index in indexes:
            fields = assets[index].details
            if len(matches) == len(indexes) == 1:
                fields["Peer"] = str(matches[0])
                fields["Pair"] = assets[matches[0]].name
            else:
                fields["Pair status"] = "ambiguous" if matches else "absent"


def availability(entry):
    details = entry["details"]
    result = set()
    if entry["status"] in PREVIEWS | {"table", "cat", "cpk", "sfo"}:
        result.add(entry["status"])
    if "Diffuse files" in details:
        result.add("texture")
    if "Rig" in details:
        result.add("playback")
    if "IFO rows" in details:
        result.add("ifo")
    return result


def snapshot(report):
    """No executable content, private root paths, row indexes or embedded assets."""
    if report["title"] != "PCSE00400":
        raise ValueError("Expected a PCSE00400 report")
    entries = []
    for row in report["entries"]:
        fields = row["details"]
        entries.append(dict(archive=row["archive"], name=row["name"], status=row["status"],
                            size=row["size"], details={k: fields[k] for k in
                            ("CPK", "IFO", "IFO rows", "IFO status", "VERSION", "APP_VER",
                             "ExtractSize", "Frames", "Bones", "width", "height", "Diffuse files", "Pair") if k in fields},
                            access=sorted(availability(row)) if "access" not in row else row["access"]))
    return dict(title=report["title"], entries=entries)


def compare(previous, current):
    def keyed(report):
        seen = Counter()
        for row in snapshot(report)["entries"]:
            key = row["archive"], row["name"], row["details"].get("CPK")
            seen[key] += 1
            yield (*key, seen[key]), row
    old = dict(keyed(previous))
    changes = []
    for i, (key, row) in enumerate(keyed(current)):
        before = old.pop(key, None)
        if before == row:
            continue
        gained = sorted(set(row["access"]) - set(before["access"] if before else ()))
        changes.append(dict(index=i, archive=row["archive"], name=row["name"],
                            before=before["status"] if before else None, after=row["status"],
                            gained=gained, change="added" if not before else "changed"))
    for row in old.values():
        changes.append(dict(index=None, archive=row["archive"], name=row["name"],
                            before=row["status"], after=None, gained=[], change="removed"))
    return changes


def remember(source, folder):
    """Update an editor-owned baseline only for an explicit import browser scan."""
    import hashlib
    import json
    import os
    import tempfile
    from pathlib import Path as Local
    target = Local(folder).resolve()
    root = source.root.resolve()
    summary = source.assets[0].details
    if target.is_relative_to(root):
        summary["Scan"] = "unavailable"
        return
    try:
        target.mkdir(exist_ok=True, parents=True)
        filename = hashlib.sha256(os.fsencode(os.path.normcase(str(root)))).hexdigest()+".json"
        file = target / filename
        report = snapshot(source.report())
        summary["Scan"] = "first"
        if file.is_file() and file.stat().st_size <= 96 << 20:
            try:
                changes = compare(json.loads(file.read_text(encoding="utf-8")), report)
            except (ValueError, KeyError, TypeError, RecursionError, AttributeError):
                summary["Scan"] = "reset"
            else:
                summary["Scan"] = "compared"
                removed = []
                for item in changes:
                    if item["index"] is None:
                        removed.append(item["name"])
                        continue
                    fields = source.assets[item["index"]].details
                    fields["Change"] = item["change"]
                    if item["gained"]:
                        fields["Gained"] = ", ".join(item["gained"])
                summary["Removed"] = str(len(removed))
                if removed:
                    summary["Removed files"] = "\n".join(removed[:12])
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", dir=target, delete=False, encoding="utf-8") as f:
                temp = Local(f.name)
                json.dump(report, f, separators=(",", ":"), ensure_ascii=False)
            os.replace(temp, file)
        finally:
            if temp:
                temp.unlink(missing_ok=True)
    except OSError:
        summary["Scan"] = "unavailable"

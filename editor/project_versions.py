"""Immutable named checkpoints of Studio documents and their reachable assets."""
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import uuid

import workspace as ws
from editor_text import tr
from resource_pool import checksum

COMMANDS = ("versions", "save-version", "compare-versions", "restore-version")
TEMPLATE = re.compile(r"Templates/([a-f0-9]{64})\.svstemplate\.json")


def direct(path):
    if path.resolve() != path.absolute():
        raise ValueError(tr("Недопустимая ссылка", "Indirect path") + " · " + str(path))
    return path


def title(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 70 or any(ord(c)<32 for c in value):
        raise ValueError(tr("Введите название от 1 до 70 знаков.", "Enter a name of 1–70 characters."))
    return value.strip()


def require_hash(value):
    if not isinstance(value, str) or not ws.HEX.fullmatch(value):
        raise ValueError("SHA-256")
    return value


def checked(path, digest):
    if not direct(path).is_file() or checksum(path) != digest:
        raise ValueError(tr("Файл отсутствует или повреждён", "Missing or damaged file") + " · " + str(path))
    return path


def retain(source, dest, digest):
    """Only immutable, hash-addressed objects can share storage."""
    checked(source, digest)
    direct(dest)
    if dest.exists():
        checked(dest, digest)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, dest)
    except OSError:
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            candidate = Path(tmp)/"data"
            shutil.copyfile(source, candidate)
            checked(candidate, digest).rename(dest)
    checked(dest, digest)


def referenced(key, data):
    if key.endswith(".svstemplate.json"):
        if data.get("kind") != "hero":
            return
        data = data["data"]
    elif key.lower().endswith(".svslook.json"):
        for part in data["parts"]:
            if part.get("sha"):
                yield "Looks/Assets/" + require_hash(part["sha"]) + ".bundle"
        return
    elif key.lower().endswith(".svsmedia.json"):
        for inner, digest in data["files"].items():
            suffix = PurePosixPath(inner).suffix.lower()
            if suffix not in (".hca", ".usm"):
                raise ValueError(inner)
            yield "Media/Assets/" + require_hash(digest) + suffix
        return
    elif not key.lower().endswith(".svshero.json"):
        return
    from hero_media import ext
    prefix = "Heroes/Assets/"
    for slot, digest in (data.get("media") or {}).items():
        yield prefix + require_hash(digest) + ext(slot)
    forms = [data.get(slot) for slot in ("normalRig", "hddRig", "nextRig")]
    for form in forms + (data.get("extraRigs") or []):
        if form is None:
            continue
        yield prefix + require_hash(form["sha"]) + ".bundle"
        for action in [form] + (form.get("moves") or []):
            if action.get("motion"):
                yield prefix + require_hash(action["motion"]) + ".svsanim"
            fx = action.get("fx") or action.get("attack") or {}
            if "sha" in fx:
                yield prefix + require_hash(fx["sha"]) + ".bundle"


def history(root, digest):
    return direct(root/".history"/require_hash(digest))


def references(root, files):
    assets = {}
    for key, digest in files.items():
        path = checked(history(root, digest), digest)
        if key.lower().endswith((".svshero.json", ".svsmedia.json", ".svstemplate.json", ".svslook.json")):
            data = json.loads(path.read_bytes())
            for name in referenced(key, data):
                if not ws.ASSET.fullmatch(name):
                    raise ValueError(name)
                assets[name] = Path(name).stem
    return assets


def read(root, key):
    raw = direct(root/".versions"/(require_hash(key)+".json")).read_bytes()
    if ws.fingerprint(raw) != key:
        raise ValueError("SHA-256 · " + key)
    entry = json.loads(raw)
    if (entry["format"] != 1 or entry["project"] != root.name or entry["build"] != ws.BUILD
            or not isinstance(entry["time"], str) or len(entry["time"]) < 19
            or not isinstance(entry["files"], dict) or not isinstance(entry["assets"], dict)):
        raise ValueError("Studio version · " + key)
    title(entry["name"])
    seen = set()
    for path, digest in entry["files"].items():
        template = TEMPLATE.fullmatch(path)
        valid = template.group(1) == digest if template else ws.PATTERN.fullmatch(path)
        if not valid or path.lower() in seen:
            raise ValueError(path)
        require_hash(digest)
        seen.add(path.lower())
    for path, digest in entry["assets"].items():
        if not ws.ASSET.fullmatch(path) or digest != Path(path).stem:
            raise ValueError(path)
    return entry


def listing(root):
    entries, invalid = [], []
    for path in direct(root/".versions").glob("*.json"):
        try:
            v = read(root, path.stem)
            entries.append(dict(key=path.stem, name=v["name"], time=v["time"],
                                documents=len(v["files"]), assets=len(v["assets"])))
        except (ValueError, KeyError, TypeError, OSError):
            invalid.append(path.name)
    return sorted(entries, key=lambda x:x["time"], reverse=True), invalid


def capture(root, doc, name):
    from editor import atomic
    from datetime import datetime, timezone
    files = dict(doc["files"])
    for f in direct(root/"Templates").glob("*.svstemplate.json"):
        key = f.relative_to(root).as_posix()
        match = TEMPLATE.fullmatch(key)
        if not match:
            raise ValueError(key)
        digest = match.group(1)
        checked(f, digest)
        if not history(root, digest).exists():
            atomic(history(root, digest), f.read_bytes())
        files[key] = digest
    if not files:
        raise ValueError(tr("Сначала сохраните документы проекта.", "Save project documents first."))
    assets = references(root, files)
    folder = direct(root/".versions")
    for path, digest in assets.items():
        retain(ws.safe(root, path), folder/"objects"/digest, digest)
    # Detect external edits while hashing large media files.
    live = {k:checksum(direct(f)) for k,f in ws.documents(root)}
    for template in direct(root/"Templates").glob("*.svstemplate.json"):
        live[template.relative_to(root).as_posix()] = checksum(direct(template))
    if live != files:
        raise ValueError(tr("Проект изменился. Обновите список.", "Project changed. Refresh the list."))
    entry = dict(format=1, project=root.name, build=ws.BUILD, name=name,
                 time=datetime.now(timezone.utc).isoformat(timespec="microseconds"), files=files, assets=assets)
    raw = json.dumps(entry, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    key = ws.fingerprint(raw)
    atomic(folder/(key+".json"), raw)
    return key


def restore(root, entry, name):
    refs = references(root, entry["files"])
    if refs != entry["assets"]:
        raise ValueError(tr("Ссылки на ресурсы изменены.", "Asset references changed."))
    key = uuid.uuid4().hex
    target = ws.home(root.parent.parent, key)
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".restore-") as tmp:
        stage = Path(tmp)/key
        stage.mkdir()
        files = {}
        for path, digest in entry["files"].items():
            src = history(root, digest)
            # Editable documents must have independent file identities.
            dest = stage/path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            checked(dest, digest)
            if not TEMPLATE.fullmatch(path):
                retain(src, history(stage, digest), digest)
                files[path] = digest
        for path, digest in refs.items():
            retain(root/".versions"/"objects"/digest, ws.safe(stage, path), digest)
        if {k:checksum(f) for k,f in ws.documents(stage)} != files:
            raise ValueError("Studio documents")
        stamp = ws.now()
        ws.save(stage/ws.FILE, dict(format=1, build=ws.BUILD, id=key, name=name, created=stamp,
                updated=stamp, files=files, history=[], cursor=0))
        ws.contents(stage)
        stage.rename(target)
    return dict(key=key, name=name)


MISSING = object()


def display(value):
    if value is MISSING:
        return "—"
    if isinstance(value, (list, dict)):
        return ("[{}]" if isinstance(value,list) else "{{{}}}").format(len(value))
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 120 else text[:100]+"… · "+ws.fingerprint(text.encode())[:10]


def changes(left, right, path=""):
    if type(left) is type(right) and isinstance(left, dict):
        for k in sorted(left.keys() | right.keys()):
            yield from changes(left.get(k,MISSING), right.get(k,MISSING), path+"/"+k)
    elif type(left) is type(right) and isinstance(left, list):
        for i in range(max(len(left),len(right))):
            yield from changes(left[i] if i<len(left) else MISSING, right[i] if i<len(right) else MISSING, path+f"[{i}]")
    elif type(left) is not type(right) or left != right:
        yield "    "+(path or "/")+"    "+display(left)+" → "+display(right)


def compare(root, a, b):
    left, right = a["files"] | a["assets"], b["files"] | b["assets"]
    rows = []
    for path in sorted(left.keys() | right.keys()):
        old, new = left.get(path), right.get(path)
        if old == new:
            continue
        mark = "+" if not old else "−" if not new else "Δ"
        lines = [mark + "  " + path]
        if old and new:
            lines.append("    SHA-256   "+old[:12]+" → "+new[:12])
            if path.lower().endswith(".json"):
                try:
                    values = [json.loads(checked(history(root,h),h).read_bytes()) for h in (old,new)]
                    for i, line in enumerate(changes(*values)):
                        if i >= 200:
                            lines.append(tr("    Показаны первые 200 полей.", "    Showing the first 200 fields."))
                            break
                        lines.append(line)
                except (json.JSONDecodeError,UnicodeDecodeError):
                    lines.append(tr("    Сравнение по байтам.", "    Compared by file hash."))
        rows.append("\n".join(lines))
    return rows


def run(root, doc, request, choices):
    cmd = request["cmd"]
    entries, invalid = listing(root)
    result = {}
    if cmd == "save-version":
        name = title(request.get("versionName"))
        if any(v["name"].casefold()==name.casefold() for v in entries):
            raise ValueError(tr("Название версии занято.", "Version name already in use."))
        result["savedVersion"] = capture(root, doc, name)
        entries, invalid = listing(root)
    elif cmd in ("restore-version","compare-versions"):
        a = read(root, request.get("versionA"))
        if cmd == "restore-version":
            name = title(request.get("copyName"))
            if any(p["name"].casefold()==name.casefold() for p in choices):
                raise ValueError(tr("Такой проект уже есть.", "Project name already exists."))
            result["restoredProject"] = restore(root, a, name)
            choices.append(result["restoredProject"])
        else:
            b = read(root, request.get("versionB"))
            result["differences"] = compare(root,a,b)
    return dict(result, namedVersions=entries, invalidVersions=invalid)

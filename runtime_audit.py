"""Validate the embedded interpreter independently of the ZIP's own file index."""
import base64
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath

PREFIX = "EditorRuntime/"
SITE = PREFIX + "Lib/site-packages/"
MARKER = PREFIX + ".planeptune-runtime"
# Independently prepared with gui/prepare_runtime.py and gui/package_runtime.py.
REFERENCE = "1565a9e646ad579a9b36cf0dbe2f92270070b0f82a65e3a31b0c254d21118bd8"
ORIGINS = "d8709492efe392528d1f2c0aee208bc9a68e063badcd013f1cc587b6faaee413"
# All native wheels in the tested portable build, including vendor packages.
NATIVE_REFERENCE = "562af7dd683f9eaf5989cf77ab3bb85e4d9a0b8419d76ff328844426666be517"
SKIP = (".ipdb", ".iobj", ".lib")
RECORDS = Path(__file__).with_name("release_records.json")


def compare(sums, read, issues):
    data = read(MARKER)
    lines = data.decode("utf8").splitlines()
    if lines[:1] == ["1"]:
        issues.append("LEGACY_PYTHON_REFERENCE")
        return {"source": "legacy"}
    if len(lines) != 4 or lines[0] != "2":
        raise ValueError("Invalid interpreter file list")
    files = json.loads(lines[3])
    expected = {PREFIX+k:v for k,v in files.items() if PurePosixPath(k).suffix.lower() not in SKIP}
    for path, digest in expected.items():
        if sums.get(path) != digest:
            raise ValueError("Interpreter differs from file list: "+path)
    for path in sums:
        if path.startswith(PREFIX) and path not in expected and path != MARKER and not path.startswith((SITE, PREFIX+"Media/")):
            raise ValueError("Unexpected interpreter file: "+path)
    pinned = hashlib.sha256(data).hexdigest() == REFERENCE
    if not pinned:
        issues.append("UNVERIFIED_PYTHON_REFERENCE")
    docs = PREFIX+"StudioNotices/"
    if docs+"sources.json" not in sums:
        if pinned:
            raise ValueError("Missing interpreter references")
        return {"source":"local","verified_files":len(expected)}
    if sums[docs+"sources.json"] != ORIGINS:
        raise ValueError("Interpreter sources changed")
    source = json.loads(read(docs+"sources.json"))
    for name,value in source["notices"].items():
        if sums.get(docs+name) != value:
            raise ValueError("Missing or altered "+name)
    return dict(source="pinned" if pinned else "local",verified_files=len(expected),
                omitted=len(files)-len(expected),references=source)


def _record_entries(dist, raw):
    """Reconstruct what the portable packer should include from an approved RECORD."""
    entries = {}
    seen = set()
    for path, checksum, _ in csv.reader(io.StringIO(raw.decode("utf8"), newline="")):
        # These two pip entry points install outside the runtime.
        if (dist, path) in {("archspec-0.2.8.dist-info", "../../bin/archspec.exe"),
                             ("unitypy-1.25.4.dist-info", "../../bin/UnityPy.exe")}:
            continue
        parts = path.split("/")
        if {"", ".", ".."}.intersection(parts) or "\\" in path or ":" in path or path.casefold() in seen:
            raise ValueError("Invalid wheel record path: " + path)
        seen.add(path.casefold())
        if path == dist+"/RECORD":
            # Only NumPy is installed from its original wheel in the base runtime.
            if dist.startswith("numpy-"):
                entries[path] = hashlib.sha256(raw).hexdigest()
            continue
        if ("__pycache__" in parts or parts[0]=="bin" or parts[-1]=="direct_url.json"
                or path.lower().endswith(SKIP)
                or (dist.startswith("numpy-") and {"test","tests"}.intersection(parts))):
            continue
        if not checksum.startswith("sha256=") or len(checksum)!=50:
            raise ValueError("Missing SHA-256 in wheel record: " + path)
        entries[path] = base64.b64decode(checksum[7:]+"=", altchars=b"-_", validate=True).hex()
    if dist+"/METADATA" not in entries or (dist+"/RECORD").casefold() not in seen:
        raise ValueError("Incomplete wheel record: "+dist)
    return entries


def check_distributions(sums, read, sources, issues, transforms):
    """Compare every site-packages file to independently fixed RECORD hashes.

    transforms contains (original hash, verified output hash) pairs for the
    two explicitly rebuilt UnityPy files. No other file may diverge.
    """
    pins = json.loads(RECORDS.read_bytes())
    actual = {k[len(SITE):]:v for k,v in sums.items() if k.startswith(SITE)}
    packages, expected, owners = {}, {}, {}
    for dist,pin in sorted(pins.items()):
        record = dist+"/RECORD"
        # Never use an embedded manifest as authority without the external pin.
        raw = None
        if dist.startswith("numpy-") and record in actual:
            raw = read(SITE+record)
        else:
            for folder in sources:
                file = folder/record
                if file.is_file():
                    candidate = file.read_bytes()
                    if hashlib.sha256(candidate).hexdigest()==pin:
                        raw = candidate
                        break
        if raw is None or hashlib.sha256(raw).hexdigest()!=pin:
            issues.append("PYTHON_WHEEL_REFERENCE "+dist)
            packages[dist] = dict(record=pin, verified=False)
            continue
        entries = _record_entries(dist,raw)
        converted = []
        for path, digest in entries.items():
            if path in transforms:
                original, result = transforms[path]
                if digest!=original:
                    raise ValueError("Unexpected pre-transform content: "+path)
                digest = result
                converted.append(path)
            if path.casefold() in owners:
                raise ValueError("Ambiguous dependency: "+path)
            owners[path.casefold()] = dist
            expected[path] = digest
        count = sum(actual.get(k)==expected[k] for k in entries)
        packages[dist] = dict(record=pin, verified=True, files=len(entries),
                              matches=count, transformed=sorted(converted))
    missing = sorted(expected.keys()-actual.keys())
    added = sorted(actual.keys()-expected.keys())
    changed = sorted(k for k in actual.keys() & expected.keys() if actual[k]!=expected[k])
    if missing or added or changed or not transforms.keys()<=expected.keys():
        issues.append("PYTHON_WHEEL_DIFFERENCE")
    return dict(records=packages, actual=len(actual), matches=len(expected)-len(missing)-len(changed),
                missing=missing, added=added, changed=changed)


def check_binaries(sums, sources, issues):
    native = {n[len(SITE):]:v for n,v in sums.items()
              if n.startswith(SITE) and n.lower().endswith((".dll",".exe",".pyd"))}
    manifest = json.dumps(native, sort_keys=True, separators=(",",":")).encode()
    if hashlib.sha256(manifest).hexdigest() != NATIVE_REFERENCE:
        issues.append("PYTHON_NATIVE_INVENTORY")
    records = {}
    for folder in sources:
        for record in sorted(folder.glob("*.dist-info/RECORD")):
            meta = record.parent/"METADATA"
            key = SITE+record.parent.name+"/METADATA"
            if key not in sums or not meta.is_file():
                continue
            with record.open("r", encoding="utf8",newline="") as stream:
                for name,checksum,_ in csv.reader(stream):
                    if name in native and checksum:
                        records.setdefault(name,set()).add((record.parent.name,checksum))
    rows = {}
    for name,digest in sorted(native.items()):
        expected = "sha256="+base64.urlsafe_b64encode(bytes.fromhex(digest)).decode().rstrip("=")
        owners = sorted({pkg for pkg,checksum in records.get(name,()) if checksum==expected})
        if len(owners)!=1:
            issues.append("PYTHON_BINARY_REFERENCE "+name)
        rows[name] = dict(matched=len(owners)==1,owners=owners,sha256=digest)
    return rows

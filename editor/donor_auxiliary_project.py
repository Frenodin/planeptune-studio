"""Read an Orca CPK project as metadata. Resolve only indexed archive members."""
import re
from xml.parsers import expat

from donor_gbin import require
from donor_structured import fields, record


_LINK = "/CRI CPK Builder/Workspace/Project/Root/"
_NUMBERS = ("Id", "OriginalSize", "CompressedSize", "AlignedSize", "Alignment",
            "CpkDataAlignment", "NumberOfMaxId", "FileVersion", "FileRevision")
_FLAGS = ("CpkTryCompression", "TryCompression", "CpkTopTocInfo", "CpkRandomPadding",
          "CpkCrc", "CpkMaskInfo", "NoDateTimeInfo", "SyncFileList")


def _properties(attrs):
    # Do not expose host paths, post-build instructions or arbitrary attributes.
    result = {}
    for key in _NUMBERS:
        if key in attrs:
            require(re.fullmatch(r"[0-9]{1,20}", attrs[key]), "CPK project number")
            result[key] = int(attrs[key])
    for key in _FLAGS:
        if key in attrs:
            require(attrs[key] in ("True", "False"), "CPK project flag")
            result[key] = attrs[key] == "True"
    for key in ("CpkFileMode", "FileLayoutType", "FileOptimizeType", "AuthorToolVersion"):
        if key in attrs:
            require(re.fullmatch(r"[a-zA-Z0-9_., -]{1,100}", attrs[key]), "CPK project option")
            result[key] = attrs[key]
    return result


def _leaf(value):
    require(value and len(value) <= 255 and value.isprintable() and value not in (".", "..") and
            not any(c in value for c in "/\\:#@"), "CPK project name")
    return value


def _parse(raw):
    parser = expat.ParserCreate("utf-8")
    stack, rows, links = [], [], []
    files, ids = {}, set()
    count = 0

    def reject(*args):
        raise ValueError("CPK project XML declaration")

    def start(tag, attrs):
        nonlocal count
        count += 1
        depth = len(stack)
        expected = "OrcaTrees" if depth == 0 else "OrcaTree" if depth == 1 else "Orca"
        require(tag == expected and depth < 40 and count <= 20000 and len(attrs) <= 96, "CPK project tree")
        kind = attrs.get("OrcaType", "").rsplit(".", 1)[-1]
        path = stack[-1] if stack else None
        pos = parser.CurrentByteIndex
        if tag == "OrcaTrees":
            rows.append((pos, "CPK_PROJECT", "OrcaTrees", _properties(attrs)))
        elif kind == "ObjectProject":
            rows.append((pos, "CPK_SETTINGS", "Project", _properties(attrs)))
        elif kind == "ObjectDirectory":
            leaf = _leaf(attrs.get("OrcaName"))
            if path is None:
                require(leaf == "Root", "CPK project root")
                path = ""
            else:
                path += leaf+"/"
            require(len(path) <= 1024, "CPK directory length")
            rows.append((pos, "CPK_DIR", path or "/", _properties(attrs)))
        elif kind == "ObjectFile":
            require(path is not None, "CPK project file parent")
            member = path+_leaf(attrs.get("OrcaName"))
            meta = _properties(attrs)
            require("Id" in meta and meta["Id"] not in ids and member.casefold() not in files,
                    "CPK duplicate project file")
            ids.add(meta["Id"])
            files[member.casefold()] = meta
            rows.append((pos, "CPK_FILE", member, meta))
        elif kind in ("ObjectAttribute", "ObjectGroup"):
            rows.append((pos, "CPK_GROUP", kind, _properties(attrs)))
        elif kind == "ObjectAttributeLink":
            target = attrs.get("LinkedObject", "")
            require(target.startswith(_LINK), "CPK layout root")
            links.append((pos, target[len(_LINK):]))
        stack.append(path)

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag:stack.pop()
    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = parser.ExternalEntityRefHandler = reject
    parser.ProcessingInstructionHandler = reject
    try:
        parser.Parse(raw, True)
    except expat.ExpatError as exc:
        raise ValueError("CPK project XML") from exc
    require(files and len(links) == len(files) and sum(r[1] == "CPK_SETTINGS" for r in rows) == 1,
            "CPK project counts")
    for ordinal, (pos, member) in enumerate(links):
        meta = files.get(member.casefold())
        require(meta is not None and "layout" not in meta, "CPK layout member")
        meta["layout"] = ordinal
        rows.append((pos, "CPK_LAYOUT", member, dict(layout=ordinal, Id=meta["Id"])))
    rows[0][3].update(files=len(files), directories=sum(r[1] == "CPK_DIR" for r in rows))
    return sorted(rows, key=lambda row:row[0])


def rows(directory, item, path):
    # A project may describe a superset of the shipped PAC. Check the two
    # real locations independently, without using the XML's LocalFilePath.
    prefix = path.removesuffix("proj")+"/"
    for i, (pos, kind, title, meta) in enumerate(_parse(directory.read(item))):
        target = None
        if kind in ("CPK_FILE", "CPK_LAYOUT"):
            direct = directory.get(title)
            nested = directory.get(prefix+title)
            for label, entry in (("pac", direct), ("cpk", nested)):
                if entry:
                    meta[label] = dict(path=entry.name, index=entry.index, bytes=entry.size)
            target = (nested or direct) if kind == "CPK_LAYOUT" else (direct or nested)
            meta["present"] = bool(target)
        key = meta.get("layout") if kind == "CPK_LAYOUT" else meta.get("Id", i)
        yield record(key, kind, pos, title, fields(meta), target.name if target else None)

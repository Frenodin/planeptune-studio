"""Read engine configuration, plugin descriptors and input metadata in 4GO."""
import json
from pathlib import PurePosixPath
import re
from xml.etree import ElementTree

from donor_gbin import require
from donor_structured import fields,record
from donor_ue_core import reference
from editor_text import tr


ICU = (".res",".brk",".nrm",".icu",".cnv",".cfu")
SUFFIXES = ICU+(".ini",".txt",".uproject",".uplugin",".tps",".vdf",".bin")
_SECRET = re.compile(r"password|secret|credential|(?:encryption|private|public|signing|api|access)key"
                     r"|(?:auth|access|session|bearer)token|^token$|^key$",re.I)


def _redact(key,value):
    compact = re.sub(r"[\s_.+-]","",key)
    if _SECRET.search(compact) or re.search(r"-----BEGIN [A-Z ]*KEY-----",value):
        return tr("[скрыто]","[hidden]")
    return value


def _text(raw):
    if raw.startswith(b"\xff\xfe"):
        codec,skip = "utf-16-le",2
    elif raw.startswith(b"\xfe\xff"):
        codec,skip = "utf-16-be",2
    else:
        codec,skip = "utf-8",3 if raw.startswith(b"\xef\xbb\xbf") else 0
    text = raw[skip:].decode(codec)
    require("\0" not in text,"4GO text")
    return text,codec,skip


def _lines(text,codec,pos):
    for i,raw in enumerate(text.splitlines(keepends=True),1):
        line = raw.strip()
        if line:
            yield i,pos,line
        pos += len(raw.encode(codec))


def _versioned(value):
    parts = value.split(":",3)
    require(len(parts)>=2,"UE4 cooked INI parameter")
    names = ("source","section","name","value")[-len(parts):]
    info = dict(zip(names,parts))
    info["value"] = _redact(info["name"],info["value"])
    return info


def _link(source,value):
    name = value.strip("'\"")
    if name.startswith(("/Game/","/Engine/")):
        return reference(source,name)
    return None


def _ini(source,path,raw):
    text,codec,skip = _text(raw)
    name = PurePosixPath(path).name
    versioned = name=="CookedIniVersion.txt"
    require(path.endswith(".ini") or versioned,"UE4 config file")
    yield record(0,"CookedConfig" if versioned else "Config",0,name,
                 fields(dict(encoding=codec,lines=len(text.splitlines()),bytes=len(raw))))
    section = ""
    for i,at,line in _lines(text,codec,skip):
        if line.startswith((";","#","//")):
            key,sep,value = line.lstrip(";/# ").partition("=")
            safe = key+sep+_redact(key,value) if sep else line
            yield record(i,"Comment",at,f"#{i}",safe)
        elif line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            require(section,"UE4 config section")
            yield record(i,"Section",at,section,section)
        else:
            name,sep,value = line.partition("=")
            require(sep and name,"UE4 config setting")
            if versioned and name=="VersionedIniParams":
                info = _versioned(value)
                title = info["name"]
                yield record(i,"CookedParameter",at,title,fields(info),_link(source,info["value"]))
                continue
            action = name[:1] if name.startswith(("+","-",".","!")) else ""
            key = name[len(action):].strip()
            require(key,"UE4 config key")
            safe = _redact(key,value)
            info = dict(section=section,operator=action,name=key,value=safe)
            yield record(i,"Setting",at,name,fields(info),_link(source,safe))


def _json_fields(value):
    if isinstance(value,dict):
        return {k:_redact(k,v) if isinstance(v,str) else _json_fields(v) for k,v in value.items()}
    if isinstance(value,list):
        return [_json_fields(v) for v in value]
    return value


def _manifest(source,path,raw):
    text,codec,skip = _text(raw)
    doc = _json_fields(json.loads(text))
    require(isinstance(doc,dict) and type(doc.get("FileVersion")) is int,"UE4 descriptor")
    kind = "Plugin" if path.endswith(".uplugin") else "Project"
    title = doc.get("FriendlyName") or PurePosixPath(path).stem
    yield record("FileVersion",kind,0,title,fields(doc))
    plugins = {}
    for key in source.rows:
        if key.endswith(".uplugin"):
            plugins.setdefault(PurePosixPath(key).stem,[]).append(key)
    for group in ("Modules","Plugins"):
        items = doc.get(group,[])
        require(isinstance(items,list),"UE4 descriptor list")
        for i,item in enumerate(items):
            require(isinstance(item,dict) and isinstance(item.get("Name"),str)
                    and item["Name"],"UE4 module name")
            name = item["Name"]
            links = plugins.get(name,[]) if group=="Plugins" else []
            yield record(i,group[:-1],skip,name,fields(item),links[0] if len(links)==1 else None)


def _license(path,raw):
    text,codec,skip = _text(raw)
    require(not re.search(r"<!DOCTYPE|<!ENTITY",text,re.I),"UE4 TPS declarations")
    doc = ElementTree.fromstring(text)
    require(doc.tag=="TpsData","UE4 TPS root")
    yield record("TPS","TpsData",0,PurePosixPath(path).name,fields(dict(root=doc.tag,
                 attributes=doc.attrib,encoding=codec)))
    def children(node,parents):
        require(len(parents)<64,"UE4 TPS nesting")
        for i,child in enumerate(node):
            parts = (*parents,child.tag)
            info = dict(attributes=child.attrib,text=_redact(child.tag,child.text or ""),children=len(child))
            yield record(i,"TpsProperty",skip,"/".join(parts),fields(info))
            yield from children(child,parts)
    yield from children(doc,())


_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[{}]|[^\s{}"]+')


def _vdf(raw):
    keys = []
    pending = None
    opened = False
    for i,pos,line in _lines(*_text(raw)):
        if line.startswith("//"):
            yield record(i,"Comment",pos,f"#{i}",line)
            continue
        tokens = _TOKEN.findall(line)
        require("".join(tokens).replace(" ","").replace("\t","")==line.replace(" ","").replace("\t",""),
                "Valve KeyValues token")
        for token in tokens:
            if token=="{":
                require(pending and len(keys)<64,"Valve KeyValues section")
                keys.append(pending)
                pending = None
                opened = True
                yield record(i,"InputGroup",pos,"/".join(keys),fields(keys))
            elif token=="}":
                require(pending is None and keys,"Valve KeyValues end")
                keys.pop()
            else:
                value = token[1:-1] if token.startswith('"') else token
                if pending is None:
                    pending = value
                    continue
                require(keys and pending,"Valve KeyValues pair")
                details = dict(group=keys,name=pending,value=_redact(pending,value))
                yield record(pending,"InputMapping",pos,pending,fields(details))
                pending = None
    require(opened and not keys and pending is None,"Valve KeyValues extent")


def resource_rows(source,path,raw):
    suffix = PurePosixPath(path).suffix.lower()
    require(suffix in SUFFIXES,"4GO engine resource")
    if suffix in ICU:
        from donor_icu_resources import icu_rows
        yield from icu_rows(source,path,raw)
    elif suffix==".bin":
        from donor_ue_shader import shader_rows
        yield from shader_rows(raw,path)
    elif suffix in (".ini",".txt"):
        yield from _ini(source,path,raw)
    elif suffix in (".uplugin",".uproject"):
        yield from _manifest(source,path,raw)
    elif suffix==".tps":
        yield from _license(path,raw)
    elif suffix==".vdf":
        yield from _vdf(raw)

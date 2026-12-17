"""Deterministic Lua project archives. Import never runs the source."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

BUILD = "11797782"
RUNTIME = "local.svs.studio.lua"
RUNTIME_VERSION = "1.5.0"  # scripted scenes
CORE = "local.svs.extender"
PREFIX = "BepInEx/plugins/StudioLua/"
REQ = ">=1.5.0 <2.0.0"
QUEST_REQ = ">=1.4.0 <2.0.0"
ROUTE_REQ = ">=1.3.0 <2.0.0"
PANEL_REQ = ">=1.2.0 <2.0.0"
LEGACY_REQ = ">=1.1.0 <2.0.0"


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def verify(bin_dir, path):
    proc = subprocess.run([bin_dir/"svs-mod-manager.exe", "verify-mod", path], capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
    if proc.returncode:
        raise ValueError(proc.stderr.decode(errors="replace")[:2000])
    return json.loads(proc.stdout)["manifest"]


def pack(bin_dir, dest, key, version, dep, requirement, payload):
    entries = []
    for path, data in sorted(payload.items()):
        entries.append(dict(path=path, size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                            kind="plugin" if path.endswith(".dll") else "resource"))
    manifest = dict(format=1, game_build=BUILD, sdk_api=1, id=key, version=version,
                    dependencies=[dict(id=dep, version=requirement)], conflicts=[], files=entries)
    dest.mkdir(parents=True, exist_ok=True)
    name = f"{key}-{version}.svsmod"
    with tempfile.TemporaryDirectory(dir=dest) as stage:
        tmp = Path(stage)/name
        with zipfile.ZipFile(tmp, "w") as archive:
            for path, data in [("manifest.json", encode(manifest)), *[("payload/"+k, v) for k,v in sorted(payload.items())]]:
                entry = zipfile.ZipInfo(path)
                entry.create_system = 0
                entry.external_attr = 32
                archive.writestr(entry, data)
        if verify(bin_dir, tmp)["id"] != key:
            raise ValueError("ID")
        target = dest/name
        if target.exists() and target.read_bytes() != tmp.read_bytes():
            raise ValueError("Файл этой версии уже существует / Version already exists: "+name)
        if not target.exists():
            tmp.rename(target)
    return target


def runtime(bin_dir, build, dest):
    return pack(bin_dir, dest, RUNTIME, RUNTIME_VERSION, CORE, ">=1.0.0 <2.0.0",
                {PREFIX+name:(build/"StudioLua"/name).read_bytes() for name in ("StudioLua.dll", "svs-lua.exe")})


def read_script(meta, code):
    if len(meta)>16384 or len(code)>131072:
        raise ValueError("Lua size")
    info = json.loads(meta)
    key = info["id"]
    if (len(key)>80 or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*(?:\.[a-z0-9_-]+)+",key)
        or key in (CORE,RUNTIME) or re.match(r"^(nul|aux|con|prn|com\d|lpt\d)\.",key)
        or info["format"]!=1 or type(info["enabled"]) is not bool or type(info["order"]) is not int
        or not -2147483648<=info["order"]<=2147483647 or not isinstance(info["events"],list)
        or not info["events"] or any(not isinstance(s,str) for s in info["events"])):
        raise ValueError("script.json: id, order, enabled, events")
    if not re.fullmatch(r"\d{1,6}\.\d{1,6}\.\d{1,6}",info.get("version","1.0.0")):
        raise ValueError("version")
    code.decode("utf-8-sig")
    return info


def export(bin_dir, project, dest):
    code = (project/"main.lua").read_bytes()
    meta = (project/"script.json").read_bytes()
    info = read_script(meta,code)
    if project.name != info["id"]:
        raise ValueError("ID")
    lines = b"".join(encode(dict(protocol=1,mode=mode,source=code.decode("utf-8-sig")))+b"\n" for mode in ("api","check"))
    proc = subprocess.run([bin_dir/"svs-lua.exe"],input=lines,capture_output=True,timeout=10,creationflags=subprocess.CREATE_NO_WINDOW)
    schema, check = map(json.loads,proc.stdout.splitlines())
    if not check["ok"]:
        raise ValueError(check["error"])
    if set(info["events"])-set(schema["events"]):
        raise ValueError("Unknown event")
    prefix = PREFIX+"Mods/"+project.name+"/"
    return pack(bin_dir,dest,project.name,info.get("version","1.0.0"),RUNTIME,REQ,
                {prefix+"main.lua":code,prefix+"script.json":meta})


def read_package(bin_dir, src):
    if src.stat().st_size>524288:
        raise ValueError("Lua size")
    raw=src.read_bytes()
    with tempfile.TemporaryDirectory() as stage:
        stable=Path(stage)/"script.svsmod"
        stable.write_bytes(raw)
        manifest=verify(bin_dir,stable)
    key=manifest["id"]
    prefix=PREFIX+"Mods/"+key+"/"
    if (manifest["game_build"]!=BUILD or manifest["sdk_api"]!=1
        or manifest["dependencies"] not in ([dict(id=RUNTIME,version=v)] for v in (REQ,QUEST_REQ,ROUTE_REQ,PANEL_REQ,LEGACY_REQ))
        or {f["path"] for f in manifest["files"]}!={prefix+"main.lua",prefix+"script.json"}):
        raise ValueError("Требуется пакет скрипта / Expected a Lua package")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        code=z.read("payload/"+prefix+"main.lua")
        meta=z.read("payload/"+prefix+"script.json")
    doc=read_script(meta,code)
    if doc["id"]!=key or doc.get("version","1.0.0")!=manifest["version"]:
        raise ValueError("ID / version")
    return dict(info=doc,source=code.decode("utf-8-sig"))


def first_mod(bin_dir, destination, message):
    """Run only the built-in lesson, then publish its source and verified package together."""
    if not isinstance(message, str) or not 1 <= len(message.strip()) <= 80 or not message.isprintable():
        raise ValueError("Введите от 1 до 80 печатных знаков / Enter 1 to 80 printable characters")
    message = message.strip()
    # A printable JSON string literal is also a Lua string. No user-supplied Lua is executed.
    code = ('svs.on("field.enter", function(e)\n    svs.ui.notify(' +
            json.dumps(message, ensure_ascii=False) + ')\nend)\n')
    request = dict(protocol=1, mode="run", source=code, event="field.enter", data=dict(map=102001))
    result = subprocess.run([bin_dir/"svs-lua.exe"], input=encode(request)+b"\n", capture_output=True,
                            timeout=10, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    reply = json.loads(result.stdout)
    if (not reply.get("ok") or not reply.get("handled") or reply.get("logs") or
            reply.get("commands") != [dict(op="ui.notify", args=[message])]):
        raise ValueError(reply.get("error") or "Ошибка проверки Lua / Lua preview failed")
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination, prefix=".lesson-") as stage:
        work = Path(stage)/"result"
        for i in range(1,10001):
            key = "local.welcome" + (str(i) if i > 1 else "")
            folder = destination/key
            if not os.path.lexists(folder):
                break
        else:
            raise FileExistsError(destination)
        project = work/"Scripts"/key
        project.mkdir(parents=True)
        (project/"main.lua").write_bytes(code.encode("utf8"))
        (project/"script.json").write_bytes(encode(dict(format=1, id=key, version="1.0.0",
                                                        enabled=True, order=0, events=["field.enter"])))
        package = export(bin_dir, project, work)
        verified = read_package(bin_dir, package)
        if verified["source"] != code or verified["info"]["id"] != key:
            raise ValueError("Не совпадает содержимое пакета / Package contents changed")
        # Windows rename fails if another invocation has just published this directory.
        work.rename(folder)
    return dict(file=str(folder/package.name), source=str(folder/"Scripts"/key/"main.lua"),
                preview=reply["commands"][0]["args"][0], id=key)


if __name__=="__main__":
    try:
        mode,src,dest=sys.argv[1:]
        root=Path(__file__).resolve().parents[1]
        if mode=="lesson":
            result=first_mod(root,Path(dest),json.loads(sys.stdin.buffer.read(2048)))
        elif mode=="import":
            result=read_package(root,Path(src))
        elif mode=="export":
            result={"file":str(export(root,Path(src),Path(dest)))}
        else:
            raise ValueError("mode")
        print(json.dumps(result,ensure_ascii=True))
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)

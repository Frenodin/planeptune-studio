"""Produce redistributable notices from locked local sources for the Windows release."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
import tomllib

HERE = Path(__file__).resolve().parent
TC = HERE.parents[2] / ".localizer-toolchain"
TARGET = "x86_64-pc-windows-gnu"
TOOLCHAIN = TC / ("rustc-1.100.0-" + TARGET)
CARGO = TC / ("cargo-1.100.0-" + TARGET) / "cargo/bin/cargo.exe"


def tree(root):
    import os
    env = dict(os.environ, RUSTC=str(TOOLCHAIN/"rustc/bin/rustc.exe"), CARGO_HOME=str(TC/"cargo-cache"))
    result = subprocess.run([CARGO, "tree", "--locked", "--offline", "--target", TARGET,
                             "--manifest-path", root/"Cargo.toml", "--edges", "normal,build",
                             "--prefix", "none", "--no-dedupe", "--format", "{p}"],
                            env=env, check=True, stdout=subprocess.PIPE, encoding="utf-8")
    keys = set()
    for line in result.stdout.splitlines():
        # The root package has a local path. All external packages must be registry crates.
        if line.startswith(("svs-lua v", "svs-mod-manager v")) and " (" in line:
            continue
        match = re.fullmatch(r"([\w.-]+) v([0-9][\w.+-]*)", line.removesuffix(" (proc-macro)"))
        if not match:
            raise ValueError(f"Unknown Cargo source {line}")
        keys.add("-".join(match.groups()))
    if not keys:
        raise ValueError("Empty Cargo tree")
    return keys


def rust():
    crates = {}
    files = {}
    for root in (HERE, HERE/"lua"):
        active = tree(root)
        lock = tomllib.loads((root/"Cargo.lock").read_text("utf8"))
        keys = set()
        for row in lock["package"]:
            if "source" not in row:
                continue
            key = row["name"] + "-" + row["version"]
            keys.add(key)
            record = crates.setdefault(key, dict(crate=key, checksum=row["checksum"], windows=[],
                                                 documents=[], license=None))
            if record["checksum"] != row["checksum"]:
                raise ValueError(key)
            if key in active:
                record["windows"].append(root.name)
        if active - keys:
            raise ValueError(str(active-keys))
    commits = {}
    for key, record in crates.items():
        local = next((TC/"cargo-cache/registry/cache").glob("*/"+key+".crate"), None)
        if not local and not record["windows"]:
            continue
        if not local or hashlib.sha256(local.read_bytes()).hexdigest() != record["checksum"]:
            raise ValueError("Missing or modified crate " + key)
        with tarfile.open(local) as src:
            def data(name):
                return src.extractfile(key+"/"+name).read()
            record["license"] = tomllib.loads(data("Cargo.toml").decode())["package"].get("license")
            for item in sorted(src.getmembers(), key=lambda m:m.name):
                name = Path(item.name).name
                if (item.isfile() and item.name == key+"/"+name and
                        name.lower().startswith(("license","copying","notice","unlicense"))):
                    record["documents"].append(name)
                    files["Notices/Rust/"+key+"/"+name] = data(name)
            if re.fullmatch(r"mlua(?:-sys)?-\d.*",key):
                commits[key] = json.loads(data(".cargo_vcs_info.json"))
            if key.startswith("lua-src-"):
                version = re.search(rb'Lua54\s*=>\s*"(lua-5\.4\.\d+)"',data("src/lib.rs"))[1].decode()
                header = data(version+"/lua.h")
                start = header.index(b"* Copyright (C) 1994-")
                end = header.index(b"\n***", start)
                text = b"\n".join(line.removeprefix(b"* ").removeprefix(b"*") for line in header[start:end].splitlines())
                if b"Permission is hereby granted" not in text or b"IN THE SOFTWARE." not in text:
                    raise ValueError("Incomplete Lua license")
                record["runtime"] = version
                files["Notices/Lua/LICENSE.txt"] = text + b"\n"
    # mlua-sys is published from a subdirectory, without its own copy of the root license.
    for key, record in crates.items():
        if key.startswith("mlua-sys-") and not record["documents"]:
            vcs = commits[key]
            parent, = [k for k,v in commits.items() if not v["path_in_vcs"] and v["git"] == vcs["git"]]
            if vcs["path_in_vcs"] != "mlua-sys" or record["license"] != crates[parent]["license"]:
                raise ValueError(key)
            record.update(documents=["LICENSE"], license_from=parent, revision=vcs["git"]["sha1"])
            files["Notices/Rust/"+key+"/LICENSE"] = files["Notices/Rust/"+parent+"/LICENSE"]
        if record["windows"] and not record["documents"]:
            raise ValueError("Missing Windows crate notices " + key)
    for name in ("LICENSE-APACHE","LICENSE-MIT","git-commit-hash","version","rustc/share/doc/rust/COPYRIGHT-library.html"):
        files["Notices/Toolchain/"+Path(name).name] = (TOOLCHAIN/name).read_bytes()
    return sorted(crates.values(),key=lambda x:x["crate"]), files


EXTERNAL_MEDIA = b'{"version":1,"mode":"external","tools":["ffmpeg.exe","ffprobe.exe"]}\n'


def media_binary(path):
    name=Path(path).name.casefold()
    return name in {"ffmpeg.exe","ffprobe.exe","ffplay.exe"} or (
        name.endswith(".dll") and name.startswith(("avcodec","avformat","avfilter","avdevice","avutil","swscale","swresample","postproc")))


def media():
    import shutil
    paths = {}
    for tool in ("ffmpeg","ffprobe"):
        path = Path(shutil.which(tool) or "").resolve()
        if not path.is_file():
            raise FileNotFoundError(tool)
        paths[tool+".exe"] = path
    if len({p.parent for p in paths.values()}) != 1:
        raise ValueError("FFmpeg and FFprobe must come from the same directory")
    for doc in ("LICENSE","README.txt"):
        paths[doc] = paths["ffmpeg.exe"].parent.parent/doc
    return paths

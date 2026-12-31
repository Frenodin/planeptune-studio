"""Build the unsigned Windows installer from a clean Studio build and verified inputs."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage_runtime as runtime

ROOT = runtime.ROOT
VERSION = "0.2 Beta.1"
FILE_VERSION = "0.2.0.1"
SETUP = f"Planeptune Studio Setup {VERSION}.exe"
ARCHIVE = f"Planeptune-Studio-{VERSION.replace(' ', '-')}-Editor.zip"
GUI = "Planeptune Studio.exe"
WORKER = "svs-lua.exe"
SDK = "SDK/Runtime/local.svs.studio.lua-1.5.0.svsmod"
INDEX = "SHA256SUMS.txt"


def verify_version(data, name):
    def contains(text):
        return any(text.encode(enc) in data for enc in ("utf-8", "utf-16le"))
    if not contains(VERSION) or not contains(FILE_VERSION) or any(
            contains(old) for old in ("0.1 Beta.2", "0.1.0.2", "0.2.0.0", "0.1 Beta.1", "0.1.0.1", "Local build", "Локальная сборка")):
        raise ValueError(f"Incorrect or obsolete release metadata: {name}")


def check_inventory(entries):
    prefix = "Tools/ModManager/editor/"
    names = [line.split("  ", 1)[1] for line in entries]
    if len(set(name.casefold() for name in names)) != len(names):
        raise ValueError("Duplicate file in runtime inventory.")
    modules = {name.removeprefix(prefix) for name in names if name.startswith(prefix) and name.endswith(".py")}
    sources = {p.name for p in (ROOT / "editor").glob("*.py") if not p.name.startswith(("test_", "check_"))}
    if modules != sources:
        raise ValueError(f"Check tools/stage_runtime.py against editor sources: {sorted(modules ^ sources)}")


def desktop_files(dest):
    # Only the four files produced by gui/Build.ps1 are eligible here. Never archive a directory tree.
    names = runtime.COMPILED - {WORKER}
    if names != {p.name for p in dest.iterdir()}:
        raise ValueError("Expected only the fresh desktop build in build/Studio.")
    result = {}
    for name in sorted(names):
        path = dest / name
        if not path.is_file() or path.resolve(strict=True) != path or path.stat().st_nlink != 1:
            raise ValueError(f"Unexpected desktop file: {name}")
        result[name] = path.read_bytes()
    verify_version(result[GUI], GUI)
    if result[GUI + ".config"] != (ROOT / "gui/Studio.exe.config").read_bytes():
        raise ValueError("Incorrect application configuration.")
    return result


def update_docs(data):
    text = data.decode("utf-8-sig").replace("0.1 Beta.1", VERSION)
    text = text.replace("Planeptune Studio Setup 0.1 Beta.exe", SETUP)
    return text.replace("This local build includes", "The distribution includes").encode()


def make_zip(path, files, prefix=""):
    if INDEX in files:
        raise ValueError("A previous inventory cannot be reused.")
    index = "".join(f"{sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())).encode()
    with zipfile.ZipFile(path, "x", allowZip64=False) as archive:
        for name, data in sorted([*files.items(), (INDEX, index)]):
            info = zipfile.ZipInfo(prefix + name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 0x20
            method = zipfile.ZIP_DEFLATED if prefix else zipfile.ZIP_STORED
            archive.writestr(info, data, compress_type=method, compresslevel=6 if prefix else None)
    return sha256(index).hexdigest(), sum(map(len, files.values())) + len(index)


def build(args):
    job = ROOT / "build/Installer"
    entries, _ = runtime.check_inputs(args.base, args.dest, args.heroes, installer=True)
    if job.exists() or job.resolve() != job or (args.check and args.dest.exists()):
        raise ValueError("Use a clean source tree without build/Studio or build/Installer.")
    verify_version((ROOT / "StudioVersion.cs").read_bytes(), "StudioVersion.cs")
    check_inventory(entries)
    if args.check:
        return

    files = desktop_files(args.dest)
    files.update(runtime.stage(args.base, args.dest, args.heroes, installer=True))
    with zipfile.ZipFile(BytesIO(files[SDK])) as package:
        if files[WORKER] != package.read("payload/BepInEx/plugins/StudioLua/" + WORKER):
            raise ValueError("The Lua worker and its SDK package differ.")
    for name in ("README.md", "Quickstart.en.md", "Guide.md"):
        files[name] = update_docs(files[name])
        (args.dest / name).write_bytes(files[name])
    pin = files["trusted-mod-signers.sha256"].decode("utf-8-sig").strip()
    if not re.fullmatch(r"[a-fA-F0-9]{64}", pin):
        raise ValueError("Missing installer compatibility identifier.")
    job.mkdir()
    index, size = make_zip(job / "Studio.zip", files, "Planeptune Studio/")
    megabytes = (size + (1 << 20) - 1) // (1 << 20) + 64
    subprocess.run([args.shell, "-NoProfile", "-NonInteractive", "-File", ROOT / "tools/Build-Setup.ps1",
                    "-Index", index, "-Megabytes", str(megabytes), "-Pin", pin, "-Name", SETUP], check=True)

    setup = (job / SETUP).read_bytes()
    verify_version(setup, SETUP)
    verify_version((job / GUI).read_bytes(), "Launcher")
    readme = (ROOT / "tools/README-Setup.txt").read_bytes()
    if SETUP.encode() not in readme:
        raise ValueError("The setup instructions do not match this installer.")
    output = job / ARCHIVE
    make_zip(output, {SETUP: setup, "README.txt": readme})
    print(f"{sha256(output.read_bytes()).hexdigest()}  {output}")


if __name__ == "__main__":
    build(runtime.arguments(installer=True))

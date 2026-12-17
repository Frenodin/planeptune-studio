"""Stage local-only dependencies from the audited Nexus 0.1 Beta file list."""
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SUMS = "b45466a5d370ca8257b99eace795e48682dd4f96ee91769989c1476bd4f5c490"
COMPILED = {"Planeptune Studio.exe", "Planeptune Studio.exe.config", "svs-mod-manager.exe",
            "svs-lua.exe", "SceneGpu.dll"}


def source_path(name):
    if name.startswith("Tools/ModManager/") and name.endswith((".py", ".cs", ".shader")):
        return ROOT / name.removeprefix("Tools/ModManager/")
    if name == "Editor/lua_package.py":
        return ROOT / "lua/lua_package.py"
    if name == "SDK/Runtime/cri_tables.py":
        return ROOT / "tools/cri_tables.py"
    if name.startswith("SDK/Extensions/") or name in {"Copy-Workspace.py", "Test-Station.ps1"}:
        return ROOT / name
    return None


def stage(base, dest):
    if dest != (ROOT / "build/Studio").resolve() or dest == base or base in dest.parents or dest in base.parents:
        raise ValueError("Use separate source, runtime and build directories.")
    sums = (base / "SHA256SUMS.txt").read_bytes()
    if hashlib.sha256(sums).hexdigest() != SUMS:
        raise ValueError("Expected the version folder of the Nexus Mods 0.1 Beta installer.")
    paths = []
    for line in sums.decode("utf8").splitlines():
        digest, name = line.split("  ", 1)
        if name in COMPILED:
            continue
        target = dest / name
        if not target.resolve().is_relative_to(dest) or target.is_symlink():
            raise ValueError(f"Unsafe output path: {name}")
        src = source_path(name)
        data = (src or base / name).read_bytes()
        if src is None and hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected runtime file: {name}")
        paths.append((target, data))
    for target, data in paths:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.stat().st_nlink != 1:
            raise ValueError(f"Linked output file: {target.name}")
        target.write_bytes(data)
    print(f"Staged {len(paths)} files from source and verified local dependencies.")


if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]).resolve(strict=True))

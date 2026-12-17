"""Repackage the accepted point 74 binaries without loading or recompiling game code."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import zipfile


MOD = Path(__file__).resolve().parents[3]
EXPERIMENTS = MOD / "Эксперименты" / "11797782"
BASELINE = EXPERIMENTS / "Первый диалог SDK" / "20261202T184541104Z"
BASE_FILES = {
    "build.json": "3b5b60f2c040a90fc84118c44f8f2c1e1bbb6d0cfc3fc1e8241e57181f7c3d74",
    "Сверка.json": "f47676e9ac90f96380de8ab40db243a488b708fde9c9f30c509bc1a28f0107fe",
    "Выход через титул.json": "81dd57032f45854adb2c40332d86e52e0cd07ea199f63142d35f19abdea7337d",
}
ARCHIVES = {
    "SvsExtender": None,
    "SvsDialogues": "SvsDialogues-1.0.0.zip",
    "SvsForestVoices": "ForestVoices-1.0.0.zip",
}

# Mono.Cecil reads the PE and its CLI metadata. It does not execute plugin or
# game code. The stand's own Cecil has the same metadata conventions as its loader.
READ_DLLS = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[void][Reflection.Assembly]::LoadFrom($env:SVS_PACK_CECIL)
$items = foreach ($dll in (ConvertFrom-Json -InputObject $env:SVS_PACK_DLLS)) {
    $a = [Mono.Cecil.AssemblyDefinition]::ReadAssembly($dll)
    try {
        $plugins = @($a.MainModule.Types | Where-Object {
            'BepInEx.BepInPlugin' -cin $_.CustomAttributes.AttributeType.FullName
        })
        if ($plugins.Count -ne 1) { throw "Expected one BepInEx entry point in $dll" }
        $type = $plugins[0]
        $attrs = $type.CustomAttributes
        $plugin = @($attrs | Where-Object { $_.AttributeType.FullName -ceq 'BepInEx.BepInPlugin' })
        if ($plugin.Count -ne 1) { throw "Ambiguous BepInPlugin in $dll" }
        $argsPlugin = @($plugin[0].ConstructorArguments | ForEach-Object Value)
        $deps = @(foreach ($attr in $attrs | Where-Object { $_.AttributeType.FullName -ceq 'BepInEx.BepInDependency' }) {
            if ($attr.ConstructorArguments.Count -ne 2 -or $attr.ConstructorArguments[1].Type.FullName -cne 'System.String') {
                throw "Unexpected dependency format in $dll"
            }
            [ordered]@{ id=$attr.ConstructorArguments[0].Value; version=$attr.ConstructorArguments[1].Value }
        })
        [ordered]@{
            assembly=$a.Name.Name; assembly_version=$a.Name.Version.ToString(); type=$type.FullName
            id=$argsPlugin[0]; title=$argsPlugin[1]; version=$argsPlugin[2]; dependencies=$deps
            process=@($attrs | Where-Object { $_.AttributeType.FullName -ceq 'BepInEx.BepInProcess' } |
                ForEach-Object { $_.ConstructorArguments[0].Value })
            assembly_references=@($a.MainModule.AssemblyReferences | ForEach-Object FullName)
        }
    } finally { $a.Dispose() }
}
ConvertTo-Json -InputObject @($items) -Depth 7 -Compress
"""


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def checked(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"SHA-256 differs from the accepted point 74 series: {path}")
    return data


def inspect_dlls(pwsh, cecil):
    paths = [str(BASELINE / "Packages" / folder / (folder + ".dll")) for folder in ARCHIVES]
    script = base64.b64encode(READ_DLLS.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-EncodedCommand", script],
        capture_output=True, encoding="utf-8",
        env=dict(os.environ, SVS_PACK_CECIL=str(cecil), SVS_PACK_DLLS=json.dumps(paths)),
    )
    if result.returncode:
        raise ValueError("Reading BepInEx attributes failed: " + result.stderr)
    entries = json.loads(result.stdout)
    found = {row["assembly"]: row for row in entries}
    if len(found) != len(entries) or set(found) != set(ARCHIVES):
        raise ValueError("BepInEx metadata does not match the three frozen assemblies")
    return found


def original_package(folder, archive_name, build_files):
    prefix = f"Packages/{folder}/"
    expected = {key[len(prefix):]: sha for key, sha in build_files.items() if key.startswith(prefix)}
    original = {name: checked(BASELINE / prefix / name, sha) for name, sha in expected.items()}
    if not archive_name:
        return original
    data = checked(BASELINE / archive_name, build_files[archive_name])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = [member for member in archive.infolist() if not member.is_dir()]
        expected_names = {f"{folder}/{name}" for name in expected}
        if len(entries) != len(expected_names) or {e.filename for e in entries} != expected_names:
            raise ValueError(f"Archive tree differs from frozen package: {archive_name}")
        payload = {member.filename[len(folder)+1:]: archive.read(member) for member in entries}
    if payload != original:
        raise ValueError(f"ZIP bytes differ from the accepted run: {archive_name}")
    return payload


def stored_zip(entries):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as out:
        for path, data in entries:
            info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 0x20  # ordinary DOS file
            info.compress_type = zipfile.ZIP_STORED
            out.writestr(info, data)
    return stream.getvalue()


def prepare(pwsh):
    frozen = {name: json.loads(checked(BASELINE / name, expected))
              for name, expected in BASE_FILES.items()}
    result = frozen["Сверка.json"]
    if not result["passed"] or not frozen["Выход через титул.json"]["passed"] or result["build"] != "11797782":
        raise ValueError("The prerequisite game checks did not pass")
    build_files = {r["file"]: r["sha256"] for r in frozen["build.json"]}
    payloads = {folder: original_package(folder, archive, build_files)
                for folder, archive in ARCHIVES.items()}
    profile = json.loads(payloads["SvsExtender"]["supported-build.json"])
    if profile["build"] != result["build"]:
        raise ValueError("SDK and selected game build disagree")
    cecil = EXPERIMENTS / "client/BepInEx/core/Mono.Cecil.dll"
    plugins = inspect_dlls(pwsh, cecil)
    source = {
        "baseline": BASELINE.relative_to(MOD).as_posix(), "build": result["build"],
        "run": result["run"], "point74": BASE_FILES, "profile": profile,
        "metadata_reader": {"file": cecil.name, "sha256": digest(cecil.read_bytes())}, "packages": [],
    }
    files = {}
    for folder, archive in ARCHIVES.items():
        plugin = plugins[folder]
        if plugin["process"] != ["neptunia-sisters-vs-sisters.exe"] or plugin["version"] != "1.0.0":
            raise ValueError(f"Unexpected process or version in {folder}")
        manifest = {
            "format": 1, "id": plugin["id"], "version": plugin["version"],
            "game_build": profile["build"], "sdk_api": 1,
            "dependencies": plugin["dependencies"], "conflicts": [], "files": [],
        }
        payload = []
        for name, data in sorted(payloads[folder].items()):
            target = f"BepInEx/plugins/{folder}/{name}"
            kind = "plugin" if name.endswith(".dll") else "resource" if name.startswith("Resources/") else "metadata"
            manifest["files"].append({"path": target, "size": len(data), "sha256": digest(data), "kind": kind})
            payload.append(("payload/" + target, data))
        stem = f'{plugin["id"]}-{plugin["version"]}'
        manifest_file = f"manifests/{stem}.json"
        package_file = f"packages/{stem}.zip"
        files[manifest_file] = json_bytes(manifest)
        files[package_file] = stored_zip([("manifest.json", files[manifest_file]), *payload])
        source["packages"].append({
            "original": archive or "Packages/SvsExtender",
            "original_zip_sha256": build_files[archive] if archive else None,
            "binary_metadata": plugin, "manifest": manifest_file, "manifest_sha256": digest(files[manifest_file]),
            "archive": package_file, "archive_sha256": digest(files[package_file]), "files": manifest["files"],
        })
    files["Источники пакетов.json"] = json_bytes(source)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", type=Path, help="directory for the archives, manifests and source record")
    parser.add_argument("--pwsh", default=shutil.which("pwsh"), help="path to PowerShell 7")
    args = parser.parse_args()
    if not args.pwsh:
        parser.error("Pass --pwsh with the full path to PowerShell 7")
    files = prepare(args.pwsh)
    for name, data in files.items():
        dest = args.series / name
        if dest.exists() and dest.read_bytes() != data:
            raise ValueError(f"An existing artifact differs. Choose a new series: {dest}")
    for name, data in files.items():
        dest = args.series / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            with dest.open("xb") as out:
                out.write(data)
    for name, data in files.items():
        if name.endswith(".zip"):
            print(f"{digest(data)}  {name}")


if __name__ == "__main__":
    main()
